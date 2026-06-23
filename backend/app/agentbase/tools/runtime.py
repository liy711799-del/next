from __future__ import annotations

import asyncio
import re
import fnmatch
import regex
import hashlib
import uuid
import json
import os
import pty
import select
import subprocess
import threading
import shlex
import time
import base64
import mimetypes
import io
import dashscope
import httpx
from fastapi import HTTPException
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from PIL import Image
from ...events import event_bus, emit_tool_stream
from ...db.store import db_store
from ...llm import LLMClient
from ...llm.trace import publish_llm_interaction
from ...settings import LLMProfile, get_llm_profile, settings
from ...workspace.paths import workspace_root
from ...workspace.jail import SecurityError, resolve_path
from ...workspace.trash import (
    infer_restore_path,
    permanently_delete_trash_item,
    read_trash_meta,
    resolve_trash_item,
    restore_trash_item,
    soft_delete_item,
    validate_soft_delete_source,
)
from ..plan_archive import archive_finished_plan
from ..plan_brief import validate_plan_brief
from ..plan_wrapup import aggregate_plan_artifacts
from ...context.skill_index import _read_skill_meta, list_skill_names, resolve_skill_dir
from ...context.memory_index import (
    MEMORY_REL_PREFIX,
    entry_heading_exists,
    filter_titles_by_query,
    format_fact_block,
    format_lesson_block,
    list_memory_files,
    promote_hint_for_lesson,
    resolve_memory_by_skill,
    resolve_memory_path,
    scan_entry_titles,
    validate_fact_fields,
    validate_lesson_fields,
    validate_memory_filename,
)
from ...context.token_estimator import estimate_tokens_text
from .image_generation import execute_generate_image
from .patch_utils import apply_unified_diff, parse_unified_diff, PatchError
from ..cancel_guard import cancel_guard
from agent_tools.core.package_builder import build_workflow_package_zip
from agent_tools.core.parse_document import (
    extract as _extract_document,
    SUPPORTED_EXTENSIONS as _SUPPORTED_DOCUMENT_EXTS,
    DocumentExtractionError,
)


def _exec_register_workflow(
    args: dict,
    project_id: str,
    run_id: str,
    tool_call_id: str | None = None,
) -> dict:
    """打包 Workflow Package 并提交到 LaunchPad（async-only：立即返回 job_id + prefect_url）。"""
    import yaml as _yaml
    from ._workflow_adapter import submit_and_get_url

    ws_root = workspace_root(project_id)
    wf_dir_rel = args["workflow_dir"]
    wf_dir_abs = ws_root / wf_dir_rel

    wf_yaml_path = wf_dir_abs / "workflow.yaml"
    if not wf_yaml_path.exists():
        raise ToolError(f"TriggerWorkflow: workflow.yaml 不存在于 '{wf_dir_rel}'")

    try:
        _yaml.safe_load(wf_yaml_path.read_text(encoding="utf-8")) or {}
    except _yaml.YAMLError as exc:
        raise ToolError(f"TriggerWorkflow: workflow.yaml 语法错误 in '{wf_dir_rel}': {exc}") from exc

    ref_dir_rel = args.get("reference_dir")
    ref_dir_abs = (ws_root / ref_dir_rel) if ref_dir_rel else None

    try:
        zip_bytes = build_workflow_package_zip(
            wf_dir_abs,
            workspace_root=ws_root,
            reference_dir=ref_dir_abs,
        )
    except FileNotFoundError as exc:
        raise ToolError(f"TriggerWorkflow: {exc}") from exc

    return submit_and_get_url(
        zip_bytes=zip_bytes,
        inputs=args.get("inputs") or {},
        project_id=project_id,
        run_id=run_id,
        tool_call_id=tool_call_id,
    )


def _exec_get_job_status(
    args: dict,
    *,
    project_id: str | None = None,
    run_id: str | None = None,
    tool_call_id: str | None = None,
) -> dict:
    from ._workflow_adapter import get_job_status

    job_id = args.get("job_id")
    if not job_id:
        raise ToolError("GetJobStatus: job_id required")
    return get_job_status(
        job_id,
        project_id=project_id,
        run_id=run_id,
        tool_call_id=tool_call_id,
    )


def _exec_list_recent_jobs(args: dict, *, project_id: str) -> dict:
    from ._workflow_adapter import list_recent_jobs

    return list_recent_jobs(
        project_id=str(args.get("project_id") or project_id),
        workflow_name=args.get("workflow_name"),
        limit=int(args.get("limit") or 20),
        offset=int(args.get("offset") or 0),
    )


def _exec_cancel_job(args: dict) -> dict:
    from ._workflow_adapter import cancel_job

    job_id = args.get("job_id")
    if not job_id:
        raise ToolError("CancelJob: job_id required")
    return cancel_job(job_id)


class ToolError(RuntimeError):
    pass


class ApprovalSuspended(RuntimeError):
    def __init__(self, *, approval_id: str, tool_call_id: str, tool_name: str, preview: dict[str, Any]):
        super().__init__(f"approval_suspended:{approval_id}")
        self.approval_id = approval_id
        self.tool_call_id = tool_call_id
        self.tool_name = tool_name
        self.preview = preview


def _truncate(s: str, limit: int = 8000) -> str:
    if len(s) <= limit:
        return s
    return s[:limit] + "\n...(truncated)..."


def _iter_dir_entries(p: Path, *, ignore_globs: Iterable[str] | None = None) -> list[str]:
    pats = list(ignore_globs or [])
    out: list[str] = []
    for child in sorted(p.iterdir(), key=lambda x: x.name):
        name = child.name
        # Hide dotfiles by default for safety/noise reduction.
        if name.startswith("."):
            continue
        skipped = False
        for g in pats:
            try:
                if child.match(g) or Path(name).match(g):
                    skipped = True
                    break
            except Exception:
                continue
        if skipped:
            continue
        out.append(name + ("/" if child.is_dir() else ""))
    return out


def _read_text_lines(p: Path, *, offset: int | None = None, limit: int | None = None, max_chars: int = 24000) -> str:
    res = _read_text_with_meta(p, offset=offset, limit=limit, max_chars=max_chars)
    content = res["content"]
    if res["is_truncated"]:
        content += "\n...(truncated)..."
    return content


# File-size thresholds for ReadFile tool.
# Above STREAMING: use line-iterator + early-stop when limit is given.
# Above FULL_LOAD:  refuse full load if no limit is provided.
_STREAMING_READ_THRESHOLD = 1 * 1024 * 1024   # 1 MB
_MAX_FULL_LOAD_BYTES      = 10 * 1024 * 1024  # 10 MB


def _read_text_with_meta(
    p: Path,
    *,
    offset: int | None = None,
    limit: int | None = None,
    max_chars: int = 24000,
) -> dict:
    if not p.exists() or not p.is_file():
        raise ToolError("file_not_found")

    total_bytes = p.stat().st_size

    # --- Fast path: limit given and file is large ---
    # Iterate line-by-line and stop early; never loads the whole file.
    # e.g. limit=5 on a 500 MB file completes in milliseconds.
    if limit is not None and total_bytes > _STREAMING_READ_THRESHOLD:
        start = max(int(offset or 1) - 1, 0)
        count = max(int(limit), 0)
        collected: list[str] = []
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if i >= start + count:
                        break
                    if i >= start:
                        collected.append(line)
        except Exception as exc:
            raise ToolError(f"read_error:{exc}") from exc
        content = "".join(collected)
        is_truncated = False
        if len(content) > max_chars:
            content = content[:max_chars]
            is_truncated = True
        return {
            "ok": True,
            "content": content,
            "total_lines": None,  # full scan would defeat the purpose
            "total_bytes": total_bytes,
            "is_truncated": is_truncated,
        }

    # --- Guard: refuse full load of very large files ---
    if total_bytes > _MAX_FULL_LOAD_BYTES:
        mb = total_bytes // (1024 * 1024)
        raise ToolError(
            f"file_too_large:{mb}MB — 请使用 limit 参数只读取所需行数，"
            "或通过 Bash / Python 脚本处理大文件。"
        )

    # --- Normal path: load entire file ---
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise ToolError(f"read_error:{exc}") from exc

    lines = text.splitlines(keepends=True)
    total_lines = len(lines)

    if offset is None and limit is None:
        content = text
    else:
        start = max(int(offset or 1) - 1, 0)
        end = total_lines if limit is None else min(start + max(int(limit), 0), total_lines)
        content = "".join(lines[start:end])

    is_truncated = False
    if len(content) > max_chars:
        content = content[:max_chars]
        is_truncated = True

    return {
        "ok": True,
        "content": content,
        "total_lines": total_lines,
        "total_bytes": total_bytes,
        "is_truncated": is_truncated,
    }


def _image_data_url(p: Path) -> tuple[str, str]:
    # 1. Try mimetypes first (Occam's razor: trust the library)
    mime, _ = mimetypes.guess_type(str(p))
    
    # 2. Fallback for common types if OS registry is bare
    if not mime:
        ext = p.suffix.lower()
        if ext in (".jpg", ".jpeg"): mime = "image/jpeg"
        elif ext == ".png": mime = "image/png"
        elif ext == ".webp": mime = "image/webp"
        elif ext == ".gif": mime = "image/gif"
        elif ext == ".bmp": mime = "image/bmp"
        elif ext == ".ico": mime = "image/x-icon"
    
    # 3. Validation: must be image/*
    if not mime or not mime.startswith("image/"):
        raise ToolError(f"file_is_not_image:{p.name}")

    MAX_DATA_URI_BYTES = 10_485_760
    SCALE_FACTOR = 0.85
    MIN_EDGE = 256

    def _build_data_url(raw: bytes, target_mime: str) -> tuple[str, int]:
        encoded = base64.b64encode(raw).decode("ascii")
        url = f"data:{target_mime};base64,{encoded}"
        return url, len(url.encode("utf-8"))

    data = p.read_bytes()
    url, size_bytes = _build_data_url(data, mime)
    if size_bytes <= MAX_DATA_URI_BYTES:
        return url, mime

    img = Image.open(io.BytesIO(data))
    img.load()

    def _encode_png(im: Image.Image) -> tuple[str, int]:
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return _build_data_url(buf.getvalue(), "image/png")

    def _encode_jpeg(im: Image.Image, quality: int) -> tuple[str, int]:
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
        return _build_data_url(buf.getvalue(), "image/jpeg")

    for _ in range(6):
        if mime == "image/png":
            url, size_bytes = _encode_png(img)
            if size_bytes <= MAX_DATA_URI_BYTES:
                return url, "image/png"
        for q in (85, 75, 65):
            url, size_bytes = _encode_jpeg(img, q)
            if size_bytes <= MAX_DATA_URI_BYTES:
                return url, "image/jpeg"
        if min(img.size) <= MIN_EDGE:
            break
        img = img.resize(
            (max(int(img.width * SCALE_FACTOR), MIN_EDGE), max(int(img.height * SCALE_FACTOR), MIN_EDGE)),
            Image.Resampling.LANCZOS,
        )

    raise ToolError("image_too_large")


_WRITE_ALLOWED_PREFIXES = (
    "lab/",
    "products/",
    "solutions/",  # runnable scripts & task artifacts (see docs / uv run solutions/...)
    "archive/",
    "atoms/",  # project-specific assets (constitution/skills/hooks/etc.)
)

_IMAGE_PREVIEW_MAX_BYTES = 10 * 1024 * 1024


def _enforce_write_allowlist(*, rel_path: str) -> None:
    rp = (rel_path or "").strip().lstrip("/")
    if not rp:
        raise ToolError("invalid_path")
    # Phase 2: allow atoms/ prefix OR the root ATOMS.md file
    if rp == "ATOMS.md":
        return
    if any(rp.startswith(p) for p in _WRITE_ALLOWED_PREFIXES):
        return
    raise ToolError("write_path_not_allowed")


def _json_size_bytes(obj: Any) -> int:
    try:
        s = json.dumps(obj, ensure_ascii=False)
    except Exception:
        s = str(obj)
    return len(s.encode("utf-8", errors="ignore"))


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", errors="ignore")).hexdigest()


def _repo_root() -> Path:
    # backend/app/agentbase/tools/runtime.py -> repo root is parents[4]
    return Path(__file__).resolve().parents[4]


def _build_subprocess_env(*, project_id: str) -> dict[str, str]:
    """
    Build a minimal env for bash execution:
    - If ATOMS_VENV_DIR is set (desktop/packaged mode), use that venv.
    - Otherwise prefer repo-level uv venv: ${REPO_ROOT}/.venv/bin
    """
    env = dict(os.environ)
    _venv_override = os.environ.get("ATOMS_VENV_DIR")
    venv_root = Path(_venv_override) if _venv_override else _repo_root() / ".venv"
    venv_bin = venv_root / "bin"
    if venv_bin.exists() and venv_bin.is_dir():
        env["PATH"] = str(venv_bin) + os.pathsep + env.get("PATH", "")
        env["VIRTUAL_ENV"] = str(venv_root)
    # Expose workspace root as a convenience (optional)
    try:
        env["ATOMS_WORKSPACE_ROOT"] = str(workspace_root(project_id))
    except Exception:
        pass
    return env


def _bash_cwd_for_command(*, project_id: str, command: str) -> Path:
    # Default: workspace root.
    # We no longer special-case `uv` to repo root, so Agent can run `uv run solutions/x.py` in-place.
    return workspace_root(project_id)


_APPROVAL_SIGNAL_RX = re.compile(r"^(APPROVED|REJECTED):([a-zA-Z0-9_:-]+)\s*$")


def _normalize_text_for_match(s: str) -> str:
    # Canonicalize line endings + trim trailing spaces.
    s2 = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip() for ln in s2.split("\n")]
    return "\n".join(lines).strip()


def _extract_approval_signal(text: str) -> tuple[str, str] | None:
    t = (text or "").strip()
    m = _APPROVAL_SIGNAL_RX.match(t)
    if not m:
        return None
    return (m.group(1), m.group(2))


def _run_trash_op(fn, /, **kwargs) -> dict[str, Any]:
    """Run a trash.py operation; map HTTPException to ToolError for agent tools."""
    try:
        return fn(**kwargs)
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        raise ToolError(detail) from e


def _validate_soft_delete_or_raise(*, project_id: str, input_path: str) -> None:
    try:
        validate_soft_delete_source(project_id=project_id, input_path=input_path)
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        raise ToolError(detail) from e


def _resolve_trash_item_or_raise(*, project_id: str, input_path: str) -> tuple[Path, str]:
    try:
        return resolve_trash_item(project_id=project_id, input_path=input_path)
    except HTTPException as e:
        detail = e.detail if isinstance(e.detail, str) else str(e.detail)
        raise ToolError(detail) from e


def _args_match_for_approval(*, tool_name: str, current_args: dict[str, Any], approved_args: dict[str, Any]) -> bool:
    # Strict-by-default, tolerant only to whitespace differences in large text fields.
    if tool_name == "WriteFile":
        p1 = str(current_args.get("path") or "").strip().lstrip("/")
        p2 = str(approved_args.get("path") or "").strip().lstrip("/")
        if p1 != p2:
            return False
        c1 = _normalize_text_for_match(str(current_args.get("content") or ""))
        c2 = _normalize_text_for_match(str(approved_args.get("content") or ""))
        return c1 == c2
    if tool_name == "SearchReplace":
        p1 = str(current_args.get("path") or "").strip().lstrip("/")
        p2 = str(approved_args.get("path") or "").strip().lstrip("/")
        if p1 != p2:
            return False
        d1 = _normalize_text_for_match(str(current_args.get("diff") or ""))
        d2 = _normalize_text_for_match(str(approved_args.get("diff") or ""))
        return d1 == d2
    if tool_name in ("DeleteFile", "RestoreFile", "PermanentDeleteFile"):
        p1 = str(current_args.get("path") or "").strip().lstrip("/")
        p2 = str(approved_args.get("path") or "").strip().lstrip("/")
        return p1 == p2
    return False


def _diff_stats(diff_text: str) -> dict[str, Any]:
    try:
        hunks = parse_unified_diff(diff_text)
        add = 0
        delete = 0
        for h in hunks:
            for tag, _t in h.lines:
                if tag == "+":
                    add += 1
                elif tag == "-":
                    delete += 1
        return {"hunks": len(hunks), "add": add, "del": delete}
    except Exception:
        return {"hunks": None, "add": None, "del": None}


def _write_text(p: Path, content: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


# Directories never worth walking for content/file search (noise + cost).
# "archive" holds trash (soft-deleted files); skip so root Glob/Grep do not scan recycle bin.
_SEARCH_SKIP_DIRS = {
    "node_modules", "__pycache__", ".git", ".venv", "venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", "archive",
}


def _looks_binary(fp: Path) -> bool:
    """Cheap binary sniff: a NUL byte in the first 1KB → treat as binary, skip."""
    try:
        with open(fp, "rb") as f:
            return b"\x00" in f.read(1024)
    except OSError:
        return True


def _walk_files(root: Path):
    """Yield files under root, pruning dot-dirs and known-noise dirs (os.walk for prune efficiency)."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in _SEARCH_SKIP_DIRS]
        for fn in filenames:
            if fn.startswith("."):
                continue
            yield Path(dirpath) / fn


def _grep(
    root: Path,
    *,
    pattern: str,
    recursive: bool = True,
    max_hits: int = 200,
    check_cancel=None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Bounded content search. Returns (hits, meta).

    Hardened against R-P1-001: regex engine (resists catastrophic backtracking) + per-search
    timeout + per-file size cap + line-length cap + file-count cap + overall wall-clock deadline,
    and streams line-by-line so memory is decoupled from file size.
    """
    try:
        rx = regex.compile(pattern)
    except regex.error as e:
        raise ToolError(f"invalid_regex:{e}") from e

    max_file_bytes = int(settings.grep_max_file_bytes)
    max_line_chars = int(settings.grep_max_line_chars)
    max_files = int(settings.grep_max_files)
    match_timeout = float(settings.grep_match_timeout_s)
    deadline = time.monotonic() + float(settings.grep_total_timeout_s)

    hits: list[dict[str, Any]] = []
    meta = {"truncated": False, "timed_out": False, "files_scanned": 0, "skipped_large": 0}

    is_single = root.is_file()
    base = root.parent if is_single else root

    def _scan(fp: Path) -> bool:
        """Scan one file. Returns False to stop the whole grep (deadline / max_hits)."""
        try:
            if fp.stat().st_size > max_file_bytes:
                meta["skipped_large"] += 1
                return True
        except OSError:
            return True
        if _looks_binary(fp):
            return True
        meta["files_scanned"] += 1
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f, start=1):
                    if check_cancel:
                        check_cancel()
                    now = time.monotonic()
                    if now >= deadline:
                        meta["timed_out"] = True
                        meta["truncated"] = True
                        return False
                    seg = line.rstrip("\n")
                    if len(seg) > max_line_chars:
                        seg = seg[:max_line_chars]
                    try:
                        m = rx.search(seg, timeout=min(match_timeout, max(0.001, deadline - now)))
                    except TimeoutError:
                        meta["timed_out"] = True
                        continue  # abandon this line, stay within overall deadline
                    if m:
                        try:
                            rel = str(fp.relative_to(base))
                        except ValueError:
                            rel = fp.name
                        hits.append({"path": rel, "line": i, "text": _truncate(seg, 400)})
                        if len(hits) >= max_hits:
                            meta["truncated"] = True
                            return False
        except OSError:
            return True
        return True

    if is_single:
        if root.stat().st_size > max_file_bytes:
            raise ToolError("file_too_large")
        _scan(root)
        return hits, meta

    files_seen = 0
    for fp in _walk_files(root):
        if check_cancel:
            check_cancel()
        if time.monotonic() >= deadline:
            meta["timed_out"] = True
            meta["truncated"] = True
            break
        files_seen += 1
        if files_seen > max_files:
            meta["truncated"] = True
            break
        if not _scan(fp):
            break
        if not recursive and fp.parent != root:
            continue
    return hits, meta


def _glob_to_regex(pat: str) -> re.Pattern:
    """Translate a glob to a path-aware regex (portable; Python 3.10+).

    `**/` → zero or more directories, `**` → anything, `*` → within one segment,
    `?` → one non-slash char. These are our own bounded patterns (no ReDoS surface).
    """
    i, n, out = 0, len(pat), []
    while i < n:
        if pat[i] == "*":
            if pat[i:i + 3] == "**/":
                out.append("(?:.*/)?"); i += 3; continue
            if pat[i:i + 2] == "**":
                out.append(".*"); i += 2; continue
            out.append("[^/]*"); i += 1; continue
        if pat[i] == "?":
            out.append("[^/]"); i += 1; continue
        out.append(re.escape(pat[i])); i += 1
    return re.compile("(?s:" + "".join(out) + r")\Z")


def _glob(
    root: Path,
    *,
    pattern: str,
    max_results: int,
    max_entries: int,
    check_cancel=None,
) -> tuple[list[str], dict[str, Any]]:
    """Find files by name/path glob under root (read-only; complement to _grep).

    Bounded by max_entries (traversal) and max_results (output). Dot-dirs and known-noise
    dirs are pruned. Returns (sorted workspace-relative paths, meta).
    """
    matches: list[str] = []
    scanned = 0
    truncated = False
    pat = pattern.strip().lstrip("/") or "*"
    rx = _glob_to_regex(pat)
    # A slash-free pattern (e.g. "*.csv") matches by basename at any depth — the common
    # "find these files anywhere" intent. Patterns with "/" match the full relative path.
    name_fallback = "/" not in pat
    for fp in _walk_files(root):
        if check_cancel:
            check_cancel()
        scanned += 1
        if scanned > max_entries:
            truncated = True
            break
        rel = str(fp.relative_to(root))
        if rx.fullmatch(rel) or (name_fallback and rx.fullmatch(fp.name)):
            matches.append(rel)
            if len(matches) >= max_results:
                truncated = True
                break
    matches.sort()
    return matches, {"truncated": truncated, "scanned": scanned}


@dataclass(frozen=True)
class ToolCall:
    tool_call_id: str
    name: str
    arguments: Any


def coerce_tool_args(raw: Any, *, tool_name: str) -> dict[str, Any]:
    """
    Normalize tool-call arguments into a dict.

    Invariant: downstream tool handlers may assume `args` supports `.get()`.
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return {}
        try:
            obj = json.loads(s)
        except Exception as e:
            # Attach structured diagnostics so the LLM can self-correct (likely truncation).
            te = ToolError(f"invalid_tool_arguments_json:{tool_name}")
            try:
                diag: dict[str, Any] = {
                    "tool_name": tool_name,
                    "raw_len": len(raw),
                    "stripped_len": len(s),
                    "starts_with_brace": bool(s.startswith("{")),
                    "ends_with_brace": bool(s.endswith("}")),
                    "error_type": type(e).__name__,
                    "error_message": str(e),
                }
                # JSONDecodeError provides position info (best effort)
                for k in ("pos", "lineno", "colno"):
                    v = getattr(e, k, None)
                    if isinstance(v, int):
                        diag[k] = v
            except Exception:
                diag = {"tool_name": tool_name}
            try:
                setattr(te, "diagnostics", diag)
            except Exception:
                pass
            raise te from e
        if isinstance(obj, dict):
            return obj
        raise ToolError(f"invalid_tool_arguments_type:{tool_name}")
    raise ToolError(f"invalid_tool_arguments_type:{tool_name}")


class ToolRuntime:
    def execute(
        self,
        *,
        project_id: str,
        run_id: str,
        call: ToolCall,
        assistant_message_id: str | None = None,
        check_cancel=None,
    ) -> dict[str, Any]:
        """
        Execute a system tool call within the workspace Path Jail.
        Publishes audit events to EventBus (DB-first) for replay + SSE visibility.
        """
        if check_cancel:
            check_cancel()
        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_started",
            payload={"tool_call_id": call.tool_call_id, "tool_name": call.name, "arguments": call.arguments, "message_id": assistant_message_id},
        )
        try:
            result = self._execute_inner(
                project_id=project_id,
                run_id=run_id,
                call=call,
                assistant_message_id=assistant_message_id,
                check_cancel=check_cancel,
            )
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_result",
                payload={"tool_call_id": call.tool_call_id, "tool_name": call.name, "result": result, "message_id": assistant_message_id},
            )
            return result
        except ApprovalSuspended:
            # Suspension is a control-flow signal for HITL; must be handled by runner.
            raise
        except Exception as e:
            # Never raise: tool failures should be recoverable and should not abort the whole chat turn.
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_failed",
                payload={"tool_call_id": call.tool_call_id, "tool_name": call.name, "error_type": type(e).__name__, "error_message": str(e), "message_id": assistant_message_id},
            )
            recoverable = True
            hint = ""
            diagnostics: dict[str, Any] | None = None
            # Hints: keep minimal. Detailed recovery guidance belongs in prompts / tool schemas;
            # ToolError.error_message already carries stable codes or human text where needed.
            if isinstance(e, SecurityError):
                hint = "只能访问 workspace 内路径；使用相对路径（如 input/...、lab/...）。"
            elif isinstance(e, ToolError) and str(e).startswith("invalid_tool_arguments_json:"):
                diagnostics = getattr(e, "diagnostics", None) if hasattr(e, "diagnostics") else None
                hint = "工具参数 JSON 无效或可能被截断：缩短单次参数或拆成多次调用。"
            return {
                "ok": False,
                "error_type": type(e).__name__,
                "error_message": str(e),
                "recoverable": recoverable,
                "hint": hint,
                **({"diagnostics": diagnostics} if isinstance(diagnostics, dict) else {}),
            }

    async def execute_async(
        self,
        *,
        project_id: str,
        run_id: str,
        call: ToolCall,
        assistant_message_id: str | None = None,
        check_cancel=None,
    ) -> dict[str, Any]:
        """Async wrapper around sync execute (thread pool). Runner uses this for safe-batch concurrency."""
        return await asyncio.to_thread(
            self.execute,
            project_id=project_id,
            run_id=run_id,
            call=call,
            assistant_message_id=assistant_message_id,
            check_cancel=check_cancel,
        )

    def _apply_file_change(self, *, project_id: str, run_id: str, tool_name: str, args: dict[str, Any]) -> None:
        """Internal: physically apply a change to the disk."""
        path = str(args.get("path") or "")
        p = resolve_path(project_id=project_id, input_path=path)

        if tool_name == "WriteFile":
            content = str(args.get("content") or "")
            _write_text(p, content)
        elif tool_name == "SearchReplace":
            diff = str(args.get("diff") or "")
            if not p.exists() or not p.is_file():
                raise ToolError("file_not_found")

            if not diff.strip():
                raise ToolError("empty_diff")

            # Preflight: if any hunk matches multiple times, refuse to apply.
            # This keeps the tool deterministic and forces the model to provide more context.
            try:
                original_for_check = p.read_text(encoding="utf-8")
                _ = apply_unified_diff(original_text=original_for_check, diff_text=diff)
            except PatchError as e:
                # If it's ambiguous (multiple matches), surface details immediately.
                if str(e) == "multiple_matches_found":
                    error_details = getattr(e, "details", {})
                    msg = str(e)
                    if error_details:
                        msg += f" Details: {json.dumps(error_details, ensure_ascii=False)}"
                    raise ToolError(msg) from e

            # Prefer git's mature patch application engine (context match + fuzz).
            # `git apply` works outside a git repo too; we avoid `--index`.
            rp = str(path or "").strip().lstrip("/")
            patch_text = diff
            if "diff --git " not in diff and "\n--- " not in diff and "\n+++ " not in diff:
                # Wrap hunks with minimal file headers so git can target the file deterministically.
                patch_text = (
                    f"diff --git a/{rp} b/{rp}\n"
                    f"--- a/{rp}\n"
                    f"+++ b/{rp}\n"
                    f"{diff.lstrip()}"
                )

            # Security: ensure the patch only targets the declared path.
            # If user provided file headers, refuse multi-file patches to keep the tool single-file.
            if "diff --git " in patch_text:
                for ln in patch_text.splitlines():
                    if ln.startswith("diff --git "):
                        parts = ln.split()
                        if len(parts) >= 4:
                            a_path = parts[2].removeprefix("a/").lstrip("/")
                            b_path = parts[3].removeprefix("b/").lstrip("/")
                            if a_path != rp or b_path != rp:
                                raise ToolError("diff_targets_other_file")

            cwd = workspace_root(project_id)
            env = _build_subprocess_env(project_id=project_id)
            proc = subprocess.Popen(
                ["git", "apply", "--unidiff-zero", "--whitespace=nowarn", "-"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(cwd),
                env=env,
            )
            cancel_guard.register_subprocess(project_id=project_id, run_id=run_id, proc=proc)
            try:
                out_b, err_b = proc.communicate(input=patch_text.encode("utf-8", errors="ignore"))
            finally:
                cancel_guard.unregister_subprocess(project_id=project_id, run_id=run_id, proc=proc)

            if proc.returncode == 0:
                return

            stderr = (err_b or b"").decode("utf-8", errors="ignore").strip()
            # Fallback to our fuzzy unified-diff applier (NFC + whitespace normalization).
            original = p.read_text(encoding="utf-8")
            try:
                updated = apply_unified_diff(original_text=original, diff_text=diff)
            except PatchError as e:
                msg = str(e)
                # Keep git stderr (if any) to help the model self-heal on next try.
                if stderr:
                    msg = f"{msg}\n\n[git apply stderr]\n{stderr}"
                raise ToolError(msg) from e
            _write_text(p, updated)
            return
        else:
            raise ToolError(f"unsupported_apply_tool:{tool_name}")

    def _stash_approval_required(
        self,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        assistant_message_id: str | None,
        call: ToolCall,
        tool_name: str,
        full_args: dict[str, Any],
        preview: dict[str, Any],
        message_template: str,
        large_payload_min_args: dict[str, Any] | None = None,
        max_payload_bytes: int = 1_000_000,
    ) -> None:
        """
        Stash a risky tool call as a pending approval (DB-first) and return a stable
        ApprovalRequired result payload so runner/UI can treat it as an in-progress state.
        """
        approval_id = f"appr_{uuid.uuid4().hex[:12]}"

        payload_ref = None
        payload_sha256 = None
        args_to_store = full_args
        if _json_size_bytes(full_args) > max_payload_bytes:
            rel = f"extracted/approvals/{approval_id}.json"
            p2 = resolve_path(project_id=project_id, input_path=rel)
            p2.parent.mkdir(parents=True, exist_ok=True)
            s = json.dumps(full_args, ensure_ascii=False)
            p2.write_text(s, encoding="utf-8")
            payload_ref = rel
            payload_sha256 = _sha256_text(s)
            args_to_store = large_payload_min_args or {}

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=assistant_message_id,
            tool_call_id=call.tool_call_id,
            tool_name=tool_name,
            arguments=args_to_store,
            preview=preview,
            payload_ref=payload_ref,
            payload_sha256=payload_sha256,
        )

        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="tool_approval_required",
            payload={
                "approval_id": approval_id,
                "tool_call_id": call.tool_call_id,
                "tool_name": tool_name,
                "preview": preview,
                "message_id": assistant_message_id,
            },
        )

        raise ApprovalSuspended(approval_id=approval_id, tool_call_id=call.tool_call_id, tool_name=tool_name, preview=preview)

    def execute_approval_decision(
        self,
        *,
        project_id: str,
        run_id: str,
        approval_id: str,
        decision: str,  # APPROVED | REJECTED
        decided_by: str | None = None,
    ) -> dict[str, Any]:
        """
        Execute an approval decision (DB-first) and return a stable tool_result payload.
        This function should NOT append DB messages; caller (API) is responsible for tool_result persistence
        and for resuming the runner.
        """
        appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
        if str(appr.get("run_id") or "") != str(run_id):
            raise ToolError("approval_not_found")

        tool_name = str(appr.get("tool_name") or "")
        tool_call_id = str(appr.get("tool_call_id") or "")
        assistant_message_id = appr.get("assistant_message_id")
        args = coerce_tool_args(appr.get("arguments"), tool_name=tool_name)

        if decision == "REJECTED":
            try:
                db_store.decide_tool_approval(project_id=project_id, approval_id=approval_id, decision="rejected", decided_by=decided_by)
            except KeyError:
                # Idempotency: treat already decided as ok.
                pass
            return {
                "ok": False,
                "error_type": "UserRejected",
                "error_message": f"user_rejected:{approval_id}",
                "approval_id": approval_id,
                "tool_name": tool_name,
            }

        if decision != "APPROVED":
            raise ToolError("invalid_approval_decision")

        if tool_name not in ("WriteFile", "SearchReplace", "Bash", "DeleteFile", "RestoreFile", "PermanentDeleteFile"):
            raise ToolError("tool_not_approvable")

        # If already executed/executing, short-circuit (idempotency).
        status0 = str(appr.get("status") or "")
        if status0 in ("executed", "executing"):
            return {"ok": True, "tool_name": tool_name, "approval_id": approval_id, "already_executed": True}

        # Mark approved (pending -> approved). We'll mark executed after we actually run/apply.
        try:
            db_store.decide_tool_approval(project_id=project_id, approval_id=approval_id, decision="approved", decided_by=decided_by)
        except KeyError:
            # If already approved/executed, continue best-effort.
            pass

        # Re-read status after decide (may now be approved/executed).
        try:
            appr2 = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
            status1 = str(appr2.get("status") or "")
        except Exception:
            status1 = "approved"

        if status1 in ("executed", "executing"):
            return {"ok": True, "tool_name": tool_name, "approval_id": approval_id, "already_executed": True}

        # CAS claim: only one request is allowed to execute.
        claimed = False
        try:
            claimed = db_store.claim_tool_approval_execution(project_id=project_id, approval_id=approval_id)
        except Exception:
            claimed = False
        if not claimed:
            # Another request is executing/executed. Stay idempotent.
            return {"ok": True, "tool_name": tool_name, "approval_id": approval_id, "already_executed": True}

        ok = True
        result_obj: dict[str, Any] | None = None
        error_obj: dict[str, Any] | None = None

        try:
            if tool_name in ("WriteFile", "SearchReplace"):
                self._apply_file_change(project_id=project_id, run_id=run_id, tool_name=tool_name, args=args)
                p = str(args.get("path") or "")
                normalized_path = p if p.startswith("/") else (f"/{p}" if p else "")

                # Provide immediate feedback log for Crystal Trace
                if tool_name == "WriteFile":
                    content = str(args.get("content") or "")
                    size = len(content.encode("utf-8", errors="ignore"))
                    msg = f"Successfully written {size} bytes to '{normalized_path}'.\n"
                    emit_tool_stream(project_id=project_id, run_id=run_id, tool_call_id=tool_call_id, channel="log", chunk=msg, message_id=assistant_message_id)
                elif tool_name == "SearchReplace":
                    msg = f"Successfully applied search and replace to '{normalized_path}'.\n"
                    emit_tool_stream(project_id=project_id, run_id=run_id, tool_call_id=tool_call_id, channel="log", chunk=msg, message_id=assistant_message_id)

                result_obj = {"ok": True, "tool_name": tool_name, "path": normalized_path, "approval_id": approval_id}
            elif tool_name == "TriggerWorkflow":
                rw_result = _exec_register_workflow(
                    args,
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                )
                result_obj = {"ok": True, "tool_name": tool_name, "approval_id": approval_id, **rw_result}
            elif tool_name == "DeleteFile":
                raw = _run_trash_op(
                    soft_delete_item,
                    project_id=project_id,
                    input_path=str(args.get("path") or ""),
                )
                trash_path = raw.get("trash_path")
                msg = f"Soft-deleted to '{trash_path}'.\n" if trash_path else f"Delete status: {raw.get('status')}.\n"
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                    channel="log",
                    chunk=msg,
                    message_id=assistant_message_id,
                )
                result_obj = {"ok": True, "tool_name": tool_name, "approval_id": approval_id, **raw}
            elif tool_name == "RestoreFile":
                raw = _run_trash_op(
                    restore_trash_item,
                    project_id=project_id,
                    input_path=str(args.get("path") or ""),
                )
                restored = raw.get("restored_path")
                msg = f"Restored to '{restored}'.\n" if restored else "Restore completed.\n"
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                    channel="log",
                    chunk=msg,
                    message_id=assistant_message_id,
                )
                result_obj = {"ok": True, "tool_name": tool_name, "approval_id": approval_id, **raw}
            elif tool_name == "PermanentDeleteFile":
                raw = _run_trash_op(
                    permanently_delete_trash_item,
                    project_id=project_id,
                    input_path=str(args.get("path") or ""),
                )
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                    channel="log",
                    chunk=f"Permanently deleted '{args.get('path')}' (status: {raw.get('status')}).\n",
                    message_id=assistant_message_id,
                )
                result_obj = {"ok": True, "tool_name": tool_name, "approval_id": approval_id, **raw}
            else:
                command = str(args.get("command") or "")
                timeout_s = args.get("timeout_s")
                try:
                    timeout_s_val = float(timeout_s) if timeout_s is not None else None
                except Exception:
                    timeout_s_val = None
                # Enforce a hard default so a model that omits timeout_s can't hang the run forever.
                if timeout_s_val is None or timeout_s_val <= 0:
                    timeout_s_val = float(settings.bash_default_timeout_s)
                raw = self._run_bash_command(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                    command=command,
                    timeout_s=timeout_s_val,
                    assistant_message_id=assistant_message_id,
                    check_cancel=(lambda: cancel_guard.check(project_id=project_id, run_id=run_id)),
                )
                # First Principles: Any completed execution is 'ok'. 
                # LLM can reason about returncodes and stdout/stderr.
                # UI will signal error if stderr is non-empty.
                result_obj = {"ok": True, "tool_name": tool_name, "approval_id": approval_id, **raw}
        except Exception as e:
            ok = False
            error_msg = str(e)
            
            # Emit error to stream so UI doesn't show "No output"
            try:
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=tool_call_id,
                    channel="stderr",
                    chunk=f"Error: {error_msg}\n",
                    message_id=assistant_message_id
                )
            except Exception:
                pass

            error_obj = {"ok": False, "error_type": type(e).__name__, "error_message": error_msg, "tool_name": tool_name, "approval_id": approval_id}

        # Finalize execution claim (executing -> executed) even if the command failed.
        try:
            db_store.finalize_tool_approval_execution(project_id=project_id, approval_id=approval_id)
        except Exception:  # best-effort
            pass
        
        if error_obj is not None:
            return error_obj
        return result_obj or {"ok": ok, "tool_name": tool_name, "approval_id": approval_id}

    def _run_bash_command(
        self,
        *,
        project_id: str,
        run_id: str,
        tool_call_id: str,
        command: str,
        timeout_s: float | None,
        assistant_message_id: str | None = None,
        check_cancel=None,
    ) -> dict[str, Any]:
        """
        Internal: physically execute a bash command and stream output via events.
        This is intended to be called by the approve API (HITL execution stage).
        """
        cmd = str(command or "").strip()
        if not cmd:
            raise ToolError("bash_command_required")

        cwd = _bash_cwd_for_command(project_id=project_id, command=cmd)
        env = _build_subprocess_env(project_id=project_id)

        # First principles: many CLIs buffer when stdout/stderr are pipes (non-TTY),
        # which makes UI look "stuck" despite real terminal being streaming.
        # Use a PTY so child processes behave like in a terminal.
        master_fd: int | None = None
        slave_fd: int | None = None
        try:
            master_fd, slave_fd = pty.openpty()
        except Exception as e:
            raise ToolError(f"pty_open_failed:{e}")

        proc = subprocess.Popen(
            ["bash", "-lc", cmd],
            cwd=str(cwd),
            env=env,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
        )
        try:
            os.close(slave_fd)
        except Exception:
            pass
        slave_fd = None
        # Register for force-kill on /stop (2nd Ctrl+C semantics).
        cancel_guard.register_subprocess(project_id=project_id, run_id=run_id, proc=proc)

        stdout_tail = ""
        stderr_tail = ""
        tail_chars = 8000
        last_emit_ts = time.time()

        t0 = time.time()
        poll_interval_s = 0.2
        heartbeat_s = 5.0

        def _emit_log(text: str) -> None:
            nonlocal stdout_tail, last_emit_ts
            if not text:
                return
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=tool_call_id,
                channel="log",
                chunk=text,
                message_id=assistant_message_id,
            )
            stdout_tail = (stdout_tail + text)[-tail_chars:]
            last_emit_ts = time.time()

        # Stream bytes from PTY master until process exits.
        # NOTE: stdout/stderr are merged by design (terminal-like behavior).
        rc: int | None = None
        try:
            while True:
                if check_cancel:
                    check_cancel()

                # Drain any available output.
                if master_fd is not None:
                    try:
                        r, _w, _x = select.select([master_fd], [], [], poll_interval_s)
                    except Exception:
                        r = []
                    if r:
                        try:
                            data = os.read(master_fd, 4096)
                        except OSError:
                            data = b""
                        if data:
                            _emit_log(data.decode("utf-8", errors="ignore"))

                # Heartbeat progress to avoid long silent waits (optional UX).
                now = time.time()
                if now - last_emit_ts >= heartbeat_s:
                    emit_tool_stream(
                        project_id=project_id,
                        run_id=run_id,
                        tool_call_id=tool_call_id,
                        channel="progress",
                        progress={"stage": "running", "elapsed_s": round(now - t0, 2)},
                        chunk=None,
                        message_id=assistant_message_id,
                    )
                    last_emit_ts = now

                # Check exit / timeout.
                rc = proc.poll()
                if rc is not None:
                    break
                if timeout_s is not None and (now - t0) > float(timeout_s):
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    raise ToolError("bash_timeout")
        finally:
            # Best-effort drain remaining data after exit.
            if master_fd is not None:
                try:
                    while True:
                        r, _w, _x = select.select([master_fd], [], [], 0.0)
                        if not r:
                            break
                        try:
                            data = os.read(master_fd, 4096)
                        except OSError:
                            break
                        if not data:
                            break
                        _emit_log(data.decode("utf-8", errors="ignore"))
                except Exception:
                    pass
                try:
                    os.close(master_fd)
                except Exception:
                    pass
                master_fd = None

            # Ensure child is reaped.
            try:
                if rc is None:
                    rc = int(proc.wait(timeout=1.0))
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
                try:
                    rc = int(proc.wait(timeout=1.0))
                except Exception:
                    rc = rc if rc is not None else -1

        # Maintain UI semantics: stderr glow if returncode != 0 (PTY merges streams).
        if int(rc or 0) != 0:
            exit_line = f"\n[exit] returncode={int(rc)}\n"
            stderr_tail = (stderr_tail + exit_line)[-tail_chars:]
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=tool_call_id,
                channel="stderr",
                chunk=exit_line,
                message_id=assistant_message_id,
            )

        cancel_guard.unregister_subprocess(project_id=project_id, run_id=run_id, proc=proc)

        return {
            "command": cmd,
            "command_executed": cmd,
            "returncode": int(rc if rc is not None else -1),
            "cwd": "/" if cwd == workspace_root(project_id) else str(cwd),
            "stdout_tail": stdout_tail[-tail_chars:],
            "stderr_tail": stderr_tail[-tail_chars:],
        }

    def _execute_inner(
        self,
        *,
        project_id: str,
        run_id: str,
        call: ToolCall,
        assistant_message_id: str | None,
        check_cancel=None,
    ) -> dict[str, Any]:
        name = call.name
        args = coerce_tool_args(call.arguments, tool_name=name)
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        if name == "CompactContext":
            # DB-first: compute new cutoff and append summary + marker (append-only).
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "load_history", "pct": 5},
                chunk="compact: loading history...\n",
                message_id=assistant_message_id,
            )

            # Load a full-ish window of replayable turns/parts. (Best-effort: keep it bounded.)
            all_turns = db_store.list_turns_with_parts(
                project_id=project_id, run_id=run_id, include_superseded=False, limit=5000
            )
            # Flatten turns/parts into a convo list compatible with downstream processing.
            # Each entry has: role, type, content_text, id, created_at (and tool_call_id for tool rows).
            convo: list[dict[str, Any]] = []
            for turn in all_turns:
                if check_cancel:
                    check_cancel()
                role = str(turn.get("role") or "")
                if role == "system":
                    continue
                parts = turn.get("parts") or []
                for p in parts:
                    ptype = str(p.get("type") or "")
                    if ptype == "reasoning":
                        continue  # skip thinking parts
                    if ptype == "control_notice":
                        continue
                    if ptype == "text":
                        text = (p.get("content_text") or "").strip()
                        if text:
                            convo.append({
                                "id": p["id"],
                                "role": role,
                                "type": "text",
                                "content_text": text,
                                "created_at": p.get("created_at") or turn.get("created_at"),
                            })
                    elif ptype == "tool_call":
                        try:
                            state = json.loads(p.get("state_json") or "{}")
                        except json.JSONDecodeError:
                            state = {}
                        tc_id = str(p.get("tool_call_id") or p["id"])
                        tool_name = str(state.get("tool_name") or "")
                        args = state.get("arguments") or {}
                        result = state.get("result")
                        status = str(state.get("status") or "")
                        # Emit assistant tool_calls row
                        convo.append({
                            "id": p["id"],
                            "role": "assistant",
                            "type": "tool_calls",
                            "content_text": json.dumps([{
                                "id": tc_id,
                                "type": "function",
                                "function": {
                                    "name": tool_name,
                                    "arguments": json.dumps(args, ensure_ascii=False) if not isinstance(args, str) else args,
                                },
                            }], ensure_ascii=False),
                            "created_at": p.get("created_at") or turn.get("created_at"),
                        })
                        # Emit tool result row if completed
                        if status in ("done", "error", "rejected") and result is not None:
                            convo.append({
                                "id": p["id"] + "_result",
                                "role": "tool",
                                "type": "tool_result",
                                "content_text": json.dumps(result, ensure_ascii=False) if not isinstance(result, str) else result,
                                "content_ref": tc_id,
                                "created_at": p.get("updated_at") or p.get("created_at") or turn.get("created_at"),
                            })

            # Identify user-turn boundaries (role=user, type=text).
            user_indices: list[int] = []
            for i, r in enumerate(convo):
                if str(r.get("role")) == "user" and str(r.get("type")) == "text":
                    user_indices.append(i)

            keep_turns = max(0, int(settings.compact_keep_turns))
            keep_max_tokens = max(0, int(settings.compact_keep_max_tokens))

            def _rough_msg_tokens(m: dict[str, Any]) -> int:
                return estimate_tokens_text(str(m.get("content_text") or "")).tokens

            def _compact_config_snapshot() -> dict[str, Any]:
                return {
                    "trigger_tokens": settings.compact_trigger_tokens,
                    "target_tokens": settings.compact_target_tokens,
                    "keep_max_tokens": settings.compact_keep_max_tokens,
                }

            def _pick_cutoff_index(turns: int) -> int:
                if not convo:
                    return 0
                if turns <= 0 or not user_indices:
                    # keep nothing (but still avoid invalid tool blocks by aligning later)
                    return len(convo)
                # Start of last N user turns
                start_user_idx = user_indices[-min(turns, len(user_indices))]
                return start_user_idx

            def _adjust_for_tool_block(start_idx: int) -> int:
                # Ensure cutoff is not inside a tool block; if it is, move backward to include the whole block.
                i = max(0, min(int(start_idx), len(convo)))
                # If the message at i is a tool_result, we are inside the block -> walk back to tool_calls
                while i > 0:
                    r = convo[i]
                    if str(r.get("role")) == "tool" and str(r.get("type")) == "tool_result":
                        i -= 1
                        continue
                    break
                # If we now land on a tool_calls message that has following tool_results, keep it intact by moving i to that tool_calls start.
                # (No further adjustment needed; cutoff at tool_calls is safe.)
                return i

            # Find a cutoff that satisfies keep_max_tokens.
            turns = keep_turns
            cutoff_idx = _adjust_for_tool_block(_pick_cutoff_index(turns))
            while True:
                kept = convo[cutoff_idx:]
                kept_tokens = sum(_rough_msg_tokens(m) for m in kept)
                if keep_max_tokens <= 0 or kept_tokens <= keep_max_tokens or turns <= 1:
                    break
                turns -= 1
                cutoff_idx = _adjust_for_tool_block(_pick_cutoff_index(turns))

            dropped = convo[:cutoff_idx]
            kept = convo[cutoff_idx:]

            def _format_for_summary(rows: list[dict[str, Any]], max_chars: int = 24000) -> str:
                parts: list[str] = []
                for r in rows:
                    role = str(r.get("role") or "")
                    t = str(r.get("type") or "")
                    if t == "text":
                        c = str(r.get("content_text") or "").strip()
                        if not c:
                            continue
                        parts.append(f"{role}: {c}")
                    elif t == "tool_calls":
                        parts.append(f"assistant(tool_calls): {str(r.get('content_text') or '').strip()}")
                    elif t == "tool_result":
                        parts.append(f"tool(result): {str(r.get('content_text') or '').strip()}")
                text = "\n".join(parts).strip()
                return _truncate(text, max_chars)

            prev_summary = db_store.get_latest_conversation_summary(project_id=project_id, thread_id=thread_id)
            prev_summary_raw = (prev_summary or {}).get("content_text")
            prev_summary_text = str(prev_summary_raw).strip() if isinstance(prev_summary_raw, str) else ""

            def _try_parse_summary_narrative(s: str) -> str:
                try:
                    obj = json.loads(s)
                except Exception:
                    return ""
                if not isinstance(obj, dict):
                    return ""
                n = obj.get("narrative")
                return str(n).strip() if isinstance(n, str) and n.strip() else ""

            prev_summary_narrative = _try_parse_summary_narrative(prev_summary_text)

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "summarize", "pct": 40, "dropped_msgs": len(dropped), "kept_msgs": len(kept)},
                chunk=f"compact: computing summary (dropped_msgs={len(dropped)}, kept_msgs={len(kept)})...\n",
                message_id=assistant_message_id,
            )

            # Build a structured summary via LLM when available; fallback to deterministic minimal summary.
            run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
            # IMPORTANT:
            # Compact must be deterministic and never depend on ambient "default profile" when a run explicitly
            # has llm_profile_id unset. Treat None/"" as "no profile" (fallback), instead of auto-defaulting.
            prof_id = run_rec.get("llm_profile_id")
            profile = get_llm_profile(prof_id) if isinstance(prof_id, str) and prof_id.strip() else None
            summary_obj: dict[str, Any]

            # SoT inputs for summarizer (do NOT let the model guess).
            active_plan_summary: dict[str, Any] | None = None
            plan_pointer_default: dict[str, Any] | None = None
            try:
                cur = run_rec.get("current_step")
                if isinstance(cur, str) and cur.strip():
                    plan_data = json.loads(cur)
                    if isinstance(plan_data, dict) and plan_data.get("plan_id") and plan_data.get("status") in ("active", "finished", "cancelled"):
                        steps = plan_data.get("steps") if isinstance(plan_data.get("steps"), list) else []
                        cur_idx = plan_data.get("current_step_index")
                        cur_idx2 = cur_idx if isinstance(cur_idx, int) else 0
                        cur_idx2 = max(0, min(cur_idx2, max(0, len(steps) - 1))) if steps else 0
                        active_plan_summary = {
                            "plan_id": plan_data.get("plan_id"),
                            "title": plan_data.get("title"),
                            "status": plan_data.get("status"),
                            "current_step_index": cur_idx2,
                            "steps_total": len(steps),
                        }
                        plan_pointer_default = {
                            "plan_id": plan_data.get("plan_id"),
                            "status": plan_data.get("status"),
                            "current_step_index": cur_idx2,
                            "instruction": "Use CheckPlan",
                        }
            except Exception:
                active_plan_summary = None
                plan_pointer_default = None

            dropped_text = _format_for_summary(dropped, max_chars=24000)

            EVIDENCE_PATHS_MAX = 20

            def _extract_paths_deterministic(rows: list[dict[str, Any]]) -> list[str]:
                paths: list[str] = []

                def _add(p: Any) -> None:
                    if not isinstance(p, str):
                        return
                    s = p.strip()
                    if not s or not s.startswith("/"):
                        return
                    paths.append(s)

                def _parse_args(arg_any: Any) -> dict[str, Any]:
                    if isinstance(arg_any, dict):
                        return arg_any
                    if isinstance(arg_any, str) and arg_any.strip():
                        try:
                            obj = json.loads(arg_any)
                            return obj if isinstance(obj, dict) else {}
                        except Exception:
                            return {}
                    return {}

                for r in rows:
                    t = str(r.get("type") or "")
                    if t == "tool_calls":
                        raw = r.get("content_text")
                        if not isinstance(raw, str) or not raw.strip():
                            continue
                        try:
                            tc_list = json.loads(raw)
                        except Exception:
                            tc_list = []
                        if not isinstance(tc_list, list):
                            continue
                        for tc in tc_list:
                            if not isinstance(tc, dict):
                                continue
                            fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
                            args_raw = fn.get("arguments")
                            args_obj = _parse_args(args_raw)
                            _add(args_obj.get("path"))
                    elif t == "tool_result":
                        raw = r.get("content_text")
                        if not isinstance(raw, str) or not raw.strip():
                            continue
                        try:
                            obj = json.loads(raw)
                        except Exception:
                            obj = None
                        if isinstance(obj, dict):
                            _add(obj.get("path"))
                            hits = obj.get("hits")
                            if isinstance(hits, list):
                                for h in hits:
                                    if isinstance(h, dict):
                                        _add(h.get("path"))
                # dedupe preserve order
                out: list[str] = []
                seen: set[str] = set()
                for p in paths:
                    if p in seen:
                        continue
                    seen.add(p)
                    out.append(p)
                    if len(out) >= EVIDENCE_PATHS_MAX:
                        break
                return out

            def _normalize_summary_obj(obj: Any) -> dict[str, Any]:
                if not isinstance(obj, dict):
                    obj = {}

                narrative = obj.get("narrative")
                narrative2 = str(narrative).strip() if isinstance(narrative, str) else ""

                uii = obj.get("user_intent_invariant")
                uii2 = str(uii).strip() if isinstance(uii, str) else ""

                evidence_paths_raw = obj.get("evidence_paths")
                evidence_paths2: list[str] = []
                if isinstance(evidence_paths_raw, list):
                    for x in evidence_paths_raw:
                        if isinstance(x, str):
                            s = x.strip()
                            if s.startswith("/"):
                                evidence_paths2.append(s)
                # dedupe + cap
                seen: set[str] = set()
                ep3: list[str] = []
                for p in evidence_paths2:
                    if p in seen:
                        continue
                    seen.add(p)
                    ep3.append(p)
                    if len(ep3) >= EVIDENCE_PATHS_MAX:
                        break

                plan_pointer_raw = obj.get("plan_pointer")
                plan_pointer2: dict[str, Any] | None = None
                if isinstance(plan_pointer_raw, dict):
                    plan_pointer2 = {
                        "plan_id": plan_pointer_raw.get("plan_id"),
                        "status": plan_pointer_raw.get("status"),
                        "current_step_index": plan_pointer_raw.get("current_step_index"),
                        "instruction": "Use CheckPlan",
                    }
                elif plan_pointer_default is not None:
                    plan_pointer2 = dict(plan_pointer_default)

                important_refs_raw = obj.get("important_refs")
                important_refs2: list[str] = []
                if isinstance(important_refs_raw, list):
                    for x in important_refs_raw:
                        if isinstance(x, str) and x.strip():
                            important_refs2.append(x.strip())

                # Hard requirements: narrative must exist. If missing, build a minimal one.
                if not narrative2:
                    ap = json.dumps(active_plan_summary, ensure_ascii=False, indent=2) if isinstance(active_plan_summary, dict) else "null"
                    pointers_lines: list[str] = []
                    if plan_pointer2 and isinstance(plan_pointer2.get("plan_id"), str) and str(plan_pointer2.get("plan_id")).strip():
                        pointers_lines.append(f"- ActivePlan: {plan_pointer2.get('plan_id')} (Use CheckPlan)")
                    if ep3:
                        pointers_lines.append("- EvidencePaths: " + ", ".join(ep3[:10]))
                    pointers = "\n".join(pointers_lines) if pointers_lines else "- (none)"
                    narrative2 = (
                        "### IntentInvariant\n"
                        + (uii2 or "(unknown)") + "\n\n"
                        + "### CurrentState\n"
                        + "ActivePlanSummary:\n"
                        + _truncate(ap, 1200) + "\n\n"
                        + "### Pointers\n"
                        + pointers + "\n\n"
                        + "### NextAction\n"
                        + "Use CheckPlan / ReadFile as needed.\n"
                    )

                return {
                    "narrative": narrative2,
                    "user_intent_invariant": uii2,
                    "evidence_paths": ep3,
                    "plan_pointer": plan_pointer2,
                    "important_refs": important_refs2,
                }

            if profile is None:
                # Deterministic fallback (no LLM): still produce v5.2 summary JSON + migrate evidence.
                evidence_paths_fb = _extract_paths_deterministic(dropped)
                summary_obj = _normalize_summary_obj(
                    {
                        "narrative": "",
                        "user_intent_invariant": "",
                        "evidence_paths": evidence_paths_fb,
                        "plan_pointer": plan_pointer_default,
                        "important_refs": ["LLM not configured; compact used deterministic fallback"],
                    }
                )
            else:
                llm = LLMClient(profile=profile)
                sys = (
                    "你是一个对话压缩器（状态迁移器）。你的目标不是记住所有细节，而是产出“可读的剧情（narrative）+ 可执行的指针（hooks）”。\n"
                    "\n"
                    "硬约束：\n"
                    "1) 绝对不要复述 Plan 的 steps 数组；Plan 是 DB 的单一事实源。若存在 active plan，必须在 plan_pointer 中写入 plan_id/status/current_step_index，并明确 instruction='Use CheckPlan'。\n"
                    "2) 绝对不要粘贴大段文件内容或长工具输出。只抽取关键文件路径到 evidence_paths（必须以 '/' 开头）。\n"
                    "3) narrative 必须使用 Markdown，并且必须包含四个段落标题：\n"
                    "   - ### IntentInvariant\n"
                    "   - ### CurrentState\n"
                    "   - ### Pointers\n"
                    "   - ### NextAction\n"
                    "4) 在 CurrentState 中，必须忠实记录当前步骤的执行进展。**特别注意**：若对话历史中包含尚未落盘的“踩坑点”、报错及其解决方案，必须在 CurrentState 中简要描述，以防在下次 UpdatePlan 触发记忆检查点前丢失这些关键上下文。\n"
                    "\n"
                    "输出要求：严格输出 JSON（不要 Markdown 包裹 JSON），至少包含字段：\n"
                    "- narrative: string\n"
                    "- user_intent_invariant: string\n"
                    "- evidence_paths: string[]\n"
                    "- plan_pointer: object|null\n"
                    "可选字段：important_refs: string[]\n"
                )
                user = json.dumps(
                    {
                        "previous_summary_narrative": prev_summary_narrative,
                        "active_plan_summary": active_plan_summary,
                        "dropped_history_excerpt": dropped_text,
                        "note": str(args.get("reason") or ""),
                    },
                    ensure_ascii=False,
                )
                try:
                    res = llm.structured_json(
                        run_id=run_id,
                        audit=_NoopAudit(),
                        messages=[
                            {"role": "system", "content": sys},
                            {"role": "user", "content": user},
                        ],
                    )
                    publish_llm_interaction(
                        project_id=project_id,
                        run_id=run_id,
                        assistant_message_id=assistant_message_id,
                        step_index=0,
                        call_kind="structured_json",
                        profile=profile.model_dump() if hasattr(profile, "model_dump") else {},
                        request_messages=[
                            {"role": "system", "content": sys},
                            {"role": "user", "content": user},
                        ],
                        request_tools=None,
                        response=res,
                        compact_signal={
                            "is_compaction_call": True,
                            "reason": str(args.get("reason") or "CompactContext"),
                        },
                        compact_config_snapshot=_compact_config_snapshot(),
                    )
                    raw_obj = res.get("json") if isinstance(res, dict) else {}
                except Exception:
                    raw_obj = {}

                # If LLM failed to return useful evidence paths, deterministically extract from dropped.
                norm = _normalize_summary_obj(raw_obj)
                if not norm.get("evidence_paths"):
                    norm["evidence_paths"] = _extract_paths_deterministic(dropped)
                if not norm.get("plan_pointer") and plan_pointer_default is not None:
                    norm["plan_pointer"] = dict(plan_pointer_default)
                summary_obj = norm

            summary_msg = db_store.append_system_message(
                project_id=project_id,
                thread_id=thread_id,
                type="conversation_summary",
                content_text=json.dumps(summary_obj, ensure_ascii=False),
                content_ref=call.tool_call_id,
            )

            # State migration: DO NOT auto-mount files after compact.
            # We intentionally avoid writing evidence_paths into context_field.selected_paths/chips here,
            # because the UI treats context_field as "mounted files". Users can mount manually next turn.
            try:
                evidence_paths = summary_obj.get("evidence_paths")
                ep_list = evidence_paths if isinstance(evidence_paths, list) else []
                ep_list2 = [str(x).strip() for x in ep_list if isinstance(x, str) and str(x).strip().startswith("/")]
                # intentionally no mutation (no auto-mount)
            except Exception:
                # Non-blocking: Compact must still succeed even if migration fails.
                pass

            cutoff_created_at = None
            cutoff_message_id = None
            if cutoff_idx < len(convo):
                # IMPORTANT:
                # list_messages_effective uses `created_at > cutoff_created_at` (strictly greater).
                # If we store cutoff_created_at as the first-kept message's created_at,
                # that first-kept message will be excluded (off-by-one), often dropping the latest user query.
                # So we store cutoff_created_at as the last-dropped message's created_at instead.
                last_dropped = convo[cutoff_idx - 1] if cutoff_idx - 1 >= 0 else None
                first_kept = convo[cutoff_idx]
                if isinstance(last_dropped, dict) and last_dropped.get("created_at"):
                    cutoff_created_at = last_dropped.get("created_at")
                    cutoff_message_id = last_dropped.get("id")
                else:
                    cutoff_created_at = first_kept.get("created_at")
                    cutoff_message_id = first_kept.get("id")
            else:
                # keep none -> cutoff is "now"
                cutoff_created_at = datetime.utcnow().isoformat()

            marker_obj = {
                "cutoff_created_at": cutoff_created_at,
                "cutoff_message_id": cutoff_message_id,
                "kept_turns": int(turns),
                "kept_msgs": len(kept),
                "kept_tokens_est": sum(_rough_msg_tokens(m) for m in kept),
                "dropped_msgs": len(dropped),
                "dropped_tokens_est": sum(_rough_msg_tokens(m) for m in dropped),
                "params_snapshot": {
                    "trigger_tokens": int(getattr(settings, "compact_trigger_tokens", 0) or 0),
                    "target_tokens": int(getattr(settings, "compact_target_tokens", 0) or 0),
                    "keep_turns": int(settings.compact_keep_turns),
                    "keep_max_tokens": int(getattr(settings, "compact_keep_max_tokens", 0) or 0),
                },
                "summary_message_id": summary_msg.get("id"),
                "created_at": datetime.utcnow().isoformat(),
            }

            marker_msg = db_store.append_system_message(
                project_id=project_id,
                thread_id=thread_id,
                type="context_compact_marker",
                content_text=json.dumps(marker_obj, ensure_ascii=False),
                content_ref=str(summary_msg.get("id") or ""),
            )

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"compact: wrote summary={summary_msg.get('id')} marker={marker_msg.get('id')} cutoff_created_at={cutoff_created_at}\n",
                message_id=assistant_message_id,
            )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "done", "pct": 100, "summary_id": summary_msg.get("id"), "marker_id": marker_msg.get("id")},
                message_id=assistant_message_id,
            )

            return {
                "ok": True,
                "tool_name": name,
                "summary_message_id": summary_msg.get("id"),
                "marker_message_id": marker_msg.get("id"),
                "cutoff_created_at": cutoff_created_at,
                "cutoff_message_id": cutoff_message_id,
                "kept_turns": int(turns),
                "kept_tokens_est": marker_obj.get("kept_tokens_est"),
                "dropped_tokens_est": marker_obj.get("dropped_tokens_est"),
                "params_snapshot": marker_obj.get("params_snapshot"),
            }

        if name == "ListDir":
            path = str(args.get("path") or "/")
            ignore_globs = args.get("ignore_globs") or []
            p = resolve_path(project_id=project_id, input_path=path)
            if not p.exists() or not p.is_dir():
                raise ToolError("dir_not_found")
            entries = _iter_dir_entries(p, ignore_globs=ignore_globs)
            result = {"ok": True, "tool_name": name, "path": path, "entries": entries}
            # Publish output for Crystal Trace
            output_preview = f"Found {len(entries)} entries in {path}\n" + "\n".join(entries[:20])
            if len(entries) > 20:
                output_preview += f"\n... and {len(entries) - 20} more"
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=output_preview,
                message_id=assistant_message_id,
            )
            return result

        if name == "UseSkill":
            skill_query = str(args.get("name") or "").strip()
            resource = str(args.get("resource") or "").strip() or None

            skill_dir = resolve_skill_dir(project_id, skill_query)
            if skill_dir is None:
                available = list_skill_names(project_id)
                hint = f" 可用: {', '.join(available)}" if available else ""
                raise ToolError(f"skill_not_found:{skill_query}{hint}")

            # Resolve display name from frontmatter for streams/result.
            skill_md_path = skill_dir / "SKILL.md"
            try:
                skill_display_name, _ = _read_skill_meta(skill_md_path)
            except Exception:
                skill_display_name = skill_dir.name

            _SUBRESOURCE_DIRS = ("workflows", "templates", "checklists", "references")
            _PLAN_HINT = (
                "已加载 Skill SOP。若当前没有 active plan，下一步必须调用 CreatePlan，"
                "基于该 SOP 拆解细粒度、可验收步骤，等待用户确认后再执行。"
            )
            _PLAN_TRIGGER = {
                "required": True,
                "next_tool": "CreatePlan",
                "instruction": _PLAN_HINT,
            }

            def _list_resources(base: Path) -> list[str]:
                out: list[str] = []
                for sub in _SUBRESOURCE_DIRS:
                    d = base / sub
                    if not d.is_dir():
                        continue
                    for f in sorted(d.rglob("*")):
                        if f.is_file():
                            out.append(str(f.relative_to(base)).replace("\\", "/"))
                return out

            if resource:
                raw = resource.lstrip("/")
                if ".." in raw.split("/"):
                    raise ToolError("path_traversal_attempt")
                target = (skill_dir / raw).resolve()
                try:
                    target.relative_to(skill_dir.resolve())
                except ValueError as e:
                    raise ToolError("path_traversal_attempt") from e
                if not target.is_file():
                    raise ToolError(f"resource_not_found:{resource}")
                try:
                    content = target.read_text(encoding="utf-8")
                except OSError as e:
                    raise ToolError(f"read_error:{e}") from e
                stream_label = f"技能：{skill_display_name} · {raw}"
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=call.tool_call_id,
                    channel="log",
                    chunk=stream_label + "\n" + content[:2000],
                    message_id=assistant_message_id,
                )
                return {
                    "ok": True,
                    "tool_name": name,
                    "skill": skill_display_name,
                    "resource": raw,
                    "content": content,
                }

            if not skill_md_path.is_file():
                raise ToolError(f"skill_md_missing:{skill_display_name}")
            try:
                content = skill_md_path.read_text(encoding="utf-8")
            except OSError as e:
                raise ToolError(f"read_error:{e}") from e
            resources = _list_resources(skill_dir)
            stream_label = f"技能：{skill_display_name}"
            preview = content[:2000]
            if len(content) > 2000:
                preview += "\n...(truncated in stream)..."
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=stream_label + "\n" + preview,
                message_id=assistant_message_id,
            )
            return {
                "ok": True,
                "tool_name": name,
                "skill": skill_display_name,
                "content": content,
                "resources": resources,
                "plan_hint": _PLAN_HINT,
                "plan_trigger": _PLAN_TRIGGER,
            }

        if name == "UseMemory":
            path_arg = str(args.get("path") or "").strip()
            skill_arg = str(args.get("skill") or "").strip()
            query = str(args.get("query") or "").strip()

            _MEMORY_HINT = (
                "相关标题命中时，用 path 或 skill 读取全文；沉淀新经验用 WriteMemory，勿手写 Markdown。"
            )

            # path 优先于 skill
            if path_arg:
                try:
                    validate_memory_filename(path_arg)
                except ValueError:
                    raise ToolError("invalid_memory_path")
                target = resolve_memory_path(project_id, path_arg)
                if target is None:
                    raise ToolError(f"memory_not_found:{path_arg}")
                try:
                    content = target.read_text(encoding="utf-8")
                except OSError as e:
                    raise ToolError(f"read_error:{e}") from e
                titles = scan_entry_titles(target, max_titles=100)
                matched = filter_titles_by_query(titles, query)
                rel = f"{MEMORY_REL_PREFIX}{path_arg}"
                stream_label = f"记忆：{path_arg}"
                preview = content[:2000]
                if len(content) > 2000:
                    preview += "\n...(truncated in stream)..."
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=call.tool_call_id,
                    channel="log",
                    chunk=stream_label + "\n" + preview,
                    message_id=assistant_message_id,
                )
                return {
                    "ok": True,
                    "tool_name": name,
                    "path": rel,
                    "entries": titles,
                    "matched_titles": matched if query else titles,
                    "content": content,
                    "memory_hint": _MEMORY_HINT,
                }

            if skill_arg:
                target, expected = resolve_memory_by_skill(project_id, skill_arg)
                files = list_memory_files(project_id)
                candidates = [f["rel_path"] for f in files]
                if target is None:
                    return {
                        "ok": True,
                        "tool_name": name,
                        "skill": skill_arg,
                        "expected_path": f"{MEMORY_REL_PREFIX}{expected}",
                        "files": candidates,
                        "entries": [],
                        "message": f"暂无 {expected}；可用 memory 文件见 files。",
                        "memory_hint": _MEMORY_HINT,
                    }
                try:
                    content = target.read_text(encoding="utf-8")
                except OSError as e:
                    raise ToolError(f"read_error:{e}") from e
                titles = scan_entry_titles(target, max_titles=100)
                matched = filter_titles_by_query(titles, query)
                rel = f"{MEMORY_REL_PREFIX}{target.name}"
                stream_label = f"记忆：{skill_arg} · {target.name}"
                preview = content[:2000]
                if len(content) > 2000:
                    preview += "\n...(truncated in stream)..."
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=call.tool_call_id,
                    channel="log",
                    chunk=stream_label + "\n" + preview,
                    message_id=assistant_message_id,
                )
                return {
                    "ok": True,
                    "tool_name": name,
                    "skill": skill_arg,
                    "path": rel,
                    "entries": titles,
                    "matched_titles": matched if query else titles,
                    "content": content,
                    "memory_hint": _MEMORY_HINT,
                }

            # 默认：列出文件与标题索引
            files_meta = list_memory_files(project_id)
            entries_all: list[str] = []
            for fm in files_meta:
                entries_all.extend(fm.get("titles") or [])
            matched_all = filter_titles_by_query(entries_all, query)
            file_summaries = []
            for fm in files_meta:
                titles = fm.get("titles") or []
                shown = filter_titles_by_query(titles, query) if query else titles
                file_summaries.append(
                    {
                        "path": fm["rel_path"],
                        "entries": shown,
                    }
                )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"记忆索引：{len(files_meta)} 个文件\n",
                message_id=assistant_message_id,
            )
            return {
                "ok": True,
                "tool_name": name,
                "files": [f["rel_path"] for f in files_meta],
                "file_summaries": file_summaries,
                "entries": entries_all,
                "matched_titles": matched_all if query else entries_all,
                "memory_hint": _MEMORY_HINT,
            }

        if name == "WriteMemory":
            kind = str(args.get("kind") or "").strip().lower()
            target_name = str(args.get("target") or "").strip()
            title = str(args.get("title") or "").strip()
            fields = args.get("fields")
            source = str(args.get("source") or "").strip() or None

            if kind not in ("lesson", "fact"):
                raise ToolError("invalid_kind")
            if not title:
                raise ToolError("missing_title")
            if not isinstance(fields, dict):
                raise ToolError("invalid_fields")

            try:
                validate_memory_filename(target_name)
            except ValueError as e:
                raise ToolError(f"invalid_memory_target:{e}") from e

            rel_path = f"{MEMORY_REL_PREFIX}{target_name}"
            _enforce_write_allowlist(rel_path=rel_path)

            ws = workspace_root(project_id)
            mem_dir = ws / "atoms" / "memory"
            mem_dir.mkdir(parents=True, exist_ok=True)
            target_path = mem_dir / target_name

            if kind == "lesson":
                missing = validate_lesson_fields(fields)
                if missing:
                    raise ToolError(f"missing_lesson_fields:{','.join(missing)}")
                heading_kind = "Lesson"
                block = format_lesson_block(title=title, fields=fields, source=source)
                promote_hint = promote_hint_for_lesson(fields)
            else:
                missing = validate_fact_fields(fields)
                if missing:
                    raise ToolError(f"missing_fact_fields:{','.join(missing)}")
                heading_kind = "Fact"
                block = format_fact_block(title=title, fields=fields, source=source)
                promote_hint = None

            existing = ""
            if target_path.is_file():
                try:
                    existing = target_path.read_text(encoding="utf-8")
                except OSError as e:
                    raise ToolError(f"read_error:{e}") from e

            if entry_heading_exists(existing, heading_kind, title):
                return {
                    "ok": True,
                    "tool_name": name,
                    "duplicate": True,
                    "path": rel_path,
                    "title": title,
                    "message": f"条目已存在，未重复追加：## {heading_kind}: {title}",
                }

            new_content = (existing.rstrip() + "\n\n" + block).lstrip("\n") if existing.strip() else block
            try:
                target_path.write_text(new_content, encoding="utf-8")
            except OSError as e:
                raise ToolError(f"write_error:{e}") from e

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"沉淀记忆：{heading_kind} · {title} → {rel_path}\n",
                message_id=assistant_message_id,
            )
            result: dict[str, Any] = {
                "ok": True,
                "tool_name": name,
                "duplicate": False,
                "kind": kind,
                "path": rel_path,
                "title": title,
                "message": f"已追加 ## {heading_kind}: {title}",
            }
            if promote_hint:
                result["promote_hint"] = promote_hint
            return result

        if name == "ReadFile":
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            p = resolve_path(project_id=project_id, input_path=path)

            _BINARY_EXTS = {
                ".xlsx", ".xls", ".xlsm",
                ".docx", ".doc",
                ".pptx", ".ppt",
                ".pdf",
                ".zip", ".gz", ".tar", ".7z", ".rar",
                ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico",
                ".mp4", ".mp3", ".wav", ".avi", ".mov",
                ".exe", ".dll", ".so", ".dylib",
                ".pyc", ".class",
            }
            if p.suffix.lower() in _BINARY_EXTS:
                return {
                    "ok": False,
                    "tool_name": name,
                    "path": path,
                    "error_type": "BinaryFileNotSupported",
                    "error_message": (
                        f"ReadFile does not support binary format '{p.suffix}'. "
                        f"For documents (PDF/Word/Excel/PPT/CSV) use ReadDocument. "
                        f"For images use AnalyzeImage."
                    ),
                }

            offset = args.get("offset")
            limit = args.get("limit")
            try:
                meta = _read_text_with_meta(p, offset=offset, limit=limit)
            except ToolError as e:
                if str(e) == "file_not_found":
                    raise ToolError(
                        "file_not_found — 该路径在 workspace 内没有对应文件。"
                        f" 请求片段: {path!r}。"
                        " 中文/全角括号等文件名须与磁盘上完全一致；勿在词间插入空格。"
                        " 不确定时先用 Bash `ls` 或 ListDir 对照真实文件名。"
                    ) from e
                raise
            file_content = meta["content"]
            if meta["is_truncated"]:
                file_content += "\n...(truncated)..."

            result: dict[str, Any] = {
                "ok": True,
                "tool_name": name,
                "path": path,
                "content": file_content,
                "total_lines": meta["total_lines"],
                "total_bytes": meta["total_bytes"],
                "is_truncated": meta["is_truncated"],
            }
            if meta["is_truncated"]:
                # total_lines is None for large-file streaming reads (full scan would defeat the purpose)
                _tl = meta["total_lines"]
                _tl_str = str(_tl) if _tl is not None else "unknown (large file, use offset= to page)"
                result["truncation_note"] = (
                    f"Content was cut by the internal max_chars budget, NOT by limit=. "
                    f"Increasing limit= will NOT show more content. "
                    f"File stats: total_lines={_tl_str}, total_bytes={meta['total_bytes']}. "
                    f"Use offset= to page forward, or use Bash to process the file."
                )

            lines = file_content.splitlines()
            preview_lines = lines[:200]
            output_preview = f"Reading {path}\n" + "\n".join(preview_lines)
            if len(lines) > 200:
                output_preview += f"\n... ({len(lines) - 200} more lines)"
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=output_preview,
                message_id=assistant_message_id,
            )
            return result

        if name == "ReadDocument":
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            p = resolve_path(project_id=project_id, input_path=path)
            if not p.exists() or not p.is_file():
                raise ToolError("file_not_found")

            suffix = p.suffix.lower()
            if suffix not in _SUPPORTED_DOCUMENT_EXTS:
                raise ToolError(f"unsupported_document_format:{suffix}")

            max_chars = args.get("max_chars") or settings.budget_max_chars
            max_chars = int(max_chars)

            try:
                content = _extract_document(p, max_chars=max_chars)
            except DocumentExtractionError as e:
                raise ToolError(f"document_parse_failed:{e}") from e

            note = ""
            if suffix == ".pdf" and len(content.strip()) < 20:
                note = "疑似扫描/图片型 PDF，文本提取为空；请改用 AnalyzeImage 逐页识别。"
                result = {
                    "ok": True,
                    "tool_name": name,
                    "path": path,
                    "format": suffix,
                    "content": "",
                    "note": note,
                    "is_truncated": False,
                }
                emit_tool_stream(
                    project_id=project_id,
                    run_id=run_id,
                    tool_call_id=call.tool_call_id,
                    channel="log",
                    chunk=f"Reading document {path}\n{note}",
                    message_id=assistant_message_id,
                )
                return result

            is_truncated = content.endswith("\n...(truncated)...")

            result = {
                "ok": True,
                "tool_name": name,
                "path": path,
                "format": suffix,
                "content": content,
                "is_truncated": is_truncated,
            }

            lines = content.splitlines()
            preview_lines = lines[:200]
            output_preview = f"Reading document {path}\n" + "\n".join(preview_lines)
            if len(lines) > 200:
                output_preview += f"\n... ({len(lines) - 200} more lines)"
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=output_preview,
                message_id=assistant_message_id,
            )
            return result

        if name == "AnalyzeImage":
            path = str(args.get("path") or "")
            if path.startswith("http://") or path.startswith("https://"):
                raise ToolError("url_not_allowed")
            p = resolve_path(project_id=project_id, input_path=path)
            if not p.exists() or not p.is_file():
                raise ToolError("file_not_found")

            if not settings.vision_base_url or not settings.vision_model or not settings.vision_api_key:
                raise ToolError("vision_config_missing")

            prompt = str(args.get("prompt") or "").strip()
            if not prompt:
                raise ToolError("image_prompt_required")

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "load_image", "pct": 20},
                chunk=f"analyze_image: loading {path}\n",
                message_id=assistant_message_id,
            )

            data_url, mime = _image_data_url(p)

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "request", "pct": 60, "model": settings.vision_model},
                chunk=f"analyze_image: calling model={settings.vision_model}\n",
                message_id=assistant_message_id,
            )

            vision_profile = LLMProfile(
                id="vision",
                label="Vision",
                base_url=settings.vision_base_url,
                api_key=settings.vision_api_key,
                model=settings.vision_model,
                temperature=settings.vision_temperature,
                max_tokens=settings.llm_max_tokens,
                temperature_structured=settings.llm_temperature_structured,
            )
            client = LLMClient(profile=vision_profile)
            request_messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ]
            gen = client.chat_stream(
                run_id=run_id,
                audit=_NoopAudit(),
                messages=request_messages,
                tools=None,
            )
            it = iter(gen)
            content_chunks: list[str] = []
            resp = {}
            while True:
                try:
                    part = next(it)
                    if part:
                        content_chunks.append(part)
                        emit_tool_stream(
                            project_id=project_id,
                            run_id=run_id,
                            tool_call_id=call.tool_call_id,
                            channel="log",
                            chunk=part,
                            message_id=assistant_message_id,
                        )
                except StopIteration as e:
                    resp = e.value
                    break
            content = "".join(content_chunks).strip()
            publish_llm_interaction(
                project_id=project_id,
                run_id=run_id,
                assistant_message_id=assistant_message_id,
                step_index=0,
                call_kind="analyze_image",
                profile=vision_profile.model_dump() if hasattr(vision_profile, "model_dump") else {},
                request_messages=request_messages,
                request_tools=None,
                response={
                    "content": content,
                    "usage": resp.get("usage") if isinstance(resp, dict) else None,
                    "finish_reason": resp.get("finish_reason") if isinstance(resp, dict) else None,
                },
                compact_config_snapshot={
                    "trigger_tokens": settings.compact_trigger_tokens,
                    "target_tokens": settings.compact_target_tokens,
                    "keep_max_tokens": settings.compact_keep_max_tokens,
                },
            )
            result = {
                "ok": True,
                "tool_name": name,
                "path": path,
                "model_used": settings.vision_model,
                "mime_type": mime,
                "content": content,
            }
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=_truncate(f"\nanalyze_image: done ({path})", 2000),
                message_id=assistant_message_id,
            )
            return result

        if name == "GenerateImage":
            def _on_progress(chunk: str, progress: dict[str, Any] | None) -> None:
                if progress is not None:
                    emit_tool_stream(
                        project_id=project_id,
                        run_id=run_id,
                        tool_call_id=call.tool_call_id,
                        channel="progress",
                        progress=progress,
                        chunk=chunk,
                        message_id=assistant_message_id,
                    )
                elif chunk:
                    emit_tool_stream(
                        project_id=project_id,
                        run_id=run_id,
                        tool_call_id=call.tool_call_id,
                        channel="log",
                        chunk=chunk,
                        message_id=assistant_message_id,
                    )

            result = execute_generate_image(
                project_id=project_id,
                args=args,
                resolve_path_fn=resolve_path,
                image_data_url_fn=_image_data_url,
                on_progress=_on_progress,
            )
            saved_paths = result.get("paths") or [result.get("path")]
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=_truncate(
                    f"generate_image: saved {', '.join(str(p) for p in saved_paths if p)}\n",
                    2000,
                ),
                message_id=assistant_message_id,
            )
            return result

        if name == "WebSearch":
            query = str(args.get("query") or "").strip()
            if not query:
                raise ToolError("search_query_required")

            # Uses the DashScope native protocol (via the official dashscope SDK); only the native
            # protocol returns structured search sources (enable_source). SEARCH_BASE_URL is an
            # optional region override for the SDK base url (e.g. https://dashscope.aliyuncs.com/api/v1
            # or the -intl host); leave unset to use the SDK default.
            if not settings.search_model or not settings.search_api_key:
                raise ToolError("search_config_missing")

            # Build per-call search options. enable_source/enable_citation make sources traceable
            # so the main Agent reasons over cited material rather than a black-box summary.
            search_options: dict[str, Any] = {
                "forced_search": bool(args.get("forced_search", True)),
                "enable_source": True,
                "enable_citation": True,
                "citation_format": "[ref_<number>]",
            }
            if args.get("search_strategy"):
                search_options["search_strategy"] = str(args["search_strategy"])
            if args.get("freshness"):
                search_options["freshness"] = int(args["freshness"])

            request_messages = [{"role": "user", "content": query}]

            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="progress",
                progress={"stage": "request", "pct": 40, "model": settings.search_model},
                chunk=f"web_search: calling model={settings.search_model}\n",
                message_id=assistant_message_id,
            )

            if settings.search_base_url:
                dashscope.base_http_api_url = settings.search_base_url
            try:
                response = dashscope.Generation.call(
                    api_key=settings.search_api_key,
                    model=settings.search_model,
                    messages=request_messages,
                    enable_search=True,
                    search_options=search_options,
                    result_format="message",
                )
            except Exception as e:
                raise ToolError(f"search_request_failed:{type(e).__name__}:{e}")

            status = getattr(response, "status_code", 200)
            if status != 200:
                code = getattr(response, "code", "")
                msg = getattr(response, "message", "")
                hint = ""
                if "url error" in str(msg).lower():
                    hint = "（多为 SEARCH_MODEL 在该账号/地域不可用，请改用 qwen-flash / qwen-plus 等有效型号）"
                raise ToolError(f"search_failed:{code}:{msg}{hint}")

            out = response.output
            content = ""
            try:
                content = str(out["choices"][0]["message"]["content"] or "").strip()
            except Exception:
                content = ""
            try:
                raw_results = out["search_info"]["search_results"] or []
            except Exception:
                raw_results = []
            sources = [
                {
                    "index": r.get("index"),
                    "title": r.get("title"),
                    "url": r.get("url"),
                    "site_name": r.get("site_name"),
                }
                for r in raw_results
            ]

            publish_llm_interaction(
                project_id=project_id,
                run_id=run_id,
                assistant_message_id=assistant_message_id,
                step_index=0,
                call_kind="web_search",
                profile={"id": "search", "base_url": settings.search_base_url, "model": settings.search_model},
                request_messages=request_messages,
                request_tools=None,
                response={
                    "content": content,
                    "sources": sources,
                    "usage": getattr(response, "usage", None),
                    "request_id": getattr(response, "request_id", None),
                },
                compact_config_snapshot={
                    "trigger_tokens": settings.compact_trigger_tokens,
                    "target_tokens": settings.compact_target_tokens,
                    "keep_max_tokens": settings.compact_keep_max_tokens,
                },
            )
            result = {
                "ok": True,
                "tool_name": name,
                "query": query,
                "model_used": settings.search_model,
                "content": content,
                "sources": sources,
            }
            sources_preview = "\n".join(
                f"[{s.get('index')}] {s.get('title')} ({s.get('url')})" for s in sources[:10]
            )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=_truncate(f"web_search: {len(sources)} sources\n{sources_preview}\n", 2000),
                message_id=assistant_message_id,
            )
            return result

        if name == "SearchReplace":
            # Propose Mode: always stash, never apply directly
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            diff = str(args.get("diff") or "")
            _enforce_write_allowlist(rel_path=path)
            if not diff.strip():
                raise ToolError("empty_diff")
            
            stats = _diff_stats(diff)
            full_args: dict[str, Any] = {"path": path, "diff": diff}
            preview = {
                "path": path,
                "tool_name": name,
                "diff_preview": _truncate(diff, 4000),
                "diff_bytes": len(diff.encode("utf-8", errors="ignore")),
                "hunks": stats.get("hunks"),
                "add": stats.get("add"),
                "del": stats.get("del"),
            }

            # Normalize path format
            normalized_path = path if path.startswith("/") else f"/{path}"
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                large_payload_min_args={"path": path},
                message_template=f"Patch (unified diff) for '{normalized_path}' has been proposed and stashed (ID: {{approval_id}}). Please ask the user to approve it.",
            )
            # unreachable: _stash_approval_required raises ApprovalSuspended

        if name == "WriteFile":
            # Propose Mode: always stash, never apply directly
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            content = str(args.get("content") or "")
            _enforce_write_allowlist(rel_path=path)
            if not content.strip():
                raise ToolError("write_content_missing")

            full_args: dict[str, Any] = {"path": path, "content": content}
            preview = {
                "path": path,
                "tool_name": name,
                "content_preview": _truncate(content, 2000),
                "content_bytes": len(content.encode("utf-8", errors="ignore")),
            }

            # Normalize path format for consistency: always use leading slash to match file tree API format
            normalized_path = path if path.startswith("/") else f"/{path}"
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                large_payload_min_args={"path": path},
                message_template=f"Change to '{normalized_path}' has been proposed and stashed (ID: {{approval_id}}). Please ask the user to approve it.",
            )
            # unreachable: _stash_approval_required raises ApprovalSuspended

        if name == "DeleteFile":
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            if not path.strip():
                raise ToolError("path_required")
            _validate_soft_delete_or_raise(project_id=project_id, input_path=path)
            normalized_path = path if path.startswith("/") else f"/{path}"
            full_args = {"path": path}
            preview = {"tool_name": name, "path": normalized_path, "action": "soft_delete"}
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                message_template=f"Soft delete of '{normalized_path}' proposed (ID: {{approval_id}}). Please ask the user to approve.",
            )

        if name == "RestoreFile":
            path = str(args.get("path") or "")
            if not path.strip():
                raise ToolError("path_required")
            _, trash_name = _resolve_trash_item_or_raise(project_id=project_id, input_path=path)
            meta = read_trash_meta(project_id=project_id, trash_name=trash_name)
            restored_path: str | None = None
            try:
                restored_path = infer_restore_path(trash_name=trash_name, meta=meta)
            except HTTPException:
                restored_path = None
            normalized_path = path if path.startswith("/") else f"/{path}"
            full_args = {"path": path}
            preview: dict[str, Any] = {
                "tool_name": name,
                "path": normalized_path,
                "action": "restore",
            }
            if restored_path:
                preview["restored_path"] = restored_path
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                message_template=f"Restore of '{normalized_path}' proposed (ID: {{approval_id}}). Please ask the user to approve.",
            )

        if name == "PermanentDeleteFile":
            path = str(args.get("path") or "")
            if not path.strip():
                raise ToolError("path_required")
            _resolve_trash_item_or_raise(project_id=project_id, input_path=path)
            normalized_path = path if path.startswith("/") else f"/{path}"
            full_args = {"path": path}
            preview = {"tool_name": name, "path": normalized_path, "action": "permanent_delete"}
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                message_template=f"Permanent delete of '{normalized_path}' proposed (ID: {{approval_id}}). Please ask the user to approve.",
            )

        if name == "Bash":
            # Propose Mode: always stash, never execute directly
            command = str(args.get("command") or "")
            timeout_s = args.get("timeout_s")

            full_args: dict[str, Any] = {"command": command}
            if timeout_s is not None:
                try:
                    full_args["timeout_s"] = float(timeout_s)
                except Exception:
                    full_args["timeout_s"] = timeout_s

            preview = {
                "tool_name": name,
                "command_preview": _truncate(command, 2000),
                "timeout_s": full_args.get("timeout_s"),
                "cwd": "/",
                "network": "allowed_with_approval",
            }
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                message_template="Command has been proposed and stashed (ID: {approval_id}). Please ask the user to approve it.",
            )
            # unreachable: _stash_approval_required raises ApprovalSuspended

        if name == "Grep":
            path = str(args.get("path") or "/")
            pattern = str(args.get("pattern") or "")
            recursive = bool(args.get("recursive", True))
            if not pattern:
                raise ToolError("pattern_required")
            p = resolve_path(project_id=project_id, input_path=path)
            if not p.exists():
                raise ToolError("path_not_found")
            hits, gmeta = _grep(p, pattern=pattern, recursive=recursive, check_cancel=check_cancel)
            result = {"ok": True, "tool_name": name, "path": path, "pattern": pattern, "hits": hits, **gmeta}
            # Publish output for Crystal Trace (matches summary)
            output_preview = f"Searching for pattern '{pattern}' in {path}\nFound {len(hits)} matches:\n"
            for hit in hits[:20]:
                output_preview += f"  {hit.get('path')}:{hit.get('line')} {hit.get('text', '').strip()}\n"
            if len(hits) > 20:
                output_preview += f"  ... and {len(hits) - 20} more matches"
            if gmeta.get("truncated") or gmeta.get("timed_out") or gmeta.get("skipped_large"):
                output_preview += (
                    f"\n[bounded: truncated={gmeta.get('truncated')} timed_out={gmeta.get('timed_out')} "
                    f"files_scanned={gmeta.get('files_scanned')} skipped_large={gmeta.get('skipped_large')}]"
                )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=output_preview,
                message_id=assistant_message_id,
            )
            return result

        if name == "Glob":
            path = str(args.get("path") or "/")
            pattern = str(args.get("pattern") or "")
            if not pattern:
                raise ToolError("pattern_required")
            p = resolve_path(project_id=project_id, input_path=path)
            if not p.exists() or not p.is_dir():
                raise ToolError("dir_not_found")
            matches, gmeta = _glob(
                p,
                pattern=pattern,
                max_results=int(settings.glob_max_results),
                max_entries=int(settings.glob_max_entries),
                check_cancel=check_cancel,
            )
            result = {"ok": True, "tool_name": name, "path": path, "pattern": pattern, "matches": matches, **gmeta}
            output_preview = f"Glob '{pattern}' in {path}\nFound {len(matches)} files:\n" + "\n".join(matches[:20])
            if len(matches) > 20:
                output_preview += f"\n... and {len(matches) - 20} more"
            if gmeta.get("truncated"):
                output_preview += f"\n[bounded: truncated=true scanned={gmeta.get('scanned')}]"
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=output_preview,
                message_id=assistant_message_id,
            )
            return result

        if name == "CreatePlan":
            # Structural Tool: creates a new plan or performs a major Re-plan.
            # Invariant: at most one active plan per run. We now allow OVERWRITING.
            title = str(args.get("title") or "").strip()
            brief = str(args.get("brief") or "").strip()
            steps_input = args.get("steps") or []
            replan_reason = str(args.get("replan_reason") or "").strip()

            if not title:
                raise ToolError("title_is_required_for_new_plans")
            if not brief:
                raise ToolError("brief_is_required")
            brief_err = validate_plan_brief(brief)
            if brief_err:
                raise ToolError(brief_err)
            if not isinstance(steps_input, list) or len(steps_input) == 0:
                raise ToolError("plan_steps_required")

            plan_id = f"plan_{uuid.uuid4().hex[:12]}"
            now_iso = datetime.utcnow().isoformat() + "Z"
            
            # Generate step_id for each step and respect provided status
            plan_steps = []
            for i, step_input in enumerate(steps_input):
                step_id = f"step_{uuid.uuid4().hex[:8]}"
                step_title = str(step_input.get("title") or f"Step {i+1}")
                step_status = str(step_input.get("status") or "pending")
                step_desc = str(step_input.get("description") or "")
                step_done_criteria = step_input.get("done_criteria")
                step_artifacts = step_input.get("artifacts")
                step_obj: dict[str, Any] = {
                    "step_id": step_id,
                    "title": step_title,
                    "status": step_status,
                    "description": step_desc,
                }
                if isinstance(step_done_criteria, str) and step_done_criteria.strip():
                    step_obj["done_criteria"] = step_done_criteria.strip()
                if isinstance(step_artifacts, list):
                    step_obj["artifacts"] = [str(x) for x in step_artifacts if str(x).strip()]
                plan_steps.append(step_obj)

            # Auto-align current_step_index to the first non-done step
            current_step_index = 0
            for i, s in enumerate(plan_steps):
                if s.get("status") in ("running", "pending"):
                    current_step_index = i
                    break

            plan_data = {
                "plan_id": plan_id,
                "title": title,
                "brief": brief,
                "replan_reason": replan_reason if replan_reason else None,
                "status": "active",
                "created_at": now_iso,
                "confirmed_at": None, # Force HITL reset for structural changes
                "finished_at": None,
                "summary": None,
                "steps": plan_steps,
                "current_step_index": current_step_index,
            }

            plan_json = json.dumps(plan_data, ensure_ascii=False)
            db_store.update_run_step(
                project_id=project_id,
                run_id=run_id,
                current_step=plan_json,
            )

            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="plan_created",
                payload={**plan_data, "message_id": assistant_message_id},
            )

            msg = f"Plan '{title}' created with {len(plan_steps)} steps."
            if replan_reason:
                msg = f"Re-planned: {title}. Reason: {replan_reason}"

            result = {
                "ok": True,
                "plan_id": plan_id,
                "message": msg,
            }
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"{msg}\n",
                message_id=assistant_message_id,
            )
            return result

        if name == "UpdatePlan":
            # Operational Tool: progress tracking or detail refinement.
            # Read current plan from DB (default target).
            run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
            current_step_json = run_rec.get("current_step")
            if not current_step_json:
                raise ToolError("no_active_plan")

            # Reject unknown fields to avoid silent no-ops
            allowed_keys = {
                "plan_id",
                "step_id",
                "current_step_index",
                "status",
                "done_criteria",
                "artifacts",
                "brief",
                "confirm",
                "advance",
                "add_step",
            }
            unknown = sorted([k for k in (args or {}).keys() if k not in allowed_keys])
            if unknown:
                raise ToolError("unsupported_fields:" + ",".join(unknown))

            try:
                plan_data = json.loads(current_step_json)
            except Exception:
                raise ToolError("invalid_plan_json")

            if not isinstance(plan_data, dict) or not plan_data.get("plan_id"):
                raise ToolError("invalid_plan_json")

            # plan_id is optional: if provided, must match.
            plan_id_arg = str(args.get("plan_id") or "").strip()
            if plan_id_arg and plan_data.get("plan_id") != plan_id_arg:
                raise ToolError("plan_id_mismatch")
            plan_id = str(plan_data.get("plan_id") or plan_id_arg or "")

            steps = plan_data.get("steps") if isinstance(plan_data.get("steps"), list) else []

            def _current_step_index() -> int:
                if not steps:
                    return 0
                cur_idx = plan_data.get("current_step_index")
                cur_idx2 = cur_idx if isinstance(cur_idx, int) else 0
                return max(0, min(cur_idx2, len(steps) - 1))

            def _resolve_step_index() -> int | None:
                # 1) step_id
                sid = args.get("step_id")
                if sid:
                    sid2 = str(sid)
                    for i, st in enumerate(steps):
                        if isinstance(st, dict) and st.get("step_id") == sid2:
                            return i
                # 2) current_step_index
                if "current_step_index" in (args or {}):
                    try:
                        sidx = int(args.get("current_step_index"))
                    except Exception:
                        sidx = None
                    if isinstance(sidx, int) and 0 <= sidx < len(steps):
                        return sidx
                return None

            def _target_step_index(resolved_index: int | None) -> int:
                if resolved_index is not None:
                    return resolved_index
                return _current_step_index()

            resolved_index = _resolve_step_index()
            target_index = _target_step_index(resolved_index)

            # `brief` is an OPTIONAL sub-intent of UpdatePlan. It must never abort the
            # primary mutation (advance / status / artifacts): otherwise a model that
            # bundles a sub-par brief with a legitimate step advance silently freezes
            # plan progress. So we validate it softly — skip the brief update and surface
            # a warning, but still apply the step change below.
            brief_warning: str | None = None
            if "brief" in args:
                brief_val = str(args.get("brief") or "").strip()
                brief_err = "brief_is_required" if not brief_val else validate_plan_brief(brief_val)
                if brief_err:
                    brief_warning = brief_err
                else:
                    plan_data["brief"] = brief_val

            # If caller explicitly provides current_step_index without status/advance/artifacts,
            # treat it as a pointer update to keep UI and execution aligned.
            if (
                resolved_index is not None
                and "current_step_index" in (args or {})
                and args.get("advance") is not True
                and args.get("status") is None
                and "done_criteria" not in args
                and "artifacts" not in args
            ):
                plan_data["current_step_index"] = resolved_index

            # Atomic advance: mark current step done, bump index, mark next running (if exists).
            if args.get("advance") is True:
                if not steps:
                    plan_data["current_step_index"] = 0
                else:
                    cur_idx = target_index
                    st = steps[cur_idx]
                    if isinstance(st, dict):
                        st["status"] = "done"
                    next_idx = min(cur_idx + 1, len(steps) - 1)
                    plan_data["current_step_index"] = next_idx
                    if next_idx != cur_idx:
                        stn = steps[next_idx]
                        if isinstance(stn, dict):
                            stn["status"] = "running"
                        # Keep at most one running step.
                        for j, st2 in enumerate(steps):
                            if j in (next_idx,) or not isinstance(st2, dict):
                                continue
                            if st2.get("status") == "running":
                                st2["status"] = "pending"

            # Update step status
            status = args.get("status")
            if status is not None:
                status_str = str(status)
                if status_str not in ("pending", "running", "done"):
                    raise ToolError("invalid_step_status")
                st = steps[target_index]
                if isinstance(st, dict):
                    st["status"] = status_str
                # Keep plan consistent: at most one running step.
                if status_str == "running":
                    for j, st2 in enumerate(steps):
                        if j == target_index or not isinstance(st2, dict):
                            continue
                        if st2.get("status") == "running":
                            st2["status"] = "pending"
                    # Align current_step_index to the running step.
                    plan_data["current_step_index"] = target_index
                elif "current_step_index" in (args or {}):
                    plan_data["current_step_index"] = target_index
            
            # Update step done_criteria / artifacts (optional)
            if "done_criteria" in args:
                st = steps[target_index]
                if isinstance(st, dict):
                    dc = args.get("done_criteria")
                    if dc is None or (isinstance(dc, str) and not dc.strip()):
                        st.pop("done_criteria", None)
                    else:
                        st["done_criteria"] = str(dc).strip()

            if "artifacts" in args:
                st = steps[target_index]
                if isinstance(st, dict):
                    arts = args.get("artifacts")
                    if arts is None:
                        st.pop("artifacts", None)
                    elif isinstance(arts, list):
                        st["artifacts"] = [str(x) for x in arts if str(x).strip()]
                    else:
                        raise ToolError("invalid_artifacts")

            # Confirm start of execution (unlock flag)
            if args.get("confirm") is True:
                plan_data["confirmed_at"] = datetime.utcnow().isoformat() + "Z"
            
            # Add new step if add_step provided
            if "add_step" in args:
                add_step_input = args.get("add_step")
                if isinstance(add_step_input, dict):
                    new_step_id = f"step_{uuid.uuid4().hex[:8]}"
                    new_step_title = str(add_step_input.get("title") or "New Step")
                    new_step_desc = str(add_step_input.get("description") or "")
                    new_done_criteria = add_step_input.get("done_criteria")
                    new_artifacts = add_step_input.get("artifacts")
                    new_step: dict[str, Any] = {
                        "step_id": new_step_id,
                        "title": new_step_title,
                        "status": "pending",
                        "description": new_step_desc,
                    }
                    if isinstance(new_done_criteria, str) and new_done_criteria.strip():
                        new_step["done_criteria"] = new_done_criteria.strip()
                    if isinstance(new_artifacts, list):
                        new_step["artifacts"] = [str(x) for x in new_artifacts if str(x).strip()]
                    plan_data.setdefault("steps", []).append(new_step)

            # Auto-heal: align current_step_index to the first non-done step,
            # unless advance=True already handled it atomically.
            # This is idempotent — if the agent advanced correctly it's a no-op;
            # if it forgot to advance, the pointer self-corrects before persisting.
            if args.get("advance") is not True and steps:
                for _i, _s in enumerate(steps):
                    if isinstance(_s, dict) and _s.get("status") != "done":
                        plan_data["current_step_index"] = _i
                        break

            # Write back to DB
            plan_json = json.dumps(plan_data, ensure_ascii=False)
            db_store.update_run_step(
                project_id=project_id,
                run_id=run_id,
                current_step=plan_json,
            )

            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="plan_updated",
                payload={**plan_data, "message_id": assistant_message_id},
            )

            # Detect if a step was just completed, to prompt memory checkpoint.
            _step_just_done = (
                args.get("advance") is True
                or args.get("status") == "done"
            )

            result = {
                "ok": True,
                "plan_id": plan_id,
                "message": f"Plan '{plan_data.get('title')}' updated.",
            }
            if brief_warning:
                # Step change still applied; only the brief was rejected.
                result["brief_warning"] = brief_warning
                result["message"] += (
                    f" (brief 未更新：{brief_warning}；如需修改概述请单独用 UpdatePlan(brief=...) 重试)"
                )
            if _step_just_done:
                result["memory_hint"] = (
                    "【记忆检查点】本步骤已完成。在推进下一步之前，请评估本步是否产生了值得沉淀的新经验（工具报错修复、边界条件发现、项目规律确认）。"
                    "若有：用 WriteMemory(kind=lesson|fact) 结构化追加到对应 atoms/memory/ 文件（自动去重）；"
                    "可先 UseMemory(skill/path) 回看已有条目。"
                    "若无新经验：直接跳过，继续推进下一步。"
                )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"Updated plan '{plan_data.get('title')}'.\n",
                message_id=assistant_message_id,
            )
            return result

        if name == "CheckPlan":
            run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
            current_step_json = run_rec.get("current_step")
            if not current_step_json:
                raise ToolError("no_active_plan")
            try:
                plan_data = json.loads(current_step_json)
            except Exception as e:
                raise ToolError("invalid_plan_json")
            if not isinstance(plan_data, dict) or not plan_data.get("plan_id"):
                raise ToolError("invalid_plan_json")

            plan_id_arg = str(args.get("plan_id") or "").strip()
            if plan_id_arg and str(plan_data.get("plan_id") or "") != plan_id_arg:
                raise ToolError("plan_id_mismatch")

            # Return a lean version of the plan to avoid context bloat and SSE issues.
            steps = plan_data.get("steps") if isinstance(plan_data.get("steps"), list) else []
            cur_idx = plan_data.get("current_step_index")
            cur_idx2 = cur_idx if isinstance(cur_idx, int) else 0

            lean_plan = {
                "plan_id": plan_data.get("plan_id"),
                "title": plan_data.get("title"),
                "status": plan_data.get("status"),
                "current_step_index": cur_idx2,
                "steps_total": len(steps),
                "confirmed_at": plan_data.get("confirmed_at"),
            }
            lean_plan["steps_manifest"] = [
                {"step_id": s.get("step_id"), "title": s.get("title")}
                for s in steps
                if isinstance(s, dict)
            ]
            lean_plan["steps"] = list(lean_plan["steps_manifest"])
            if 0 <= cur_idx2 < len(steps):
                lean_plan["current_step"] = steps[cur_idx2]

            result = {"ok": True, "tool_name": name, "plan": lean_plan}
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"Checked plan '{lean_plan.get('title')}' ({lean_plan.get('plan_id')}).\n",
                message_id=assistant_message_id,
            )
            return result

        if name == "FinishPlan":
            # Read current plan from DB
            run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
            current_step_json = run_rec.get("current_step")
            if not current_step_json:
                raise ToolError("no_active_plan")

            try:
                plan_data = json.loads(current_step_json)
            except Exception:
                raise ToolError("invalid_plan_json")

            if not isinstance(plan_data, dict) or not plan_data.get("plan_id"):
                raise ToolError("invalid_plan_json")

            # plan_id is optional: if provided, must match.
            plan_id_arg = str(args.get("plan_id") or "").strip()
            if plan_id_arg and plan_data.get("plan_id") != plan_id_arg:
                raise ToolError("plan_id_mismatch")
            plan_id = str(plan_data.get("plan_id") or plan_id_arg or "")

            # Update plan status
            cancel = args.get("cancel") is True
            now_iso = datetime.utcnow().isoformat() + "Z"
            plan_data["status"] = "cancelled" if cancel else "finished"
            plan_data["finished_at"] = now_iso
            if cancel:
                plan_data["cancelled_at"] = now_iso
            summary = args.get("summary")
            if summary:
                plan_data["summary"] = str(summary)

            archived_path: str | None = None
            if not cancel:
                try:
                    archived_path = archive_finished_plan(
                        project_id=project_id,
                        plan_data=plan_data,
                    )
                except Exception:
                    pass

            # Persist finished snapshot via events, then clear active plan from run state.
            # (History remains replayable via events table.)
            db_store.update_run_step(project_id=project_id, run_id=run_id, current_step=None)

            finished_payload = {**plan_data, "message_id": assistant_message_id}
            if archived_path:
                finished_payload["archived_path"] = archived_path

            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="plan_finished",
                payload=finished_payload,
            )

            result = {
                "ok": True,
                "plan_id": plan_id,
                "title": str(plan_data.get("title") or ""),
                "summary": str(plan_data.get("summary") or ""),
                "artifacts": aggregate_plan_artifacts(plan_data),
                "message": f"Plan '{plan_data.get('title')}' finished.",
            }
            if archived_path:
                result["archived_path"] = archived_path
            # 收尾沉淀检查点（仅完成、非取消时触发）。守 §11「memory 不是垃圾桶」+ §03.6 越用越稳。
            if not cancel:
                result["memory_hint"] = (
                    "【沉淀检查点】任务收尾。仅沉淀**可复用**经验（失败教训/边界条件/已验证业务规律/有效工作流）——"
                    "**严禁**把任务进度、临时结论、半成品写入外脑（memory 不是垃圾桶）。"
                    "有则用 WriteMemory 追加 Lesson/Fact（自动去重、统一格式）；可先 UseMemory 回看已有条目。"
                    "若 WriteMemory 返回 promote_hint，**提议**晋升到 atoms/skills/，不擅自修改 Skill。"
                    "无新经验则直接结束。"
                )
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
                channel="log",
                chunk=f"Finished plan '{plan_data.get('title')}'.\n",
                message_id=assistant_message_id,
            )
            return result

        elif name == "TriggerWorkflow":
            return _exec_register_workflow(
                args,
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
            )

        elif name == "GetJobStatus":
            return _exec_get_job_status(
                args,
                project_id=project_id,
                run_id=run_id,
                tool_call_id=call.tool_call_id,
            )

        elif name == "ListRecentJobs":
            return _exec_list_recent_jobs(args, project_id=project_id)

        elif name == "CancelJob":
            return _exec_cancel_job(args)

        raise ToolError(f"unknown_tool:{name}")




tool_runtime = ToolRuntime()


class _NoopAudit:
    def append_llm_call(self, *_args: Any, **_kwargs: Any) -> None:
        return
