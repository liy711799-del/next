from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional
import hashlib

from .connection import open_connection, open_connection_by_path, project_initializer
from .router import project_paths
from ..settings import get_default_llm_profile_id, settings


def _now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def truncate_tool_result_content(
    s: Any, *, max_chars: int = 20_000, head: int = 12_000, tail: int = 4_000
) -> tuple[Any, dict[str, Any] | None]:
    """Soft-trim an oversized tool_result string for context history.

    Keeps the tool call→result causal chain while bounding context bloat: large
    payloads are reduced to head + a truncation marker + tail. The durable copy
    (DB part state) is unaffected — only what gets re-sent to the LLM is trimmed.
    Returns (content, meta-or-None); non-strings and short strings pass through.
    """
    if not isinstance(s, str) or len(s) <= max_chars:
        return s, None
    head_s = s[:head]
    tail_s = s[-tail:] if tail > 0 else ""
    meta = {"truncated": True, "original_chars": len(s), "kept_head_chars": head, "kept_tail_chars": tail}
    truncated = (
        head_s
        + "\n\n"
        + f"[TRUNCATED tool_result: original_chars={len(s)} kept_head_chars={head} kept_tail_chars={tail}]\n\n"
        + tail_s
    )
    return truncated, meta


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass(frozen=True)
class CreatedProject:
    project_id: str


@dataclass(frozen=True)
class CreatedRun:
    run_id: str
    thread_id: str
    llm_profile_id: str | None = None


class DbStore:
    """
    Phase 2.5 per-project SQLite store.
    - Each project has its own db: ${ATOMS_DATA_ROOT}/projects/{project_id}/project.db
    - Run-level events have a monotonically increasing seq, generated atomically via runs.last_event_seq.
    """

    def _connect(self, project_id: str) -> sqlite3.Connection:
        project_initializer.ensure_initialized(project_id)
        return open_connection(project_id)

    def create_project(self, *, owner_id: str, name: str) -> CreatedProject:
        """
        Create a new project with atomic guarantees.
        
        If creation fails at any step, cleans up partial state to prevent
        orphaned directories or empty databases.
        
        Args:
            owner_id: User ID who owns the project.
            name: Project name.
            
        Returns:
            CreatedProject with project_id.
            
        Raises:
            Exception: If project creation fails. Partial state is cleaned up.
        """
        project_id = _new_id("proj")
        pp = project_paths(project_id)
        
        try:
            # Step 1: Initialize database with schema (once per project per process)
            project_initializer.ensure_initialized(project_id)

            # Step 2: Insert project record (with transaction)
            con = open_connection(project_id)
            try:
                con.execute(
                    "INSERT INTO projects (id, owner_id, name, created_at) VALUES (?, ?, ?, ?)",
                    (project_id, owner_id, name, _now_iso()),
                )
                con.commit()
            finally:
                con.close()

            # Step 3: Verify record was written
            con_verify = open_connection(project_id)
            try:
                row = con_verify.execute(
                    "SELECT id FROM projects WHERE id = ?", (project_id,)
                ).fetchone()
                if row is None:
                    raise RuntimeError("project_record_not_found_after_insert")
            finally:
                con_verify.close()
            
            return CreatedProject(project_id=project_id)
            
        except Exception as e:
            # Cleanup on failure: remove project directory to prevent orphaned state
            import shutil
            import logging
            logger = logging.getLogger(__name__)
            
            try:
                if pp.project_root.exists():
                    shutil.rmtree(pp.project_root)
                    logger.warning(
                        f"Cleaned up failed project creation: {project_id}, "
                        f"reason: {e}"
                    )
            except Exception as cleanup_error:
                logger.error(
                    f"Failed to cleanup project {project_id} after creation "
                    f"failure: {cleanup_error}"
                )
            
            # Re-raise original error
            raise

    def get_project_owner(self, *, project_id: str) -> str:
        con = self._connect(project_id)
        try:
            row = con.execute("SELECT owner_id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise KeyError("project_not_found")
            return str(row["owner_id"])
        finally:
            con.close()

    def get_project(self, *, project_id: str) -> dict[str, Any]:
        """Get project details."""
        con = self._connect(project_id)
        try:
            row = con.execute("SELECT id, name, owner_id, created_at FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise KeyError("project_not_found")
            return {k: row[k] for k in row.keys()}
        finally:
            con.close()

    def list_projects_for_user(self, *, owner_id: str, include_all: bool = False, limit: int = 200) -> list[dict[str, Any]]:
        """
        List projects for a user.
        
        Automatically filters out corrupted projects (missing project record,
        missing workspace directory) to prevent 404 errors.
        
        Args:
            owner_id: User ID to filter projects by.
            include_all: If True, include all projects regardless of owner.
            limit: Maximum number of projects to return.
            
        Returns:
            List of project dictionaries with project_id, name, created_at.
        """
        root = Path(settings.atoms_data_root) / "projects"
        if not root.exists():
            return []
        
        items: list[dict[str, Any]] = []
        for pdir in sorted(root.iterdir()):
            if not pdir.is_dir():
                continue
            
            # Check 1: Database file must exist
            db_path = pdir / "project.db"
            if not db_path.exists():
                continue
            
            try:
                con = open_connection_by_path(db_path)
                try:
                    owner_val = None
                    row = None
                    
                    # Check 2: Project record must exist in database
                    try:
                        row = con.execute(
                            "SELECT id, name, created_at, owner_id FROM projects LIMIT 1"
                        ).fetchone()
                        if row is None:
                            # Empty projects table - skip corrupted project
                            continue
                        owner_val = str(row["owner_id"])
                    except sqlite3.OperationalError:
                        # Fallback for legacy schema without owner_id
                        row = con.execute(
                            "SELECT id, name, created_at FROM projects LIMIT 1"
                        ).fetchone()
                        if row is None:
                            continue
                    
                    # Check 3: Filter by owner if needed
                    if not include_all and owner_val != owner_id:
                        continue
                    
                    # Check 4: Workspace directory should exist for valid projects
                    # (Skip check for now to maintain compatibility, but log warning)
                    workspace_dir = pdir / "workspace"
                    if not workspace_dir.exists():
                        import logging
                        logger = logging.getLogger(__name__)
                        logger.warning(
                            f"Project {row['id']} missing workspace directory, "
                            f"may be incomplete"
                        )
                    
                    items.append(
                        {
                            "project_id": str(row["id"]),
                            "name": str(row["name"]),
                            "created_at": str(row["created_at"]),
                        }
                    )
                finally:
                    con.close()
            except Exception:
                # Skip any project that can't be read
                continue
            
            if len(items) >= int(limit):
                break
        
        return items

    def set_project_name(self, *, project_id: str, name: str) -> None:
        con = self._connect(project_id)
        try:
            cur = con.execute("UPDATE projects SET name = ? WHERE id = ?", (name, project_id))
            if cur.rowcount == 0:
                raise KeyError("project_not_found")
            con.commit()
        finally:
            con.close()

    def ensure_project_record_if_missing(
        self, *, project_id: str, owner_id: str, display_name: str
    ) -> None:
        """IAM/Gateway 仅创建目录时 project.db 可能无 projects 行；补一行以便 runs 等 API 可用。"""
        project_initializer.ensure_initialized(project_id)
        con = open_connection(project_id)
        try:
            row = con.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is not None:
                return
            now = _now_iso()
            con.execute(
                "INSERT INTO projects (id, owner_id, name, created_at) VALUES (?, ?, ?, ?)",
                (project_id, owner_id, display_name, now),
            )
            con.commit()
        finally:
            con.close()

    def create_run(self, project_id: str, name: str, dataset_dir: Optional[str]) -> CreatedRun:
        run_id = _new_id("run")
        thread_id = f"thr_{run_id}"
        now = _now_iso()
        llm_profile_id = get_default_llm_profile_id()
        con = self._connect(project_id)
        try:
            # Ensure project exists inside this project's DB
            row = con.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise KeyError("project_not_found")

            con.execute(
                """
                INSERT INTO runs (id, project_id, name, status, dataset_dir, current_step, pinned_facts_ref, llm_profile_id, last_event_seq, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, project_id, name, "idle", dataset_dir, None, None, llm_profile_id, 0, now, now),
            )
            con.execute(
                "INSERT INTO threads (id, run_id, created_at) VALUES (?, ?, ?)",
                (thread_id, run_id, now),
            )
            con.commit()
            return CreatedRun(run_id=run_id, thread_id=thread_id, llm_profile_id=llm_profile_id)
        finally:
            con.close()

    def update_run_step(
        self,
        *,
        project_id: str,
        run_id: str,
        current_step: str | None,
        status: str | None = None,
        pinned_facts_ref: str | None = None,
    ) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            # build partial update
            sets = ["current_step = ?", "updated_at = ?"]
            vals: list[Any] = [current_step, now]
            if status is not None:
                sets.append("status = ?")
                vals.append(status)
            if pinned_facts_ref is not None:
                sets.append("pinned_facts_ref = ?")
                vals.append(pinned_facts_ref)
            vals.append(run_id)
            sql = f"UPDATE runs SET {', '.join(sets)} WHERE id = ?"
            cur = con.execute(sql, tuple(vals))
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def get_run(self, *, project_id: str, run_id: str) -> dict[str, Any]:
        con = self._connect(project_id)
        try:
            r = con.execute(
                "SELECT id, project_id, name, status, dataset_dir, current_step, pinned_facts_ref, llm_profile_id, cancel_req, cancelled_at, last_event_seq, created_at, updated_at FROM runs WHERE id = ?",
                (run_id,),
            ).fetchone()
            if r is None:
                raise KeyError("run_not_found")
            return {k: r[k] for k in r.keys()}
        finally:
            con.close()

    # ------------------------------------------------------------------
    # Stop / cancel (DB-first)
    # ------------------------------------------------------------------
    def request_run_cancel(self, *, project_id: str, run_id: str) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                "UPDATE runs SET cancel_req = 1, cancelled_at = ?, updated_at = ? WHERE id = ?",
                (now, now, run_id),
            )
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def clear_run_cancel(self, *, project_id: str, run_id: str) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                "UPDATE runs SET cancel_req = 0, updated_at = ? WHERE id = ?",
                (now, run_id),
            )
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def is_run_cancel_requested(self, *, project_id: str, run_id: str) -> bool:
        con = self._connect(project_id)
        try:
            r = con.execute("SELECT cancel_req FROM runs WHERE id = ?", (run_id,)).fetchone()
            if r is None:
                raise KeyError("run_not_found")
            try:
                return int(r["cancel_req"] or 0) == 1
            except Exception:
                return False
        finally:
            con.close()

    def set_run_llm_profile(self, *, project_id: str, run_id: str, llm_profile_id: str | None) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                "UPDATE runs SET llm_profile_id = ?, updated_at = ? WHERE id = ?",
                (llm_profile_id, now, run_id),
            )
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def mark_orphan_runs_interrupted(self) -> int:
        """
        Walk every project DB under ATOMS_DATA_ROOT and flip
        status='running' → 'interrupted'.

        Returns the total number of runs updated.
        Called on server startup and from /api/admin/recover_orphan_runs.
        """
        root = Path(settings.atoms_data_root) / "projects"
        if not root.exists():
            return 0
        now = _now_iso()
        recovered = 0
        for pdir in root.iterdir():
            if not pdir.is_dir():
                continue
            db_path = pdir / "project.db"
            if not db_path.exists():
                continue
            try:
                con = open_connection_by_path(db_path)
                try:
                    cur = con.execute(
                        "UPDATE runs SET status = ?, updated_at = ? WHERE status = ?",
                        ("interrupted", now, "running"),
                    )
                    recovered += cur.rowcount
                    con.commit()
                finally:
                    con.close()
            except Exception:
                pass
        return recovered

    def set_run_status(self, *, project_id: str, run_id: str, status: str) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                "UPDATE runs SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, run_id),
            )
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def set_run_name(self, *, project_id: str, run_id: str, name: str) -> None:
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                "UPDATE runs SET name = ?, updated_at = ? WHERE id = ?",
                (name, now, run_id),
            )
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def delete_run(self, *, project_id: str, run_id: str) -> None:
        con = self._connect(project_id)
        try:
            cur = con.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            if cur.rowcount == 0:
                raise KeyError("run_not_found")
            con.commit()
        finally:
            con.close()

    def list_runs(self, *, project_id: str, limit: int = 50) -> list[dict[str, Any]]:
        con = self._connect(project_id)
        try:
            # Ensure project exists inside this project's DB
            row = con.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if row is None:
                raise KeyError("project_not_found")
            rows = con.execute(
                """
                SELECT id, name, status, llm_profile_id, updated_at
                FROM runs
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [{k: r[k] for k in r.keys()} for r in rows]
        finally:
            con.close()
    def get_thread_id(self, *, project_id: str, run_id: str) -> str:
        con = self._connect(project_id)
        try:
            row = con.execute("SELECT id FROM threads WHERE run_id = ? ORDER BY created_at ASC LIMIT 1", (run_id,)).fetchone()
            if row is None:
                raise KeyError("thread_not_found")
            return str(row["id"])
        finally:
            con.close()

    def append_message(
        self,
        *,
        project_id: str,
        thread_id: str,
        role: str,
        type: str = "text",
        content_text: str | None = None,
        content_ref: str | None = None,
        superseded_by: str | None = None,
        supersedes: str | None = None,
        token_count: int | None = None,
        importance: str = "normal",
        message_id: str | None = None,
    ) -> dict[str, Any]:
        """If message_id is set, use it as the row id (caller must avoid collisions)."""
        msg_id = message_id if message_id else _new_id("msg")
        con = self._connect(project_id)
        try:
            con.execute(
                """
                INSERT INTO messages (id, thread_id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, thread_id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, _now_iso()),
            )
            con.commit()
            return {"id": msg_id}
        finally:
            con.close()

    def set_message_supersedes(
        self,
        *,
        project_id: str,
        message_id: str,
        supersedes: str,
    ) -> None:
        con = self._connect(project_id)
        try:
            cur = con.execute(
                "UPDATE messages SET supersedes = ? WHERE id = ?",
                (supersedes, message_id),
            )
            if cur.rowcount == 0:
                raise KeyError("message_not_found")
            con.commit()
        finally:
            con.close()

    def mark_message_superseded(
        self,
        *,
        project_id: str,
        old_message_id: str,
        new_message_id: str,
    ) -> None:
        """
        Persist a replacement relationship (Retry replace).
        Also marks assistant fragments (thinking, etc.) from the same turn.

        Note: persisted assistant *text* rows use an auto `id`, while `content_ref` holds the stream
        `assistant_message_id`. Thinking rows reference that same `content_ref`, not the text row id,
        so fragment supersede must match on `content_ref` from the old text row (fallback: old row id).
        """
        con = self._connect(project_id)
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "SELECT content_ref FROM messages WHERE id = ?",
                (old_message_id,),
            ).fetchone()
            anchor = str(row["content_ref"] or "").strip() if row else ""
            if not anchor:
                anchor = old_message_id

            con.execute(
                """
                UPDATE messages
                SET superseded_by = ?
                WHERE id = ? AND (superseded_by IS NULL OR superseded_by = '')
                """,
                (new_message_id, old_message_id),
            )
            con.execute(
                """
                UPDATE messages
                SET superseded_by = ?
                WHERE role = 'assistant'
                  AND IFNULL(content_ref, '') = ?
                  AND id != ?
                  AND (superseded_by IS NULL OR superseded_by = '')
                """,
                (new_message_id, anchor, new_message_id),
            )
            con.commit()
        finally:
            con.close()

    def list_messages(
        self,
        *,
        project_id: str,
        thread_id: str,
        limit: int = 50,
        cursor_created_at: str | None = None,
        direction: str = "before",
    ) -> list[dict[str, Any]]:
        con = self._connect(project_id)
        try:
            sql = """
                SELECT id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                FROM messages
                WHERE thread_id = ?
                  AND NOT (role = 'assistant' AND superseded_by IS NOT NULL AND superseded_by != '')
            """
            params: list[Any] = [thread_id]
            
            if direction == "before":
                if cursor_created_at:
                    sql += " AND created_at < ?"
                    params.append(cursor_created_at)
                sql += " ORDER BY created_at DESC LIMIT ?"
                params.append(int(limit))
                rows = con.execute(sql, params).fetchall()
                # return chronological
                out_rows = list(reversed(rows))
            else:
                # after
                if cursor_created_at:
                    sql += " AND created_at > ?"
                    params.append(cursor_created_at)
                sql += " ORDER BY created_at ASC LIMIT ?"
                params.append(int(limit))
                rows = con.execute(sql, params).fetchall()
                out_rows = rows

            out: list[dict[str, Any]] = []
            for r in out_rows:  
                out.append(
                    {
                        "id": str(r["id"]),
                        "role": str(r["role"]),
                        "type": str(r["type"]),
                        "content_text": r["content_text"],
                        "content_ref": r["content_ref"],
                        "superseded_by": r["superseded_by"],
                        "supersedes": r["supersedes"],
                        "token_count": r["token_count"],
                        "importance": str(r["importance"]),
                        "created_at": str(r["created_at"]),
                    }
                )
            return out
        finally:
            con.close()

    def get_latest_user_text_message(self, *, project_id: str, thread_id: str) -> dict[str, Any] | None:
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                FROM messages
                WHERE thread_id = ? AND role = 'user' AND type = 'text'
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (thread_id,),
            ).fetchone()
            if r is None:
                return None
            return {k: r[k] for k in r.keys()}
        finally:
            con.close()

    def get_message(self, *, project_id: str, message_id: str) -> dict[str, Any] | None:
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, thread_id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                FROM messages
                WHERE id = ?
                """,
                (message_id,),
            ).fetchone()
            if r is None:
                return None
            return {k: r[k] for k in r.keys()}
        finally:
            con.close()

    def get_latest_assistant_text_message(self, *, project_id: str, thread_id: str) -> dict[str, Any] | None:
        """
        Latest visible assistant text message (i.e. not superseded).
        """
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                FROM messages
                WHERE thread_id = ?
                  AND role = 'assistant'
                  AND type = 'text'
                  AND (superseded_by IS NULL OR superseded_by = '')
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (thread_id,),
            ).fetchone()
            if r is None:
                return None
            return {k: r[k] for k in r.keys()}
        finally:
            con.close()

    # ------------------------------------------------------------------
    # Auto-compact helpers (append-only, DB-first)
    # ------------------------------------------------------------------
    def append_system_message(
        self,
        *,
        project_id: str,
        thread_id: str,
        type: str,
        content_text: str,
        content_ref: str | None = None,
        importance: str = "normal",
    ) -> dict[str, Any]:
        return self.append_message(
            project_id=project_id,
            thread_id=thread_id,
            role="system",
            type=type,
            content_text=content_text,
            content_ref=content_ref,
            importance=importance,
        )

    def get_latest_message_by_type(
        self,
        *,
        project_id: str,
        thread_id: str,
        type: str,
    ) -> dict[str, Any] | None:
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, role, type, content_text, content_ref, token_count, importance, created_at
                FROM messages
                WHERE thread_id = ? AND type = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (thread_id, str(type)),
            ).fetchone()
            if r is None:
                return None
            return {
                "id": str(r["id"]),
                "role": str(r["role"]),
                "type": str(r["type"]),
                "content_text": r["content_text"],
                "content_ref": r["content_ref"],
                "token_count": r["token_count"],
                "importance": str(r["importance"]),
                "created_at": str(r["created_at"]),
            }
        finally:
            con.close()

    def get_latest_compact_marker(self, *, project_id: str, thread_id: str) -> dict[str, Any] | None:
        return self.get_latest_message_by_type(project_id=project_id, thread_id=thread_id, type="context_compact_marker")

    def get_latest_conversation_summary(self, *, project_id: str, thread_id: str) -> dict[str, Any] | None:
        return self.get_latest_message_by_type(project_id=project_id, thread_id=thread_id, type="conversation_summary")

    def list_messages_effective(
        self,
        *,
        project_id: str,
        thread_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """
        Effective history view:
        - If a latest compact marker exists: only messages strictly after marker.cutoff_created_at (best-effort).
        - Otherwise: behaves like list_messages(limit=...).
        - Always enforces tool_block atomicity for trimming:
          assistant(type=tool_calls) + immediate following tool(type=tool_result)* must be kept or dropped as a whole.
        """
        # Parse cutoff from marker JSON (best-effort).
        cutoff_created_at: str | None = None
        marker = self.get_latest_compact_marker(project_id=project_id, thread_id=thread_id)
        if marker and isinstance(marker.get("content_text"), str) and marker["content_text"].strip():
            try:
                obj = json.loads(marker["content_text"])
                if isinstance(obj, dict):
                    c = obj.get("cutoff_created_at")
                    if isinstance(c, str) and c.strip():
                        cutoff_created_at = c.strip()
            except Exception:
                cutoff_created_at = None

        # Fetch a generous window from DB (DESC LIMIT window), then reverse to chronological.
        # We over-fetch so that tool_block atomicity can be satisfied even when limit is small.
        window = max(int(limit) * 12, 240)
        con = self._connect(project_id)
        try:
            if cutoff_created_at:
                rows = con.execute(
                    """
                    SELECT id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                    FROM messages
                    WHERE thread_id = ? AND created_at > ?
                      AND NOT (role = 'assistant' AND superseded_by IS NOT NULL AND superseded_by != '')
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (thread_id, cutoff_created_at, int(window)),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT id, role, type, content_text, content_ref, superseded_by, supersedes, token_count, importance, created_at
                    FROM messages
                    WHERE thread_id = ?
                      AND NOT (role = 'assistant' AND superseded_by IS NOT NULL AND superseded_by != '')
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (thread_id, int(window)),
                ).fetchall()

            # Chronological rows
            rows2 = list(reversed(rows))

            # Filter out non-history types; keep only replay-relevant content.
            # NOTE: summary/marker are injected separately by assembler.
            filtered: list[sqlite3.Row] = []
            for r in rows2:
                t = str(r["type"])
                if t in ("thinking", "tool_trace", "conversation_summary", "context_compact_marker"):
                    continue
                filtered.append(r)

            # Build validated segments (tool blocks / singletons) to enforce atomic trimming.
            segments: list[list[sqlite3.Row]] = []
            i = 0
            while i < len(filtered):
                r = filtered[i]
                role = str(r["role"])
                t = str(r["type"])
                if role == "assistant" and t == "tool_calls":
                    # Expect a Dict: {"content": str, "tool_calls": [...]}
                    content_text = r["content_text"] or ""
                    try:
                        data = json.loads(content_text) if isinstance(content_text, str) and content_text.strip() else {}
                        # Strict: only support dict format
                        if not isinstance(data, dict):
                            i += 1
                            continue
                        tool_calls_api = data.get("tool_calls") or []
                    except Exception:
                        tool_calls_api = []
                    
                    tc_ids = [x.get("id") for x in tool_calls_api if isinstance(x, dict) and x.get("id")]
                    k = len(tc_ids)
                    if k <= 0:
                        # invalid/empty tool_calls message -> drop it
                        i += 1
                        continue
                    
                    ok = True
                    block: list[sqlite3.Row] = [r]
                    for j in range(k):
                        idx = i + 1 + j
                        if idx >= len(filtered):
                            ok = False
                            break
                        tr = filtered[idx]
                        if str(tr["role"]) != "tool" or str(tr["type"]) != "tool_result":
                            ok = False
                            break
                        if str(tr["content_ref"] or "") != str(tc_ids[j]):
                            ok = False
                            break
                        block.append(tr)
                    if ok:
                        segments.append(block)
                        i = i + 1 + k
                        continue
                    # Incomplete tool block -> drop it and any immediate tool_result messages following
                    i += 1
                    while i < len(filtered) and str(filtered[i]["role"]) == "tool" and str(filtered[i]["type"]) == "tool_result":
                        i += 1
                    continue

                # Orphan tool message (shouldn't happen) -> drop
                if role == "tool" and t == "tool_result":
                    i += 1
                    continue

                # Default singleton
                segments.append([r])
                i += 1

            # Take last segments until message count reaches limit.
            out_rows: list[sqlite3.Row] = []
            count = 0
            for seg in reversed(segments):
                seg_len = len(seg)
                if count + seg_len > int(limit) and out_rows:
                    break
                # If limit is smaller than a single tool block, keep the whole block anyway (atomicity > strict limit)
                out_rows[0:0] = seg
                count += seg_len
                if count >= int(limit) and out_rows:
                    # we may stop early; still keep atomicity
                    break

            out: list[dict[str, Any]] = []
            for r in out_rows:
                content_text = r["content_text"]
                trunc_meta: dict[str, Any] | None = None
                if str(r["type"]) == "tool_result":
                    content_text, trunc_meta = truncate_tool_result_content(content_text)
                out.append(
                    {
                        "id": str(r["id"]),
                        "role": str(r["role"]),
                        "type": str(r["type"]),
                        "content_text": content_text,
                        "content_ref": r["content_ref"],
                        "token_count": r["token_count"],
                        "importance": str(r["importance"]),
                        "created_at": str(r["created_at"]),
                        "truncation": trunc_meta,
                    }
                )
            return out
        finally:
            con.close()

    def next_event_seq(self, *, project_id: str, run_id: str) -> int:
        con = self._connect(project_id)
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "UPDATE runs SET last_event_seq = last_event_seq + 1, updated_at = ? WHERE id = ? RETURNING last_event_seq",
                (_now_iso(), run_id),
            ).fetchone()
            if row is None:
                raise KeyError("run_not_found")
            seq = int(row["last_event_seq"])
            con.commit()
            return seq
        finally:
            try:
                con.rollback()
            except Exception:
                pass
            con.close()

    def append_event(self, *, project_id: str, run_id: str, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        con = self._connect(project_id)
        try:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                "UPDATE runs SET last_event_seq = last_event_seq + 1, updated_at = ? WHERE id = ? RETURNING last_event_seq",
                (_now_iso(), run_id),
            ).fetchone()
            if row is None:
                raise KeyError("run_not_found")
            seq = int(row["last_event_seq"])
            event_id = _new_id("evt")
            created_at = _now_iso()
            con.execute(
                "INSERT INTO events (id, run_id, seq, kind, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (event_id, run_id, seq, kind, json.dumps(payload, ensure_ascii=False), created_at),
            )
            con.commit()
            
            created_at_ms = 0
            try:
                dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                created_at_ms = int(dt.timestamp() * 1000)
            except Exception:
                pass

            return {"id": event_id, "run_id": run_id, "seq": seq, "kind": kind, "created_at": created_at, "created_at_ms": created_at_ms, "payload": payload}
        finally:
            try:
                con.rollback()
            except Exception:
                pass
            con.close()

    def list_events(
        self,
        *,
        project_id: str,
        run_id: str,
        since_seq: int = 0,
        limit: int = 5000,
        cursor: int | None = None,
        direction: str = "after",  # "after" | "before"
    ) -> list[dict[str, Any]]:
        """
        Supports:
        - Legacy: since_seq (same as cursor=since_seq, direction='after')
        - Cursor: cursor=seq, direction='before' (fetch older events descending, then reverse)
        - Cursor: cursor=seq, direction='after' (fetch newer events ascending)
        """
        con = self._connect(project_id)
        try:
            if direction == "before":
                # Fetch older events: seq < cursor ORDER BY seq DESC
                # If cursor is None, fetch latest: ORDER BY seq DESC
                
                # If cursor is provided, we fetch strictly less than cursor.
                # If cursor is NOT provided, we fetch the latest events (tail).
                
                sql_where = "run_id = ?"
                params: list[Any] = [run_id]
                
                if cursor is not None:
                    sql_where += " AND seq < ?"
                    params.append(int(cursor))
                else:
                    # No cursor means latest events, no upper bound on seq.
                    pass
                
                # Enforce limit
                limit_val = min(max(int(limit), 1), 10000)
                
                rows = con.execute(
                    f"SELECT seq, kind, payload_json, created_at FROM events WHERE {sql_where} ORDER BY seq DESC LIMIT ?",
                    (*params, limit_val),
                ).fetchall()
                
                # Reverse back to chronological order
                out_rows = list(reversed(rows))
                
            else:
                # Default "after" (or legacy since_seq)
                start_seq = int(cursor) if cursor is not None else int(since_seq)
                limit_val = min(max(int(limit), 1), 10000)
                
                rows = con.execute(
                    "SELECT seq, kind, payload_json, created_at FROM events WHERE run_id = ? AND seq > ? ORDER BY seq ASC LIMIT ?",
                    (run_id, start_seq, limit_val),
                ).fetchall()
                out_rows = rows

            out: list[dict[str, Any]] = []
            for r in out_rows:
                try:
                    payload = json.loads(r["payload_json"])
                except Exception:
                    payload = {}
                
                c_at = str(r["created_at"])
                c_at_ms = 0
                try:
                    dt = datetime.fromisoformat(c_at.replace("Z", "+00:00"))
                    c_at_ms = int(dt.timestamp() * 1000)
                except Exception:
                    pass

                out.append({
                    "seq": int(r["seq"]), 
                    "kind": str(r["kind"]), 
                    "payload": payload, 
                    "created_at": c_at,
                    "created_at_ms": c_at_ms
                })
            return out
        finally:
            con.close()

    def list_events_by_kind(self, *, project_id: str, run_id: str, kind: str, since_seq: int = 0, limit: int = 5000) -> list[dict[str, Any]]:
        con = self._connect(project_id)
        try:
            rows = con.execute(
                "SELECT seq, kind, payload_json, created_at FROM events WHERE run_id = ? AND kind = ? AND seq > ? ORDER BY seq ASC LIMIT ?",
                (run_id, kind, int(since_seq), int(limit)),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    payload = json.loads(r["payload_json"])
                except Exception:
                    payload = {}
                
                c_at = str(r["created_at"])
                c_at_ms = 0
                try:
                    dt = datetime.fromisoformat(c_at.replace("Z", "+00:00"))
                    c_at_ms = int(dt.timestamp() * 1000)
                except Exception:
                    pass

                out.append({
                    "seq": int(r["seq"]), 
                    "kind": str(r["kind"]), 
                    "payload": payload, 
                    "created_at": c_at,
                    "created_at_ms": c_at_ms
                })
            return out
        finally:
            con.close()

    def cleanup_old_events(self, *, project_id: str, run_id: str, kind: str, keep_count: int) -> None:
        if keep_count <= 0:
            return
        con = self._connect(project_id)
        try:
            # Find the sequence number threshold
            row = con.execute(
                "SELECT seq FROM events WHERE run_id = ? AND kind = ? ORDER BY seq DESC LIMIT 1 OFFSET ?",
                (run_id, kind, int(keep_count) - 1),
            ).fetchone()
            if row:
                threshold_seq = int(row["seq"])
                con.execute(
                    "DELETE FROM events WHERE run_id = ? AND kind = ? AND seq < ?",
                    (run_id, kind, threshold_seq),
                )
                con.commit()
        finally:
            con.close()

    # ------------------------------------------------------------------
    # HITL: Tool approvals (DB-first)
    # ------------------------------------------------------------------
    def create_tool_approval_request(
        self,
        *,
        project_id: str,
        approval_id: str | None = None,
        run_id: str,
        thread_id: str,
        assistant_message_id: str | None,
        tool_call_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        preview: dict[str, Any] | None = None,
        payload_ref: str | None = None,
        payload_sha256: str | None = None,
    ) -> str:
        approval_id2 = approval_id or _new_id("appr")
        con = self._connect(project_id)
        try:
            con.execute(
                """
                INSERT INTO tool_approvals
                (id, run_id, thread_id, assistant_message_id, tool_call_id, tool_name, arguments_json, preview_json, payload_ref, payload_sha256, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    approval_id2,
                    run_id,
                    thread_id,
                    assistant_message_id,
                    tool_call_id,
                    tool_name,
                    json.dumps(arguments or {}, ensure_ascii=False),
                    (json.dumps(preview or {}, ensure_ascii=False) if preview is not None else None),
                    payload_ref,
                    payload_sha256,
                    _now_iso(),
                ),
            )
            con.commit()
            return approval_id2
        finally:
            con.close()

    def list_tool_approvals(self, *, project_id: str, run_id: str) -> list[dict[str, Any]]:
        con = self._connect(project_id)
        try:
            cur = con.execute(
                """
                SELECT id, run_id, thread_id, assistant_message_id, turn_id, part_id, tool_call_id, tool_name, arguments_json, preview_json, payload_ref, payload_sha256, status, decided_by, created_at, decided_at, executed_at
                FROM tool_approvals
                WHERE run_id = ?
                ORDER BY created_at ASC
                """,
                (run_id,),
            )
            rows = cur.fetchall()
            out = []
            for r in rows:
                item = {k: r[k] for k in r.keys()}
                try:
                    item["arguments"] = json.loads(item.get("arguments_json") or "{}")
                except Exception:
                    item["arguments"] = {}
                try:
                    item["preview"] = json.loads(item.get("preview_json") or "{}") if item.get("preview_json") else {}
                except Exception:
                    item["preview"] = {}
                out.append(item)
            return out
        finally:
            con.close()

    def get_tool_approval(self, *, project_id: str, approval_id: str) -> dict[str, Any]:
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, run_id, thread_id, assistant_message_id, turn_id, part_id, tool_call_id, tool_name, arguments_json, preview_json, payload_ref, payload_sha256, status, decided_by, created_at, decided_at, executed_at
                FROM tool_approvals
                WHERE id = ?
                """,
                (approval_id,),
            ).fetchone()
            if r is None:
                raise KeyError("approval_not_found")
            out = {k: r[k] for k in r.keys()}
            # parse JSON
            try:
                out["arguments"] = json.loads(out.get("arguments_json") or "{}")
            except Exception:
                out["arguments"] = {}
            try:
                out["preview"] = json.loads(out.get("preview_json") or "{}") if out.get("preview_json") else {}
            except Exception:
                out["preview"] = {}
            # if payload_ref is present, hydrate full args from workspace file and verify sha256 (best effort)
            pref = str(out.get("payload_ref") or "").strip()
            if pref:
                try:
                    from ..workspace.paths import workspace_root

                    p = (workspace_root(str(out.get("run_id"))) / pref)  # NOTE: run_id == project_id? no. keep best-effort.
                except Exception:
                    p = None
                try:
                    # Correct root: workspace_root expects project_id, but tool_approvals only stores run_id.
                    # We can derive project_id from current function arg.
                    from ..workspace.paths import workspace_root as _ws_root

                    p = (_ws_root(project_id) / pref)
                except Exception:
                    pass
                if p is not None and hasattr(p, "exists") and p.exists():
                    s = p.read_text(encoding="utf-8")
                    sha = hashlib.sha256(s.encode("utf-8", errors="ignore")).hexdigest()
                    expected = str(out.get("payload_sha256") or "").strip()
                    if expected and sha != expected:
                        raise ValueError("payload_sha_mismatch")
                    try:
                        parsed = json.loads(s)
                        # Ensure parsed result is a dict, not a string or other type
                        out["arguments"] = parsed if isinstance(parsed, dict) else {}
                    except Exception:
                        out["arguments"] = {}
            return out
        finally:
            con.close()

    def get_tool_approval_by_tool_call_id(
        self, *, project_id: str, run_id: str, tool_call_id: str
    ) -> dict[str, Any] | None:
        """
        Best-effort lookup for resume logic: map a tool_call_id to its approval record (if any).
        """
        con = self._connect(project_id)
        try:
            r = con.execute(
                """
                SELECT id, run_id, thread_id, assistant_message_id, turn_id, part_id, tool_call_id, tool_name, arguments_json, preview_json, payload_ref, payload_sha256,
                       status, decided_by, created_at, decided_at, executed_at
                FROM tool_approvals
                WHERE run_id = ? AND tool_call_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (run_id, tool_call_id),
            ).fetchone()
            if r is None:
                return None
            out = {k: r[k] for k in r.keys()}
            try:
                out["arguments"] = json.loads(out.get("arguments_json") or "{}")
            except Exception:
                out["arguments"] = {}
            try:
                out["preview"] = json.loads(out.get("preview_json") or "{}") if out.get("preview_json") else {}
            except Exception:
                out["preview"] = {}
            return out
        finally:
            con.close()

    def decide_tool_approval(
        self,
        *,
        project_id: str,
        approval_id: str,
        decision: str,  # approved | rejected
        decided_by: str | None = None,
    ) -> None:
        if decision not in ("approved", "rejected"):
            raise ValueError("invalid_decision")
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                """
                UPDATE tool_approvals
                SET status = ?, decided_by = ?, decided_at = ?
                WHERE id = ? AND status = 'pending'
                """,
                (decision, decided_by, now, approval_id),
            )
            if cur.rowcount == 0:
                raise KeyError("approval_not_pending")
            con.commit()
        finally:
            con.close()

    def claim_tool_approval_execution(self, *, project_id: str, approval_id: str) -> bool:
        """
        CAS gate for idempotency:
        - approved -> executing (sets executed_at as a claim timestamp)
        Returns True if caller successfully claimed execution.
        """
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                """
                UPDATE tool_approvals
                SET status = 'executing', executed_at = ?
                WHERE id = ? AND status = 'approved' AND (executed_at IS NULL OR executed_at = '')
                """,
                (now, approval_id),
            )
            con.commit()
            return cur.rowcount == 1
        finally:
            con.close()

    def finalize_tool_approval_execution(self, *, project_id: str, approval_id: str) -> None:
        """
        Finalize: executing -> executed.
        Keep executed_at unchanged (already set on claim).
        """
        con = self._connect(project_id)
        try:
            cur = con.execute(
                """
                UPDATE tool_approvals
                SET status = 'executed'
                WHERE id = ? AND status = 'executing'
                """,
                (approval_id,),
            )
            if cur.rowcount == 0:
                raise KeyError("approval_not_executing")
            con.commit()
        finally:
            con.close()

    def mark_tool_approval_executed(self, *, project_id: str, approval_id: str) -> None:
        """
        Backward-compatible helper (legacy callers):
        approved -> executed (no CAS). Prefer claim_tool_approval_execution + finalize_tool_approval_execution.
        """
        con = self._connect(project_id)
        try:
            now = _now_iso()
            cur = con.execute(
                """
                UPDATE tool_approvals
                SET status = 'executed', executed_at = ?
                WHERE id = ? AND status = 'approved'
                """,
                (now, approval_id),
            )
            if cur.rowcount == 0:
                raise KeyError("approval_not_approved")
            con.commit()
        finally:
            con.close()


    # ── Turns ──────────────────────────────────────────────────────────────────

    def create_turn(
        self,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        role: str,
        kind: str,
        turn_id: str | None = None,
        anchor_turn_id: str | None = None,
        supersedes_turn_id: str | None = None,
        status: str = "pending",
        finish_reason: str | None = None,
        continuable: bool = False,
    ) -> str:
        tid = turn_id or _new_id("turn")
        now = _now_iso()
        con = self._connect(project_id)
        try:
            con.execute(
                """
                INSERT INTO turns
                  (id, run_id, thread_id, role, kind, anchor_turn_id,
                   supersedes_turn_id, status, finish_reason, continuable,
                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid, run_id, thread_id, role, kind, anchor_turn_id,
                    supersedes_turn_id, status, finish_reason,
                    1 if continuable else 0, now, now,
                ),
            )
            con.commit()
        finally:
            con.close()
        return tid

    def update_turn_status(
        self,
        *,
        project_id: str,
        turn_id: str,
        status: str,
        finish_reason: str | None = None,
        continuable: bool | None = None,
    ) -> None:
        now = _now_iso()
        con = self._connect(project_id)
        try:
            if continuable is not None and finish_reason is not None:
                con.execute(
                    "UPDATE turns SET status=?, finish_reason=?, continuable=?, updated_at=? WHERE id=?",
                    (status, finish_reason, 1 if continuable else 0, now, turn_id),
                )
            elif finish_reason is not None:
                con.execute(
                    "UPDATE turns SET status=?, finish_reason=?, updated_at=? WHERE id=?",
                    (status, finish_reason, now, turn_id),
                )
            elif continuable is not None:
                con.execute(
                    "UPDATE turns SET status=?, continuable=?, updated_at=? WHERE id=?",
                    (status, 1 if continuable else 0, now, turn_id),
                )
            else:
                con.execute(
                    "UPDATE turns SET status=?, updated_at=? WHERE id=?",
                    (status, now, turn_id),
                )
            con.commit()
        finally:
            con.close()

    def supersede_turn(
        self,
        *,
        project_id: str,
        old_turn_id: str,
        new_turn_id: str,
    ) -> None:
        now = _now_iso()
        con = self._connect(project_id)
        try:
            con.execute(
                "UPDATE turns SET superseded_by_turn_id=?, updated_at=? WHERE id=?",
                (new_turn_id, now, old_turn_id),
            )
            con.execute(
                "UPDATE turns SET supersedes_turn_id=?, updated_at=? WHERE id=?",
                (old_turn_id, now, new_turn_id),
            )
            con.commit()
        finally:
            con.close()

    def get_turn(self, *, project_id: str, turn_id: str) -> dict[str, Any]:
        con = self._connect(project_id)
        try:
            row = con.execute("SELECT * FROM turns WHERE id=?", (turn_id,)).fetchone()
            if row is None:
                raise KeyError("turn_not_found")
            return dict(row)
        finally:
            con.close()

    def list_turns(
        self,
        *,
        project_id: str,
        run_id: str,
        include_superseded: bool = False,
        include_internal: bool = True,
        limit: int = 200,
        before: str | None = None,
        before_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the most-recent `limit` turns, ordered by (created_at, id) ASC.

        Selecting DESC + LIMIT then reversing yields the latest window (chat tail)
        instead of the earliest N — long runs previously hid their newest turns.
        For backward pagination (load older history) pass a keyset cursor
        (before=created_at, before_id=id) identifying the oldest already-loaded turn;
        only turns strictly older in (created_at, id) order are returned. The id tie-break
        makes paging lossless even when two turns share an identical created_at — a
        created_at-only cursor would otherwise skip the same-timestamp neighbour at a
        page boundary. All internal callers pass before=None and get the latest window.
        """
        where = "run_id=?"
        params: list[Any] = [run_id]
        if not include_superseded:
            where += " AND superseded_by_turn_id IS NULL"
        if not include_internal:
            where += " AND kind NOT IN ('orchestration_input', 'orchestration_response')"
        if before:
            if before_id:
                where += " AND (created_at < ? OR (created_at = ? AND id < ?))"
                params += [before, before, before_id]
            else:
                where += " AND created_at < ?"
                params.append(before)
        params.append(limit)
        con = self._connect(project_id)
        try:
            rows = con.execute(
                f"SELECT * FROM turns WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
        finally:
            con.close()

    def get_latest_assistant_turn(
        self,
        *,
        project_id: str,
        thread_id: str,
    ) -> dict[str, Any] | None:
        con = self._connect(project_id)
        try:
            row = con.execute(
                """
                SELECT * FROM turns
                WHERE thread_id=? AND role='assistant' AND superseded_by_turn_id IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (thread_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            con.close()

    # ── Parts ──────────────────────────────────────────────────────────────────

    def create_part(
        self,
        *,
        project_id: str,
        turn_id: str,
        part_seq: int,
        type: str,
        step_id: str | None = None,
        batch_id: str | None = None,
        tool_call_id: str | None = None,
        call_index: int | None = None,
        state_json: str | None = None,
        content_text: str | None = None,
        content_json: str | None = None,
        part_id: str | None = None,
    ) -> str:
        pid = part_id or _new_id("part")
        now = _now_iso()
        con = self._connect(project_id)
        try:
            con.execute(
                """
                INSERT INTO parts
                  (id, turn_id, part_seq, type, step_id, batch_id,
                   tool_call_id, call_index, state_json, content_text,
                   content_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid, turn_id, part_seq, type, step_id, batch_id,
                    tool_call_id, call_index, state_json, content_text,
                    content_json, now, now,
                ),
            )
            con.commit()
        finally:
            con.close()
        return pid

    def append_part_text(
        self,
        *,
        project_id: str,
        part_id: str,
        delta: str,
    ) -> None:
        now = _now_iso()
        con = self._connect(project_id)
        try:
            con.execute(
                """
                UPDATE parts
                SET content_text = COALESCE(content_text, '') || ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (delta, now, part_id),
            )
            con.commit()
        finally:
            con.close()

    def update_part_state(
        self,
        *,
        project_id: str,
        part_id: str,
        state_json: str,
    ) -> None:
        now = _now_iso()
        con = self._connect(project_id)
        try:
            con.execute(
                "UPDATE parts SET state_json=?, updated_at=? WHERE id=?",
                (state_json, now, part_id),
            )
            con.commit()
        finally:
            con.close()

    def list_parts(
        self,
        *,
        project_id: str,
        turn_id: str,
    ) -> list[dict[str, Any]]:
        con = self._connect(project_id)
        try:
            rows = con.execute(
                "SELECT * FROM parts WHERE turn_id=? ORDER BY part_seq ASC",
                (turn_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            con.close()

    def list_turns_with_parts(
        self,
        *,
        project_id: str,
        run_id: str,
        include_superseded: bool = False,
        include_internal: bool = True,
        limit: int = 200,
        before: str | None = None,
        before_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return turns with their parts[] nested, ordered by turn created_at."""
        turns = self.list_turns(
            project_id=project_id,
            run_id=run_id,
            include_superseded=include_superseded,
            include_internal=include_internal,
            limit=limit,
            before=before,
            before_id=before_id,
        )
        for t in turns:
            t["parts"] = self.list_parts(project_id=project_id, turn_id=t["id"])
        return turns

    def get_turn_with_parts(
        self,
        *,
        project_id: str,
        turn_id: str,
    ) -> dict[str, Any]:
        turn = self.get_turn(project_id=project_id, turn_id=turn_id)
        turn["parts"] = self.list_parts(project_id=project_id, turn_id=turn_id)
        return turn

    def get_next_part_seq(self, *, project_id: str, turn_id: str) -> int:
        """Return the next available part_seq for a turn (thread-safe via SQLite serialization)."""
        con = self._connect(project_id)
        try:
            row = con.execute(
                "SELECT COALESCE(MAX(part_seq), 0) + 1 AS next_seq FROM parts WHERE turn_id=?",
                (turn_id,),
            ).fetchone()
            return int(row["next_seq"])
        finally:
            con.close()


db_store = DbStore()

