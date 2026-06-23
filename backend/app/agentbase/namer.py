from __future__ import annotations

import re
import threading
from typing import Any

from ..db.store import db_store
from ..llm import LLMClient
from ..settings import get_llm_profile


_DEFAULT_NAMES = {"New Chat", "Chat Run", "New Session", "Untitled"}

_inflight_guard = threading.Lock()
_inflight: set[tuple[str, str]] = set()


def _clean_title(s: str) -> str:
    s = (s or "").strip()
    # remove wrapping quotes
    s = re.sub(r'^\s*["“](.*)["”]\s*$', r"\1", s).strip()
    s = re.sub(r"\s+", " ", s).strip()
    # ultra-short fallback
    if not s:
        return "New Chat"
    # keep it short; avoid multi-line
    s = s.splitlines()[0].strip()
    return s[:24].strip()


def _should_name_run(run_name: str | None) -> bool:
    if not run_name:
        return True
    if run_name in _DEFAULT_NAMES:
        return True
    # heuristic: if still looks like a placeholder
    if run_name.lower().startswith("new chat"):
        return True
    return False


def generate_name(*, project_id: str, run_id: str, thread_id: str) -> str:
    """
    Generate a concise session title from the first few turns.
    Returns a short string; caller decides whether to persist it.
    """
    turns = db_store.list_turns_with_parts(
        project_id=project_id, run_id=run_id, include_superseded=False, limit=12
    )
    if not turns:
        return "New Chat"

    lines: list[str] = []
    for turn in turns:
        role = str(turn.get("role") or "")
        if role not in ("user", "assistant"):
            continue
        parts = turn.get("parts") or []
        text_parts = [p for p in parts if p.get("type") == "text"]
        text = " ".join(p.get("content_text") or "" for p in text_parts).strip()
        if not text:
            continue
        if role == "user":
            lines.append(f"用户：{text}")
        else:
            lines.append(f"助手：{text}")
        if len(lines) >= 8:
            break
    transcript = "\n".join(lines).strip()
    if not transcript:
        return "New Chat"

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    profile = get_llm_profile(run_rec.get("llm_profile_id"))
    if profile is None:
        return "New Chat"

    llm = LLMClient(profile=profile)
    resp = llm.chat(
        run_id=run_id,
        audit=_NoopAudit(),
        messages=[
            {
                "role": "system",
                "content": (
                    "你是一个对话命名器。根据对话内容给这次会话起一个简洁有力量的标题。\n"
                    "要求：只输出标题本身；中文优先；简短有力；不要标点、不要引号、不要解释。"
                ),
            },
            {"role": "user", "content": transcript},
        ],
        tools=None,
    )
    return _clean_title(str(resp.get("content") or ""))


def maybe_schedule_naming(*, project_id: str, run_id: str, thread_id: str) -> None:
    """
    Fire-and-forget: if run name is still default and we have enough signal, generate a name and persist it.
    Never raises.
    """
    try:
        run = db_store.get_run(project_id=project_id, run_id=run_id)
        if not _should_name_run(str(run.get("name") or "")):
            return

        # Need at least 2 turns with text before naming.
        turns = db_store.list_turns_with_parts(
            project_id=project_id, run_id=run_id, include_superseded=False, limit=6
        )
        text_count = sum(
            1 for t in turns
            if t.get("role") in ("user", "assistant")
            and any((p.get("content_text") or "").strip() for p in (t.get("parts") or []) if p.get("type") == "text")
        )
        if text_count < 2:
            return

        key = (project_id, run_id)
        with _inflight_guard:
            if key in _inflight:
                return
            _inflight.add(key)

        def _worker() -> None:
            try:
                title = generate_name(project_id=project_id, run_id=run_id, thread_id=thread_id)
                title = _clean_title(title)
                if _should_name_run(title):
                    return
                # Only update if still default (avoid racing user rename)
                cur = db_store.get_run(project_id=project_id, run_id=run_id)
                if _should_name_run(str(cur.get("name") or "")):
                    db_store.set_run_name(project_id=project_id, run_id=run_id, name=title)
            finally:
                with _inflight_guard:
                    _inflight.discard(key)

        threading.Thread(target=_worker, daemon=True).start()
    except Exception:
        return


class _NoopAudit:
    def append_llm_call(self, *_args: Any, **_kwargs: Any) -> None:
        return

