"""Deterministic plan confirmation intent detection and DB unlock."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from ..db.store import db_store
from ..events import event_bus

# Whole-message or short affirmative phrases (normalized match).
_CONFIRM_PHRASES: frozenset[str] = frozenset({
    "开始执行",
    "确认开始",
    "确认开始执行",
    "确认",
    "开始",
    "执行",
    "可以",
    "没问题",
    "ok",
    "go",
    "yes",
    "y",
})

_NEGATION_PREFIXES: tuple[str, ...] = (
    "不要",
    "别",
    "先别",
    "暂不",
    "不要先",
    "先不要",
    "还不能",
    "还不能开始",
)


def _normalize_confirm_text(text: str) -> str:
    t = (text or "").strip()
    t = t.replace("\u3000", " ").replace("\u00a0", " ")
    t = re.sub(r"\s+", "", t)
    return t.lower() if t.isascii() else t


def is_plan_confirm_intent(text: str) -> bool:
    """Return True when user text expresses intent to confirm and start the plan."""
    raw = (text or "").strip()
    if not raw:
        return False

    norm = _normalize_confirm_text(raw)
    if not norm:
        return False

    for prefix in _NEGATION_PREFIXES:
        if norm.startswith(prefix):
            return False

    if norm in _CONFIRM_PHRASES:
        return True

    # Allow trailing punctuation on short affirmatives.
    stripped = norm.rstrip("。.!！?？,，;；")
    return stripped in _CONFIRM_PHRASES


def _load_active_plan(project_id: str, run_id: str) -> dict[str, Any] | None:
    try:
        run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    except KeyError:
        return None
    current_step_json = run_rec.get("current_step")
    if not isinstance(current_step_json, str) or not current_step_json.strip():
        return None
    try:
        plan_data = json.loads(current_step_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(plan_data, dict):
        return None
    if plan_data.get("status") != "active":
        return None
    return plan_data


def confirm_active_plan(*, project_id: str, run_id: str) -> bool:
    """
    Write confirmed_at for the active unconfirmed plan.
    Returns True if confirmation was applied; False if no-op.
    """
    plan_data = _load_active_plan(project_id=project_id, run_id=run_id)
    if not plan_data:
        return False
    if plan_data.get("confirmed_at"):
        return False

    plan_data["confirmed_at"] = datetime.utcnow().isoformat() + "Z"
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
        payload={**plan_data, "message_id": None},
    )
    return True
