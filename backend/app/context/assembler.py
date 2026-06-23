from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import json

from ..db.store import db_store
from ..settings import settings
from ..workspace.paths import workspace_root
from .prompts import get_system_prompt
from .skill_index import build_skill_index

@dataclass(frozen=True)
class AssembledContext:
    messages: list[dict[str, Any]]
    context_manifest: dict[str, Any]


def _turns_for_anchor(all_turns: list[dict[str, Any]], anchor_turn_id: str) -> list[dict[str, Any]]:
    """
    Slice turns visible for this runner invocation.

    anchor_turn_id is always the *user* turn this run is anchored to (initial send or
    approval resume). Turns are ordered by created_at (user/assistant interleaved).

    Wrong: cut strictly at the user row → drops every assistant turn after that user,
    so after approval resume the model sees only the user message and repeats work.

    Right: include the anchor user turn and every following turn until the next *user*
    turn (exclusive). That keeps all assistant segments for this user message (including
    multiple assistant turns from resume / multi-step) while still excluding queued
    future user messages.
    """
    idx: int | None = None
    for i, t in enumerate(all_turns):
        if str(t.get("id") or "") == anchor_turn_id:
            idx = i
            break
    if idx is None:
        return all_turns

    end = idx + 1
    while end < len(all_turns) and str(all_turns[end].get("role") or "") != "user":
        end += 1
    return all_turns[:end]


def assemble_context(
    *,
    project_id: str,
    run_id: str,
    user_text: str,
    thread_id: str,
    history_limit: int | None = None,
    user_message_id: str | None = None,  # kept for call-site compat; treated as user_turn_id
) -> AssembledContext:
    """
    Context assembly from turns/parts (canonical transcript source).

    Builds the LLM message history from durable turns/parts, replacing the
    old messages-table approach.  The structure mirrors what the runner writes:
      - user turn  → {"role": "user", "content": text}
      - assistant turn with text parts → {"role": "assistant", "content": text}
      - assistant turn with tool_call parts → {"role": "assistant", "content": ..., "tool_calls": [...]}
      - tool_call part result → {"role": "tool", "tool_call_id": ..., "content": ...}

    user_message_id (legacy name) is treated as user_turn_id: when set, history
    includes that user turn plus all assistant continuations until the next user turn
    (so queued future user inputs stay out, but resume/approval assistant turns stay in).
    """
    # ── pinned: project constitution (L1) ─────────────────────────────────────
    # Canonical: ATOMS.md. Secondary: atoms/atoms.md (pre-migration / edge cases).
    # Workspace init migrates legacy `.atoms/` → `atoms/` and seeds ATOMS.md — no third path here.
    atoms_md = ""
    atoms_source = None
    root = workspace_root(project_id)
    for rel, label in (("ATOMS.md", "ATOMS.md"), ("atoms/atoms.md", "atoms/atoms.md")):
        p = root / rel
        if not p.is_file():
            continue
        try:
            atoms_md = p.read_text(encoding="utf-8")
            atoms_source = label
            break
        except OSError:
            continue

    # ── history from turns/parts ───────────────────────────────────────────────
    limit = settings.context_history_limit if history_limit is None else history_limit
    anchor_turn_id = (user_message_id or "").strip() or None

    # Load all non-superseded turns for this run, ordered by created_at.
    all_turns = db_store.list_turns_with_parts(
        project_id=project_id,
        run_id=run_id,
        include_superseded=False,
        limit=limit * 4,  # over-fetch; we trim by token budget later
    )

    # Honor the latest compact marker: CompactContext writes a summary (injected into
    # `state` below) plus a marker carrying `cutoff_created_at` (the last-dropped message's
    # created_at, see runtime.py CompactContext). Drop turns at/before that cutoff so the
    # assembled context actually shrinks after compaction. Without this, compact is a no-op
    # for token cost and the runner's auto-compact loop spins the summarizer every turn.
    # (Single source of truth: the marker is consumed here, not via list_messages_effective.)
    marker = db_store.get_latest_compact_marker(project_id=project_id, thread_id=thread_id)
    cutoff: str | None = None
    marker_raw = marker.get("content_text") if isinstance(marker, dict) else None
    if isinstance(marker_raw, str) and marker_raw.strip():
        try:
            obj = json.loads(marker_raw)
        except json.JSONDecodeError:
            obj = None
        c = obj.get("cutoff_created_at") if isinstance(obj, dict) else None
        cutoff = c.strip() if isinstance(c, str) and c.strip() else None
    if cutoff:
        # ISO timestamps are lexicographically comparable; turn.created_at shares the format
        # with the part created_at the cutoff was derived from. Strict `>` keeps first-kept on.
        all_turns = [t for t in all_turns if str(t.get("created_at") or "") > cutoff]

    if anchor_turn_id:
        all_turns = _turns_for_anchor(all_turns, anchor_turn_id)

    history_msgs: list[dict[str, Any]] = []

    for turn in all_turns:
        role = str(turn.get("role") or "")
        parts = turn.get("parts") or []

        if role == "system":
            continue  # control turns not visible to LLM

        if role == "user":
            text_parts = [p for p in parts if p.get("type") == "text"]
            text = " ".join(p.get("content_text") or "" for p in text_parts).strip()
            if text:
                history_msgs.append({"role": "user", "content": text})
            continue

        if role == "assistant":
            # Collect tool_call parts grouped by batch_id (in call_index order).
            tool_call_parts = [p for p in parts if p.get("type") == "tool_call"]
            text_parts = [p for p in parts if p.get("type") == "text"]

            if tool_call_parts:
                # Group by batch_id to emit one assistant+tool block per batch.
                batches: dict[str, list[dict[str, Any]]] = {}
                batch_order: list[str] = []
                for p in tool_call_parts:
                    bid = str(p.get("batch_id") or p["id"])
                    if bid not in batches:
                        batches[bid] = []
                        batch_order.append(bid)
                    batches[bid].append(p)

                # Text content that precedes the first tool batch (if any).
                pre_text = " ".join(p.get("content_text") or "" for p in text_parts).strip()

                for bid in batch_order:
                    batch_parts = sorted(batches[bid], key=lambda p: p.get("call_index") or 0)
                    tool_calls_api: list[dict[str, Any]] = []
                    tool_results: list[dict[str, Any]] = []

                    for p in batch_parts:
                        tc_id = str(p.get("tool_call_id") or p["id"])
                        try:
                            state = json.loads(p.get("state_json") or "{}")
                        except json.JSONDecodeError:
                            state = {}
                        tool_name = str(state.get("tool_name") or "")
                        args = state.get("arguments") or {}
                        result = state.get("result")
                        status = str(state.get("status") or "")

                        tool_calls_api.append({
                            "id": tc_id,
                            "type": "function",
                            "function": {
                                "name": tool_name,
                                "arguments": json.dumps(args, ensure_ascii=False) if not isinstance(args, str) else args,
                            },
                        })

                        # Only include result if tool completed (not approval_required/running).
                        if status in ("done", "error", "rejected") and result is not None:
                            tool_results.append({
                                "role": "tool",
                                "tool_call_id": tc_id,
                                "content": json.dumps(result, ensure_ascii=False) if not isinstance(result, str) else result,
                            })

                    if tool_calls_api:
                        history_msgs.append({
                            "role": "assistant",
                            "content": pre_text if bid == batch_order[0] else "",
                            "tool_calls": tool_calls_api,
                        })
                        history_msgs.extend(tool_results)
                        pre_text = ""  # only inject pre_text once
            else:
                # Pure text assistant turn.
                text = " ".join(p.get("content_text") or "" for p in text_parts).strip()
                if text:
                    history_msgs.append({"role": "assistant", "content": text})

    # Deterministic fallback: ensure user_text is present at the tail.
    ut = (user_text or "").strip()
    if ut:
        tail_has_exact = any(
            m.get("role") == "user" and str(m.get("content") or "").strip() == ut
            for m in history_msgs[-12:]
        )
        if not tail_has_exact:
            history_msgs.append({"role": "user", "content": ut})

    # ── state injection ────────────────────────────────────────────────────────
    state = ""

    # 1. Active plan facts (policy lives in PLAN_PROTOCOL; inject only pointer + progress)
    try:
        run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    except KeyError:
        run_rec = {}
    current_step_json = run_rec.get("current_step")
    if isinstance(current_step_json, str) and current_step_json.strip():
        try:
            plan_data = json.loads(current_step_json)
        except json.JSONDecodeError:
            plan_data = None
        if isinstance(plan_data, dict) and plan_data.get("status") == "active":
            plan_id = plan_data.get("plan_id")
            plan_title = plan_data.get("title") or "未命名计划"
            plan_status = plan_data.get("status")
            steps = plan_data.get("steps") or []
            curr_idx = plan_data.get("current_step_index", 0)
            curr_step_title = "未知步骤"
            if 0 <= curr_idx < len(steps):
                curr_step_title = steps[curr_idx].get("title") or "无标题步骤"
            confirmed_at = plan_data.get("confirmed_at")
            plan_confirmation_pending = confirmed_at is None
            state += "【运行态-活跃计划】\n"
            state += f"- Plan ID: {plan_id}\n"
            state += f"- Title: {plan_title} ({plan_status})\n"
            plan_brief = str(plan_data.get("brief") or "").strip()
            if plan_brief:
                if len(plan_brief) > 800:
                    plan_brief = plan_brief[:800] + "…"
                state += f"- Brief: {plan_brief}\n"
            state += f"- Progress: Step {curr_idx + 1}/{len(steps)}: {curr_step_title}\n"
            state += f"- plan_confirmation_pending: {str(plan_confirmation_pending).lower()}\n"
            if confirmed_at:
                state += f"- confirmed_at: {confirmed_at}\n"
            else:
                state += "- confirmed_at: (null — 等待用户确认或修改计划后再执行)\n"
            state += "\n"

    # 2. Conversation summary (messages table; v5.2 JSON narrative)
    summ = db_store.get_latest_conversation_summary(project_id=project_id, thread_id=thread_id)
    raw = (summ or {}).get("content_text")
    if isinstance(raw, str) and raw.strip():
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict):
            narrative = str(obj.get("narrative") or "").strip()
            if narrative:
                state += "【Conversation Summary（append-only）】\n" + narrative + "\n"

    # ── sanitize tool sequences ────────────────────────────────────────────────
    def _sanitize_tool_sequences(msgs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        out: list[dict[str, Any]] = []
        dropped = {"orphan_tool": 0, "orphan_tool_calls": 0, "dropped_tool_after_calls": 0}
        i = 0
        while i < len(msgs):
            m = msgs[i]
            if m.get("role") == "assistant" and isinstance(m.get("tool_calls"), list) and m.get("tool_calls"):
                tc_ids = [x.get("id") for x in m["tool_calls"] if isinstance(x, dict) and x.get("id")]
                k = len(tc_ids)
                ok = k > 0
                if ok:
                    for j in range(k):
                        idx = i + 1 + j
                        if idx >= len(msgs):
                            ok = False
                            break
                        tm = msgs[idx]
                        if tm.get("role") != "tool" or tm.get("tool_call_id") != tc_ids[j]:
                            ok = False
                            break
                if not ok:
                    dropped["orphan_tool_calls"] += 1
                    j = i + 1
                    while j < len(msgs) and msgs[j].get("role") == "tool":
                        dropped["dropped_tool_after_calls"] += 1
                        j += 1
                    i = j
                    continue
                out.append(m)
                for j in range(k):
                    out.append(msgs[i + 1 + j])
                i = i + 1 + k
                continue
            if m.get("role") == "tool":
                prev = out[-1] if out else None
                ok = False
                if isinstance(prev, dict) and prev.get("role") == "assistant" and isinstance(prev.get("tool_calls"), list):
                    ids = [x.get("id") for x in prev.get("tool_calls") if isinstance(x, dict)]
                    ok = m.get("tool_call_id") in ids
                if not ok:
                    dropped["orphan_tool"] += 1
                    i += 1
                    continue
            out.append(m)
            i += 1
        return out, dropped

    history2_sanitized, dropped_stats = _sanitize_tool_sequences(history_msgs)

    # ── build final messages ───────────────────────────────────────────────────
    sys_content = get_system_prompt()
    atoms_anchor_injected = False
    if atoms_md.strip():
        anchor = "【项目宪法在 ATOMS.md。如需规则细节，请 ReadFile('ATOMS.md')。】"
        sys_content = sys_content + "\n\n" + anchor + "\n"
        atoms_anchor_injected = True
    # Tier-0 外脑索引（skills name+description + memory 指针），每轮从外化状态重建。
    skill_index = build_skill_index(project_id)
    if skill_index.strip():
        sys_content = sys_content + "\n\n" + skill_index.strip() + "\n"
    if state:
        sys_content = sys_content + "\n\n" + state.strip() + "\n"

    messages = [{"role": "system", "content": sys_content}] + history2_sanitized

    manifest = {
        "history_count": len(history_msgs),
        "history_limit": limit,
        "atoms_md_loaded": bool(atoms_md.strip()),
        "atoms_source": atoms_source,
        "atoms_anchor_injected": atoms_anchor_injected,
        "sanitize_dropped": dropped_stats,
    }
    return AssembledContext(messages=messages, context_manifest=manifest)
