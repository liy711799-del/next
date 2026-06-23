from __future__ import annotations

import sqlite3
from pathlib import Path
from datetime import datetime


def _remove_stale_wal_files(db_path: Path) -> None:
    """Remove WAL-mode SHM/WAL sidecar files left by a crashed process.

    The -shm file is volatile shared-memory metadata that SQLite reconstructs
    from the -wal file on next open.  A corrupted -shm left by a crashed
    WAL-mode process causes SIGBUS on ARM64 Linux (Docker) when the next
    process mmaps it.  Deleting it is always safe; the -wal data is preserved.

    The -wal file itself is kept so SQLite can recover committed frames.
    """
    shm_path = Path(str(db_path) + "-shm")
    if shm_path.exists():
        shm_path.unlink()


def _ensure_delete_journal(db_path: Path) -> None:
    """Switch an existing WAL-mode database to DELETE journal mode.

    Must be called after _remove_stale_wal_files() and before any
    executescript() call, so the mode switch can complete cleanly.
    WAL → DELETE requires a full checkpoint; busy_timeout handles contention.
    """
    con = sqlite3.connect(str(db_path), timeout=10)
    try:
        con.execute("PRAGMA busy_timeout = 5000;")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("PRAGMA journal_mode = DELETE")
    finally:
        con.close()


def migrate(db_path: Path) -> None:
    """
    No-backward-compat migration strategy (Phase 2.5+):
    - schema.sql is the single source of truth for a *fresh* project.db
    - if an existing db is not compatible, we do NOT patch it (no ALTER)
    - instead we back it up and recreate a new db from schema.sql
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # Remove stale SHM from a previous crash before opening the DB.
    # Then explicitly switch WAL → DELETE so executescript() runs clean.
    _remove_stale_wal_files(db_path)
    if db_path.exists():
        _ensure_delete_journal(db_path)

    schema_path = Path(__file__).with_name("schema.sql")
    schema_sql = schema_path.read_text(encoding="utf-8")

    def _apply_schema() -> None:
        con2 = sqlite3.connect(str(db_path))
        try:
            con2.execute("PRAGMA foreign_keys = ON;")
            con2.executescript(schema_sql)
            # Assert critical columns exist (no backward compat).
            # If existing DB has an older table definition, CREATE TABLE IF NOT EXISTS won't update it.
            # In that case, raise to trigger backup+recreate.
            try:
                cols = [r[1] for r in con2.execute("PRAGMA table_info(tool_approvals)").fetchall()]
                required = {"id", "run_id", "thread_id", "tool_call_id", "tool_name", "arguments_json", "preview_json", "payload_ref", "payload_sha256", "status"}
                if cols and not required.issubset(set(cols)):
                    raise sqlite3.OperationalError("schema_incompatible:tool_approvals_missing_columns")
            except sqlite3.OperationalError:
                # tool_approvals may not exist yet in older DBs; ignore
                pass

            # runs: cancel columns must exist (Stop API depends on this).
            cols_runs = [r[1] for r in con2.execute("PRAGMA table_info(runs)").fetchall()]
            required_runs = {"cancel_req", "cancelled_at"}
            if cols_runs and not required_runs.issubset(set(cols_runs)):
                raise sqlite3.OperationalError("schema_incompatible:runs_missing_cancel_columns")

            # messages: supersede columns must exist (Retry replace depends on this).
            cols_msg = [r[1] for r in con2.execute("PRAGMA table_info(messages)").fetchall()]
            required_msg = {"superseded_by", "supersedes"}
            if cols_msg and not required_msg.issubset(set(cols_msg)):
                raise sqlite3.OperationalError("schema_incompatible:messages_missing_supersede_columns")

            # projects: owner_id must exist (multi-user isolation).
            cols_projects = [r[1] for r in con2.execute("PRAGMA table_info(projects)").fetchall()]
            required_projects = {"owner_id"}
            if cols_projects and not required_projects.issubset(set(cols_projects)):
                raise sqlite3.OperationalError("schema_incompatible:projects_missing_owner_id")

            # users: auth columns must exist (multi-user).
            try:
                cols_users = [r[1] for r in con2.execute("PRAGMA table_info(users)").fetchall()]
                required_users = {"id", "username", "hashed_password", "is_admin", "is_active"}
                if cols_users and not required_users.issubset(set(cols_users)):
                    raise sqlite3.OperationalError("schema_incompatible:users_missing_columns")
            except sqlite3.OperationalError:
                # users table may not exist yet in older DBs; ignore
                pass

            # turns / parts must exist (new canonical transcript tables).
            tables_present = {r[0] for r in con2.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if tables_present and "runs" in tables_present and "turns" not in tables_present:
                raise sqlite3.OperationalError("schema_incompatible:turns_table_missing")

            # No backward compat: context_fields and context_field_audit must be REMOVED.
            # If they still exist in an old DB, recreate to ensure clean state.
            extra_tables = [r[0] for r in con2.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('context_fields', 'context_field_audit')").fetchall()]
            if extra_tables:
                raise sqlite3.OperationalError(f"schema_incompatible:redundant_tables_found:{','.join(extra_tables)}")

            con2.commit()
        finally:
            con2.close()

    try:
        _apply_schema()
    except sqlite3.OperationalError:
        # Existing DB is incompatible with current schema. No backward compatibility:
        # backup & recreate.
        try:
            ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
            bak = db_path.with_suffix(db_path.suffix + f".bak.{ts}")
            if db_path.exists():
                db_path.rename(bak)
        except Exception:
            # If we can't back up, still attempt to recreate (best effort).
            try:
                if db_path.exists():
                    db_path.unlink()
            except Exception:
                pass

        _apply_schema()


