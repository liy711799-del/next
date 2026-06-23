from __future__ import annotations

import logging
import asyncio
import threading
import time
import uuid
import weakref
from typing import Any
import json

logger = logging.getLogger(__name__)

from ..context.assembler import _turns_for_anchor, assemble_context
from ..context.token_estimator import estimate_tokens_message
from ..db.store import db_store, truncate_tool_result_content
from ..events import event_bus
from ..llm import LLMClient
from ..llm.trace import publish_llm_interaction
from ..settings import get_llm_profile, settings
from .cancel_guard import RunCancelledError, cancel_guard
from .tools.registry import system_tools
from .tools.runtime import ApprovalSuspended, ToolCall, tool_runtime
from .namer import maybe_schedule_naming
from .control_notice_state import dumps_control_notice_state
from .plan_wrapup import (
    append_archive_footer,
    build_fallback_summary_text,
    build_plan_wrapup_instruction,
    build_wrapup_control_notice_text,
)

_run_locks: dict[tuple[str, str], threading.Lock] = {}
_run_locks_guard = threading.Lock()
# Per-event-loop asyncio locks for async runner (avoid holding threading.Lock across await).
_async_locks_by_loop: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_RUNNER_MAX_STEPS = 24
_RUNNER_TOOL_ONLY_CHECKPOINT_CALLS = 8
_RUNNER_TOOL_ONLY_CHECKPOINT_ELAPSED_S = 20.0
_TERMINAL_TOOL_PART_STATUSES = frozenset({"done", "error", "rejected", "cancelled"})
_BLOCKING_TOOL_PART_STATUSES = frozenset({"approval_required", "waiting_human"})


def _get_run_lock(project_id: str, run_id: str) -> threading.Lock:
    key = (project_id, run_id)
    with _run_locks_guard:
        lk = _run_locks.get(key)
        if lk is None:
            lk = threading.Lock()
            _run_locks[key] = lk
        return lk


def _async_lock_for_run(project_id: str, run_id: str) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    m = _async_locks_by_loop.get(loop)
    if m is None:
        m = {}
        _async_locks_by_loop[loop] = m
    key = (project_id, run_id)
    if key not in m:
        m[key] = asyncio.Lock()
    return m[key]


def _is_parallel_safe_tool(tools: list[dict[str, Any]], tool_name: str) -> bool:
    for t in tools:
        fn = t.get("function") if isinstance(t, dict) else None
        if not isinstance(fn, dict):
            continue
        if str(fn.get("name") or "") != tool_name:
            continue
        return bool(fn.get("x_parallel_safe") is True)
    return False


def _tc_write_paths(tc: dict[str, Any]) -> set[str]:
    """Output paths for file-writing safe tools (currently only GenerateImage), for collision guard."""
    if str(tc.get("name") or "") != "GenerateImage":
        return set()
    args = tc.get("arguments") or {}
    if not isinstance(args, dict):
        return set()
    out: set[str] = set()
    raw_paths = args.get("paths")
    if isinstance(raw_paths, list):
        for item in raw_paths:
            if isinstance(item, str) and item.strip():
                out.add(item.strip())
    p = args.get("path") or args.get("file_path") or args.get("filepath")
    if isinstance(p, str) and p.strip():
        out.add(p.strip())
    return out


def _partition_tool_batches(tool_calls: list[dict[str, Any]], tools: list[dict[str, Any]]) -> list[tuple[bool, list[dict[str, Any]]]]:
    batches: list[tuple[bool, list[dict[str, Any]]]] = []
    batch_write_paths: list[set[str]] = []  # per-batch set of GenerateImage output paths
    for tc in tool_calls:
        safe = _is_parallel_safe_tool(tools, str(tc.get("name") or ""))
        wpaths = _tc_write_paths(tc)
        # Same-path guard: two GenerateImage writing the SAME path must not run concurrently.
        collide = (
            safe
            and bool(batches)
            and batches[-1][0]
            and bool(wpaths)
            and bool(wpaths & batch_write_paths[-1])
        )
        if safe and batches and batches[-1][0] and not collide:
            batches[-1][1].append(tc)
            if wpaths:
                batch_write_paths[-1].update(wpaths)
        else:
            batches.append((safe, [tc]))
            batch_write_paths.append(set(wpaths) if wpaths else set())
    return batches


def _find_incomplete_tool_batch(
    parts: list[dict[str, Any]],
) -> tuple[str | None, list[dict[str, Any]]]:
    """Return the earliest executable remainder of a persisted tool batch.

    A resumed turn must finish a mutable batch before the model can receive a
    new request.  `parts` is the durable journal for that batch: completed
    calls are skipped, queued/running calls are returned in call order, and an
    approval that is still pending blocks resumption without reissuing it.
    """
    batches: dict[str, list[dict[str, Any]]] = {}
    batch_order: list[str] = []
    for part in parts:
        if part.get("type") != "tool_call":
            continue
        batch_id = str(part.get("batch_id") or part.get("id") or "")
        if not batch_id:
            continue
        if batch_id not in batches:
            batches[batch_id] = []
            batch_order.append(batch_id)
        batches[batch_id].append(part)

    for batch_id in batch_order:
        group = sorted(
            batches[batch_id],
            key=lambda part: (int(part.get("call_index") or 0), int(part.get("part_seq") or 0)),
        )
        for index, part in enumerate(group):
            try:
                state = json.loads(part.get("state_json") or "{}")
            except (TypeError, json.JSONDecodeError):
                state = {}
            status = str(state.get("status") or "")
            if status in _TERMINAL_TOOL_PART_STATUSES:
                continue
            if status in _BLOCKING_TOOL_PART_STATUSES:
                return batch_id, []
            return batch_id, group[index:]

    return None, []


def _is_tool_only_step(content: str, tool_calls: list[dict[str, Any]]) -> bool:
    return bool(tool_calls) and not str(content or "").strip()


def _should_emit_tool_checkpoint(
    *,
    is_tool_only_step: bool,
    calls_since_text: int,
    elapsed_since_text_s: float,
    calls_threshold: int,
    elapsed_threshold_s: float,
) -> bool:
    return (
        bool(is_tool_only_step)
        and (
            int(calls_since_text) >= int(calls_threshold)
            or float(elapsed_since_text_s) >= float(elapsed_threshold_s)
        )
    )


def _count_tool_calls_since_last_text(
    *,
    project_id: str,
    run_id: str,
    user_turn_id: str,
) -> int:
    """Derive tool-only streak from durable parts (survives approval suspend/resume)."""
    try:
        all_turns = db_store.list_turns(
            project_id=project_id,
            run_id=run_id,
            include_superseded=False,
            limit=500,
        )
        sliced = _turns_for_anchor(all_turns, user_turn_id)
    except Exception:
        return 0

    timeline: list[dict[str, Any]] = []
    for turn in sliced:
        if str(turn.get("role") or "") != "assistant":
            continue
        try:
            parts = db_store.list_parts(project_id=project_id, turn_id=str(turn["id"]))
        except Exception:
            continue
        for p in sorted(parts, key=lambda x: int(x.get("part_seq") or 0)):
            timeline.append(p)

    last_text_idx = -1
    for i, p in enumerate(timeline):
        if p.get("type") == "text" and str(p.get("content_text") or "").strip():
            last_text_idx = i

    count = 0
    for p in timeline[last_text_idx + 1 :]:
        if p.get("type") != "tool_call":
            continue
        try:
            state = json.loads(p.get("state_json") or "{}")
        except json.JSONDecodeError:
            state = {}
        if str(state.get("status") or "") in ("done", "error", "rejected"):
            count += 1
    return count


def _publish(project_id: str, run_id: str, kind: str, payload: dict[str, Any]) -> None:
    try:
        event_bus.publish(project_id=project_id, run_id=run_id, kind=kind, payload=payload)
    except Exception:
        pass


async def _run_chat_turn(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    user_turn_id: str,
    user_text: str,
    retry_supersedes_turn_id: str | None = None,
    continue_assistant_turn_id: str | None = None,
    llm_factory=None,
) -> None:
    """
    Turn-based runner (turns/parts model):
    - Creates an assistant turn at start, writes parts as reasoning/tool/text.
    - Emits canonical turn/part events for frontend.
    - Serializes per-run to avoid overlapping assistant streams.
    - continue_assistant_turn_id: resume the same turn after HITL approval (no new turn).
    """
    lk = _async_lock_for_run(project_id, run_id)
    async with lk:
        continuing = bool((continue_assistant_turn_id or "").strip())
        if continuing:
            assistant_turn_id = str(continue_assistant_turn_id).strip()
        else:
            assistant_turn_id = _new_turn_id()

        try:
            db_store.set_run_status(project_id=project_id, run_id=run_id, status="running")
            _publish(project_id, run_id, "run_status_changed", {"status": "running"})
        except Exception:
            pass

        try:
            auto_retry_budget = 1
            auto_retry_used = 0
            auto_retry_notes: list[str] = []
            latest_stream_partial: list[str] = []
            latest_stream_thinking_partial: list[str] = []
            last_llm_step_index = -1
            last_llm_request_messages: list[dict[str, Any]] | None = None
            last_llm_request_tools: list[dict[str, Any]] | None = None

            if continuing:
                try:
                    current_turn = db_store.get_turn(
                        project_id=project_id,
                        turn_id=assistant_turn_id,
                    )
                    current_turn_kind = str(current_turn.get("kind") or "assistant_response")
                    db_store.update_turn_status(
                        project_id=project_id,
                        turn_id=assistant_turn_id,
                        status="streaming",
                        finish_reason="",
                    )
                    _publish(project_id, run_id, "turn_started", {
                        "turn_id": assistant_turn_id,
                        "role": "assistant",
                        "anchor_turn_id": user_turn_id,
                        "resumed": True,
                        "turn_kind": current_turn_kind,
                    })
                except Exception:
                    pass
            else:
                # Create assistant turn (streaming).
                try:
                    anchor_turn = db_store.get_turn(project_id=project_id, turn_id=user_turn_id)
                    anchor_is_internal = str(anchor_turn.get("kind") or "") == "orchestration_input"
                except Exception:
                    anchor_is_internal = False
                assistant_turn_kind = (
                    "orchestration_response" if anchor_is_internal else "assistant_response"
                )
                db_store.create_turn(
                    project_id=project_id,
                    run_id=run_id,
                    thread_id=thread_id,
                    role="assistant",
                    kind=assistant_turn_kind,
                    turn_id=assistant_turn_id,
                    anchor_turn_id=user_turn_id,
                    status="streaming",
                )
                _publish(project_id, run_id, "turn_started", {
                    "turn_id": assistant_turn_id,
                    "role": "assistant",
                    "anchor_turn_id": user_turn_id,
                    "turn_kind": assistant_turn_kind,
                })

            # Handle retry supersede: mark old turn superseded.
            if retry_supersedes_turn_id:
                try:
                    db_store.supersede_turn(
                        project_id=project_id,
                        old_turn_id=retry_supersedes_turn_id,
                        new_turn_id=assistant_turn_id,
                    )
                    _publish(project_id, run_id, "turn_superseded", {
                        "old_turn_id": retry_supersedes_turn_id,
                        "new_turn_id": assistant_turn_id,
                    })
                except Exception:
                    pass

            # Part sequence counter (monotonically increasing within this turn).
            if continuing:
                try:
                    existing_parts = db_store.list_parts(
                        project_id=project_id, turn_id=assistant_turn_id
                    )
                    _part_seq = max(
                        (int(p.get("part_seq") or 0) for p in existing_parts),
                        default=0,
                    )
                except Exception:
                    _part_seq = 0
            else:
                _part_seq = 0

            def _next_seq() -> int:
                nonlocal _part_seq
                _part_seq += 1
                return _part_seq

            # Active streaming part tracking.
            _active_reasoning_part_id: str | None = None
            _active_text_part_id: str | None = None

            def _open_reasoning_part() -> str:
                nonlocal _active_reasoning_part_id
                if _active_reasoning_part_id:
                    return _active_reasoning_part_id
                seq = _next_seq()
                pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="reasoning",
                )
                _active_reasoning_part_id = pid
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": pid,
                    "part_seq": seq,
                    "type": "reasoning",
                })
                return pid

            def _close_reasoning_part() -> None:
                nonlocal _active_reasoning_part_id
                if _active_reasoning_part_id:
                    _publish(project_id, run_id, "part_finished", {
                        "turn_id": assistant_turn_id,
                        "part_id": _active_reasoning_part_id,
                        "type": "reasoning",
                    })
                    _active_reasoning_part_id = None

            def _open_text_part() -> str:
                nonlocal _active_text_part_id
                if _active_text_part_id:
                    return _active_text_part_id
                seq = _next_seq()
                pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="text",
                )
                _active_text_part_id = pid
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": pid,
                    "part_seq": seq,
                    "type": "text",
                })
                return pid

            def _close_text_part() -> None:
                nonlocal _active_text_part_id
                if _active_text_part_id:
                    _publish(project_id, run_id, "part_finished", {
                        "turn_id": assistant_turn_id,
                        "part_id": _active_text_part_id,
                        "type": "text",
                    })
                    _active_text_part_id = None

            # ── Smart Resume (DB-first, turn/part model) ──────────────────────
            def _smart_resume_dangling() -> bool:
                """
                Batch-aware: if the latest assistant turn has any tool batch not fully terminal,
                skip starting a new assistant turn (approval / running tools / waiting_human).
                """
                try:
                    latest = db_store.get_latest_assistant_turn(
                        project_id=project_id, thread_id=thread_id
                    )
                except Exception:
                    return False

                if not latest:
                    return False

                if latest.get("id") == assistant_turn_id:
                    return False

                try:
                    parts = db_store.list_parts(project_id=project_id, turn_id=str(latest["id"]))
                except Exception:
                    return False

                tool_parts = [p for p in parts if p.get("type") == "tool_call"]
                by_batch: dict[str | None, list[dict[str, Any]]] = {}
                for p in tool_parts:
                    bid = p.get("batch_id")
                    key = str(bid) if bid is not None else None
                    by_batch.setdefault(key, []).append(p)

                def _non_terminal(state: dict[str, Any], p: dict[str, Any]) -> bool:
                    status = str(state.get("status") or "")
                    if status == "running":
                        return True
                    if status == "waiting_human":
                        return True
                    if status == "approval_required":
                        tc_id = str(p.get("tool_call_id") or "")
                        if not tc_id:
                            return True
                        try:
                            appr = db_store.get_tool_approval_by_tool_call_id(
                                project_id=project_id, run_id=run_id, tool_call_id=tc_id
                            )
                        except Exception:
                            appr = None
                        if appr and str(appr.get("status") or "") in ("pending", "approved", "executing"):
                            return True
                    if status in ("done", "error", "cancelled"):
                        return False
                    return True

                for _bid, group in by_batch.items():
                    for p in group:
                        try:
                            state = json.loads(p.get("state_json") or "{}")
                        except Exception:
                            state = {}
                        if _non_terminal(state, p):
                            return True

                return False

            if not continuing and _smart_resume_dangling():
                # Close the assistant turn we just created (it's a no-op placeholder).
                try:
                    db_store.update_turn_status(
                        project_id=project_id,
                        turn_id=assistant_turn_id,
                        status="done",
                        finish_reason="waiting_for_tool",
                    )
                    _publish(project_id, run_id, "turn_finished", {
                        "turn_id": assistant_turn_id,
                        "finish_reason": "waiting_for_tool",
                    })
                except Exception:
                    pass
                return

            def _check_cancel() -> None:
                try:
                    db_cancel = db_store.is_run_cancel_requested(project_id=project_id, run_id=run_id)
                    if db_cancel is True:
                        raise RunCancelledError("run_cancelled_db")
                except KeyError:
                    pass
                cancel_guard.check(project_id=project_id, run_id=run_id)

            def _clear_stream_closer() -> None:
                try:
                    cancel_guard.clear_stream_closer(project_id=project_id, run_id=run_id)
                except Exception:
                    pass

            def _on_stream_ready(stream_obj: Any) -> None:
                cancel_guard.register_stream_closer(
                    project_id=project_id,
                    run_id=run_id,
                    closer=stream_obj.close,
                )

            async def _resume_incomplete_tool_batch() -> bool:
                """Finish persisted tool calls before making another LLM request.

                An approval executes only the call that was approved.  The rest
                of the model response's tool batch remains in `parts`; replaying
                the model at this point loses that partial batch from context and
                causes it to issue the first write again.  Resume the remaining
                persisted calls instead.
                """
                if not continuing:
                    return False
                try:
                    persisted_parts = db_store.list_parts(
                        project_id=project_id,
                        turn_id=assistant_turn_id,
                    )
                except Exception:
                    logger.exception(
                        "[run:%s] failed to load persisted tool batch for resume",
                        run_id[:12],
                    )
                    return False

                batch_id, remaining_parts = _find_incomplete_tool_batch(persisted_parts)
                if batch_id is None:
                    return False
                if not remaining_parts:
                    # This continuation arrived while an existing tool approval
                    # is still unresolved.  Keep the run blocked; never invoke
                    # the LLM with an incomplete assistant-tool sequence.
                    try:
                        db_store.update_turn_status(
                            project_id=project_id,
                            turn_id=assistant_turn_id,
                            status="awaiting_approval",
                            finish_reason="approval_required",
                        )
                        db_store.set_run_status(
                            project_id=project_id,
                            run_id=run_id,
                            status="awaiting_approval",
                        )
                        _publish(project_id, run_id, "run_status_changed", {"status": "awaiting_approval"})
                    except Exception:
                        pass
                    return True

                logger.info(
                    "[run:%s] resuming tool batch=%s remaining=%d",
                    run_id[:12],
                    batch_id,
                    len(remaining_parts),
                )

                for part in remaining_parts:
                    _check_cancel()
                    try:
                        state = json.loads(part.get("state_json") or "{}")
                    except (TypeError, json.JSONDecodeError):
                        state = {}
                    tc_id = str(part.get("tool_call_id") or "")
                    name = str(state.get("tool_name") or "")
                    args = state.get("arguments") or {}
                    step_id = str(part.get("step_id") or state.get("step_id") or "")
                    part_batch_id = str(part.get("batch_id") or state.get("batch_id") or batch_id)
                    part_id = str(part.get("id") or "")

                    if not tc_id or not name or not part_id:
                        logger.error(
                            "[run:%s] malformed persisted tool part part_id=%s",
                            run_id[:12],
                            part_id or "?",
                        )
                        continue

                    running_state = {
                        **state,
                        "status": "running",
                        "tool_name": name,
                        "arguments": args,
                        "step_id": step_id,
                        "batch_id": part_batch_id,
                    }
                    db_store.update_part_state(
                        project_id=project_id,
                        part_id=part_id,
                        state_json=json.dumps(running_state, ensure_ascii=False),
                    )
                    _publish(project_id, run_id, "part_state_changed", {
                        "turn_id": assistant_turn_id,
                        "part_id": part_id,
                        "type": "tool_call",
                        "tool_call_id": tc_id,
                        "state": running_state,
                    })

                    try:
                        result = await tool_runtime.execute_async(
                            project_id=project_id,
                            run_id=run_id,
                            call=ToolCall(tool_call_id=tc_id, name=name, arguments=args),
                            assistant_message_id=assistant_turn_id,
                            check_cancel=_check_cancel,
                        )
                    except ApprovalSuspended as suspended:
                        approval_state = {
                            "status": "approval_required",
                            "tool_name": name,
                            "arguments": args,
                            "approval_id": suspended.approval_id,
                            "preview": suspended.preview,
                            "step_id": step_id,
                            "batch_id": part_batch_id,
                        }
                        db_store.update_part_state(
                            project_id=project_id,
                            part_id=part_id,
                            state_json=json.dumps(approval_state, ensure_ascii=False),
                        )
                        _publish(project_id, run_id, "part_state_changed", {
                            "turn_id": assistant_turn_id,
                            "part_id": part_id,
                            "type": "tool_call",
                            "tool_call_id": tc_id,
                            "state": approval_state,
                        })
                        con = None
                        try:
                            con = db_store._connect(project_id)
                            con.execute(
                                "UPDATE tool_approvals SET turn_id=?, part_id=? WHERE id=?",
                                (assistant_turn_id, part_id, suspended.approval_id),
                            )
                            con.commit()
                        except Exception:
                            pass
                        finally:
                            if con is not None:
                                con.close()
                        db_store.update_turn_status(
                            project_id=project_id,
                            turn_id=assistant_turn_id,
                            status="awaiting_approval",
                            finish_reason="approval_required",
                        )
                        _publish(project_id, run_id, "turn_finished", {
                            "turn_id": assistant_turn_id,
                            "status": "awaiting_approval",
                            "finish_reason": "approval_required",
                        })
                        try:
                            db_store.set_run_status(
                                project_id=project_id,
                                run_id=run_id,
                                status="awaiting_approval",
                            )
                            _publish(project_id, run_id, "run_status_changed", {"status": "awaiting_approval"})
                        except Exception:
                            pass
                        return True
                    except Exception as exc:
                        result = {
                            "ok": False,
                            "error_type": type(exc).__name__,
                            "error_message": str(exc),
                        }

                    result_state = {
                        "status": "error" if isinstance(result, dict) and result.get("ok") is False else "done",
                        "tool_name": name,
                        "arguments": args,
                        "result": result,
                        "step_id": step_id,
                        "batch_id": part_batch_id,
                    }
                    if isinstance(result, dict) and result.get("ok") is False:
                        result_state.update({
                            "error_type": result.get("error_type"),
                            "error_message": result.get("error_message"),
                        })
                    db_store.update_part_state(
                        project_id=project_id,
                        part_id=part_id,
                        state_json=json.dumps(result_state, ensure_ascii=False),
                    )
                    _publish(project_id, run_id, "part_state_changed", {
                        "turn_id": assistant_turn_id,
                        "part_id": part_id,
                        "type": "tool_call",
                        "tool_call_id": tc_id,
                        "state": result_state,
                    })

                return False

            if continuing:
                # An older runner could have produced several partially
                # completed batches on the same assistant turn.  Drain every
                # executable remainder before exposing the turn to the model.
                for _resume_attempt in range(100):
                    if await _resume_incomplete_tool_batch():
                        return
                    persisted_parts = db_store.list_parts(
                        project_id=project_id,
                        turn_id=assistant_turn_id,
                    )
                    next_batch_id, _ = _find_incomplete_tool_batch(persisted_parts)
                    if next_batch_id is None:
                        break
                else:
                    raise RuntimeError("too_many_incomplete_tool_batches")

            def _assembled_tokens(msgs: list[dict[str, Any]]) -> int:
                return sum(estimate_tokens_message(m) for m in msgs)

            def _compact_config_snapshot() -> dict[str, Any]:
                return {
                    "trigger_tokens": settings.compact_trigger_tokens,
                    "target_tokens": settings.compact_target_tokens,
                    "keep_max_tokens": settings.compact_keep_max_tokens,
                }

            compacted = 0
            assembled = assemble_context(
                project_id=project_id,
                run_id=run_id,
                user_text=user_text,
                thread_id=thread_id,
                user_message_id=user_turn_id,
            )
            trigger_tokens = settings.compact_trigger_tokens
            while _assembled_tokens(list(assembled.messages)) > int(trigger_tokens) and compacted < int(settings.compact_max_per_turn):
                _check_cancel()
                compacted += 1
                await asyncio.to_thread(
                    tool_runtime.execute,
                    project_id=project_id,
                    run_id=run_id,
                    call=ToolCall(
                        tool_call_id=f"tc_{uuid.uuid4().hex[:10]}",
                        name="CompactContext",
                        arguments={"reason": f"assembled_tokens>{int(trigger_tokens)}"},
                    ),
                    assistant_message_id=assistant_turn_id,
                    check_cancel=_check_cancel,
                )
                assembled = assemble_context(
                    project_id=project_id,
                    run_id=run_id,
                    user_text=user_text,
                    thread_id=thread_id,
                    user_message_id=user_turn_id,
                )

            run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
            profile = get_llm_profile(run_rec.get("llm_profile_id"))
            if profile is None:
                raise RuntimeError("no_llm_profile_configured")
            llm = llm_factory(profile) if llm_factory else LLMClient(profile=profile)

            messages: list[dict[str, Any]] = list(assembled.messages)
            tools = system_tools()

            max_steps = _RUNNER_MAX_STEPS
            tool_only_checkpoint_calls = _RUNNER_TOOL_ONLY_CHECKPOINT_CALLS
            tool_only_checkpoint_elapsed_s = _RUNNER_TOOL_ONLY_CHECKPOINT_ELAPSED_S
            reached_limit = False
            emitted_text_delta = False
            tool_only_calls_since_text = _count_tool_calls_since_last_text(
                project_id=project_id,
                run_id=run_id,
                user_turn_id=user_turn_id,
            )
            tool_only_elapsed_since_text = 0.0

            async def _force_text_checkpoint(*, instruction: str, call_kind: str, step_index: int) -> None:
                nonlocal emitted_text_delta
                _close_text_part()
                msgs = list(messages)
                msgs.append({"role": "system", "content": instruction})
                final_wrap: dict[str, Any] = {}
                try:
                    wrap_pid: str | None = None
                    wrap_chunks: list[str] = []
                    async for ch in llm.chat_stream_async(
                        run_id=run_id,
                        audit=_NoopAudit(),
                        messages=msgs,
                        tools=None,
                        check_cancel=_check_cancel,
                        final_response=final_wrap,
                    ):
                        if ch:
                            if wrap_pid is None:
                                seq2 = _next_seq()
                                wrap_pid = db_store.create_part(
                                    project_id=project_id,
                                    turn_id=assistant_turn_id,
                                    part_seq=seq2,
                                    type="text",
                                )
                                _publish(project_id, run_id, "part_added", {
                                    "turn_id": assistant_turn_id,
                                    "part_id": wrap_pid,
                                    "part_seq": seq2,
                                    "type": "text",
                                })
                            wrap_chunks.append(ch)
                            db_store.append_part_text(project_id=project_id, part_id=wrap_pid, delta=ch)
                            _publish(project_id, run_id, "part_delta", {
                                "turn_id": assistant_turn_id,
                                "part_id": wrap_pid,
                                "type": "text",
                                "delta": ch,
                            })
                            emitted_text_delta = True
                    final_resp = final_wrap
                    if wrap_pid:
                        _publish(project_id, run_id, "part_finished", {
                            "turn_id": assistant_turn_id,
                            "part_id": wrap_pid,
                            "type": "text",
                        })
                        txt = "".join(wrap_chunks).strip()
                        if txt:
                            messages.append({"role": "assistant", "content": txt})
                    publish_llm_interaction(
                        project_id=project_id,
                        run_id=run_id,
                        assistant_message_id=assistant_turn_id,
                        step_index=step_index,
                        call_kind=call_kind,
                        profile=profile.model_dump() if hasattr(profile, "model_dump") else {},
                        request_messages=msgs,
                        request_tools=None,
                        response=final_resp,
                        compact_config_snapshot=_compact_config_snapshot(),
                    )
                except Exception:
                    logger.exception(
                        "force_text_checkpoint_failed project=%s run=%s kind=%s",
                        project_id,
                        run_id,
                        call_kind,
                    )
                    return

            def _publish_standalone_text(text: str) -> bool:
                nonlocal emitted_text_delta
                body = (text or "").strip()
                if not body:
                    return False
                _close_text_part()
                seq2 = _next_seq()
                pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq2,
                    type="text",
                    content_text=body,
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": pid,
                    "part_seq": seq2,
                    "type": "text",
                    "text": body,
                })
                # part_added.text carries the full body for live SSE; do not also emit a
                # full-body part_delta — TurnAssembler would append and duplicate content.
                _publish(project_id, run_id, "part_finished", {
                    "turn_id": assistant_turn_id,
                    "part_id": pid,
                    "type": "text",
                })
                messages.append({"role": "assistant", "content": body})
                emitted_text_delta = True
                return True

            def _publish_wrapup_control_notice(
                *,
                artifacts: list[str],
                archived_path: str | None = None,
            ) -> None:
                notice_text = build_wrapup_control_notice_text(
                    artifacts=artifacts,
                    archived_path=archived_path,
                )
                seq = _next_seq()
                notice_pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="control_notice",
                    content_text=notice_text,
                    state_json=dumps_control_notice_state(
                        notice_kind="plan_wrapup_fallback",
                        finish_reason="plan_finished",
                    ),
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": notice_pid,
                    "part_seq": seq,
                    "type": "control_notice",
                    "text": notice_text,
                    "notice_kind": "plan_wrapup_fallback",
                    "finish_reason": "plan_finished",
                })

            async def _emit_plan_wrapup_summary(
                *,
                title: str,
                summary: str,
                artifacts: list[str],
                step_index: int,
                archived_path: str | None = None,
            ) -> None:
                nonlocal emitted_text_delta
                _close_text_part()
                instruction = build_plan_wrapup_instruction(
                    title=title,
                    summary=summary,
                    artifacts=artifacts,
                    archived_path=archived_path,
                )
                msgs = list(messages)
                msgs.append({"role": "system", "content": instruction})
                final_wrap: dict[str, Any] = {}
                wrap_pid: str | None = None
                wrap_chunks: list[str] = []
                try:
                    async for ch in llm.chat_stream_async(
                        run_id=run_id,
                        audit=_NoopAudit(),
                        messages=msgs,
                        tools=None,
                        check_cancel=_check_cancel,
                        final_response=final_wrap,
                    ):
                        if ch:
                            if wrap_pid is None:
                                seq2 = _next_seq()
                                wrap_pid = db_store.create_part(
                                    project_id=project_id,
                                    turn_id=assistant_turn_id,
                                    part_seq=seq2,
                                    type="text",
                                )
                                _publish(project_id, run_id, "part_added", {
                                    "turn_id": assistant_turn_id,
                                    "part_id": wrap_pid,
                                    "part_seq": seq2,
                                    "type": "text",
                                })
                            wrap_chunks.append(ch)
                            db_store.append_part_text(
                                project_id=project_id,
                                part_id=wrap_pid,
                                delta=ch,
                            )
                            _publish(project_id, run_id, "part_delta", {
                                "turn_id": assistant_turn_id,
                                "part_id": wrap_pid,
                                "type": "text",
                                "delta": ch,
                            })
                            emitted_text_delta = True
                    if wrap_pid:
                        _publish(project_id, run_id, "part_finished", {
                            "turn_id": assistant_turn_id,
                            "part_id": wrap_pid,
                            "type": "text",
                        })
                    publish_llm_interaction(
                        project_id=project_id,
                        run_id=run_id,
                        assistant_message_id=assistant_turn_id,
                        step_index=step_index,
                        call_kind="chat_stream_wrapup",
                        profile=profile.model_dump() if hasattr(profile, "model_dump") else {},
                        request_messages=msgs,
                        request_tools=None,
                        response=final_wrap,
                        compact_config_snapshot=_compact_config_snapshot(),
                    )
                except Exception:
                    logger.exception(
                        "plan_wrapup_llm_failed project=%s run=%s",
                        project_id,
                        run_id,
                    )

                streamed = "".join(wrap_chunks)
                if streamed.strip():
                    full_txt = append_archive_footer(streamed, archived_path).strip()
                    base_rstrip = streamed.rstrip()
                    footer_extra = full_txt[len(base_rstrip):]
                    if wrap_pid and footer_extra:
                        db_store.append_part_text(
                            project_id=project_id,
                            part_id=wrap_pid,
                            delta=footer_extra,
                        )
                        _publish(project_id, run_id, "part_delta", {
                            "turn_id": assistant_turn_id,
                            "part_id": wrap_pid,
                            "type": "text",
                            "delta": footer_extra,
                        })
                        emitted_text_delta = True
                    messages.append({"role": "assistant", "content": full_txt})
                    return

                fallback = build_fallback_summary_text(
                    title=title,
                    summary=summary,
                    artifacts=artifacts,
                    archived_path=archived_path,
                )
                if _publish_standalone_text(fallback):
                    return

                _publish_wrapup_control_notice(
                    artifacts=artifacts,
                    archived_path=archived_path,
                )

            # Approval resume: anti-loop checkpoint must run before the next LLM step
            # (the suspend path returns before the in-loop checkpoint below).
            if continuing and _should_emit_tool_checkpoint(
                is_tool_only_step=True,
                calls_since_text=tool_only_calls_since_text,
                elapsed_since_text_s=tool_only_elapsed_since_text,
                calls_threshold=tool_only_checkpoint_calls,
                elapsed_threshold_s=tool_only_checkpoint_elapsed_s,
            ):
                await _force_text_checkpoint(
                    instruction=(
                        "你已经连续进行了多步工具调用。请现在给用户一个简短阶段总结："
                        "1) 已完成了什么；2) 当前发现；3) 下一步计划。"
                        "本次回复禁止调用工具，只输出简洁中文文本。"
                    ),
                    call_kind="chat_stream_checkpoint",
                    step_index=0,
                )
                tool_only_calls_since_text = 0
                tool_only_elapsed_since_text = 0.0

            for _step in range(max_steps):
                _check_cancel()
                last_llm_step_index = _step
                last_llm_request_messages = list(messages)
                last_llm_request_tools = tools

                # Close any open text part before a new LLM step (tool results follow).
                _close_text_part()

                def _on_event(ev: dict[str, Any]):
                    kind = ev.get("kind")
                    if kind == "llm_thinking_delta":
                        delta = str(ev.get("delta") or "")
                        if delta:
                            latest_stream_thinking_partial.append(delta)
                            pid = _open_reasoning_part()
                            db_store.append_part_text(
                                project_id=project_id, part_id=pid, delta=delta
                            )
                            _publish(project_id, run_id, "part_delta", {
                                "turn_id": assistant_turn_id,
                                "part_id": pid,
                                "type": "reasoning",
                                "delta": delta,
                            })
                    if kind in ("tool_call_started", "tool_call_finished", "tool_call_args_delta"):
                        ev["turn_id"] = assistant_turn_id
                        _publish(project_id, run_id, kind, ev)

                _t0_llm = time.monotonic()
                logger.info(
                    "[run:%s] 🤖 step=%d  LLM start  msgs=%d",
                    run_id[:12], _step, len(messages),
                )
                step_content_chunks: list[str] = []
                latest_stream_partial = step_content_chunks
                fr: dict[str, Any] = {}
                resp: dict[str, Any] = {}

                async def _heartbeat_loop() -> None:
                    while True:
                        await asyncio.sleep(10.0)
                        logger.info(
                            "[run:%s] 🤖 step=%d  LLM running...  %.0fs elapsed",
                            run_id[:12], _step, time.monotonic() - _t0_llm,
                        )

                hb_task = asyncio.create_task(_heartbeat_loop())
                try:
                    async for chunk in llm.chat_stream_async(
                        run_id=run_id,
                        audit=_NoopAudit(),
                        messages=messages,
                        tools=tools,
                        on_event=_on_event,
                        check_cancel=_check_cancel,
                        on_stream_ready=_on_stream_ready,
                        final_response=fr,
                        parallel_tool_calls=settings.agent_parallel_tool_calls,
                    ):
                        if chunk:
                            if not hb_task.done():
                                hb_task.cancel()
                            step_content_chunks.append(chunk)
                            _close_reasoning_part()
                            pid = _open_text_part()
                            db_store.append_part_text(
                                project_id=project_id, part_id=pid, delta=chunk
                            )
                            _publish(project_id, run_id, "part_delta", {
                                "turn_id": assistant_turn_id,
                                "part_id": pid,
                                "type": "text",
                                "delta": chunk,
                            })
                            emitted_text_delta = True
                    resp = fr
                    _elapsed_llm = time.monotonic() - _t0_llm
                    _usage = (resp or {}).get("usage") or {}
                    _in_tokens = _usage.get("prompt_tokens") or 0
                    logger.info(
                        "[run:%s] 🤖 step=%d  LLM done  %.1fs  in=%s out=%s  tool_calls=%d",
                        run_id[:12], _step, _elapsed_llm,
                        _in_tokens or "?",
                        _usage.get("completion_tokens", "?"),
                        len(resp.get("tool_calls") or []),
                    )
                    if isinstance(_in_tokens, int) and _in_tokens > 20000:
                        logger.warning(
                            "[run:%s] ⚠️  CONTEXT BLOAT step=%d  in_tokens=%d  msgs=%d",
                            run_id[:12], _step, _in_tokens, len(messages),
                        )
                finally:
                    hb_task.cancel()
                    try:
                        await hb_task
                    except asyncio.CancelledError:
                        pass

                publish_llm_interaction(
                    project_id=project_id,
                    run_id=run_id,
                    assistant_message_id=assistant_turn_id,
                    step_index=_step,
                    call_kind="chat_stream",
                    profile=profile.model_dump() if hasattr(profile, "model_dump") else {},
                    request_messages=list(messages),
                    request_tools=tools,
                    response=resp,
                    compact_config_snapshot=_compact_config_snapshot(),
                )

                tool_calls = resp.get("tool_calls") or []
                content = str(resp.get("content") or "")
                thinking = str(resp.get("thinking") or "")
                is_tool_only = _is_tool_only_step(content, tool_calls)
                if not is_tool_only:
                    tool_only_calls_since_text = 0
                    tool_only_elapsed_since_text = 0.0

                # Finalize reasoning part if thinking was accumulated.
                if thinking:
                    _close_reasoning_part()

                if tool_calls:
                    step_id = f"step_{_step}"
                    batch_id = f"batch_{uuid.uuid4().hex[:10]}"

                    # Build API-format tool_calls for context history.
                    tool_calls_api = [
                        {
                            "id": tc["id"],
                            "type": tc["type"],
                            "function": {
                                "name": tc["name"],
                                "arguments": tc["arguments"] if isinstance(tc["arguments"], str) else json.dumps(tc["arguments"], ensure_ascii=False),
                            },
                        }
                        for tc in tool_calls
                    ]

                    messages.append({
                        "role": "assistant",
                        "content": content,
                        "step_id": step_id,
                        "batch_id": batch_id,
                        "tool_calls": tool_calls_api,
                    })

                    # Create tool_call parts (one per call, ordered by call_index).
                    call_index_map: dict[str, int] = {}
                    tool_call_part_ids: dict[str, str] = {}

                    for idx, tc in enumerate(tool_calls):
                        tc_id = str(tc.get("id") or f"tc_{uuid.uuid4().hex[:10]}")
                        name = str(tc.get("name") or "")
                        args = tc.get("arguments") or {}
                        call_index_map[tc_id] = idx

                        state = {
                            "status": "queued",
                            "tool_name": name,
                            "arguments": args,
                            "step_id": step_id,
                            "batch_id": batch_id,
                        }
                        seq = _next_seq()
                        part_id = db_store.create_part(
                            project_id=project_id,
                            turn_id=assistant_turn_id,
                            part_seq=seq,
                            type="tool_call",
                            step_id=step_id,
                            batch_id=batch_id,
                            tool_call_id=tc_id,
                            call_index=idx,
                            state_json=json.dumps(state, ensure_ascii=False),
                        )
                        tool_call_part_ids[tc_id] = part_id
                        _publish(project_id, run_id, "part_added", {
                            "turn_id": assistant_turn_id,
                            "part_id": part_id,
                            "part_seq": seq,
                            "type": "tool_call",
                            "step_id": step_id,
                            "batch_id": batch_id,
                            "tool_call_id": tc_id,
                            "call_index": idx,
                            "state": state,
                        })

                    def _mark_tool_call_running(tc_id: str, name: str, args: Any) -> None:
                        pid = tool_call_part_ids.get(tc_id)
                        if not pid:
                            return
                        state = {
                            "status": "running",
                            "tool_name": name,
                            "arguments": args,
                            "step_id": step_id,
                            "batch_id": batch_id,
                        }
                        db_store.update_part_state(
                            project_id=project_id,
                            part_id=pid,
                            state_json=json.dumps(state, ensure_ascii=False),
                        )
                        _publish(project_id, run_id, "part_state_changed", {
                            "turn_id": assistant_turn_id,
                            "part_id": pid,
                            "type": "tool_call",
                            "tool_call_id": tc_id,
                            "state": state,
                        })

                    def _finalize_tool_call_part(tc_id: str, name: str, args: Any, result: Any) -> str:
                        ok = result.get("ok", True) if isinstance(result, dict) else True
                        if isinstance(result, dict) and result.get("ok") is False:
                            if str(result.get("error_type") or "") == "ApprovalRequired":
                                status = "approval_required"
                            else:
                                status = "error"
                        else:
                            status = "done"

                        state = {
                            "status": status,
                            "tool_name": name,
                            "arguments": args,
                            "result": result,
                            "step_id": step_id,
                            "batch_id": batch_id,
                        }
                        if isinstance(result, dict) and result.get("ok") is False:
                            state.update({
                                "error_type": result.get("error_type"),
                                "error_message": result.get("error_message"),
                            })

                        state_str = json.dumps(state, ensure_ascii=False)
                        pid = tool_call_part_ids.get(tc_id)
                        if pid:
                            db_store.update_part_state(
                                project_id=project_id, part_id=pid, state_json=state_str
                            )
                            _publish(project_id, run_id, "part_state_changed", {
                                "turn_id": assistant_turn_id,
                                "part_id": pid,
                                "type": "tool_call",
                                "tool_call_id": tc_id,
                                "state": state,
                            })

                        # Build tool_result for context history.
                        tool_result_payload = {
                            "step_id": step_id,
                            "batch_id": batch_id,
                            "ok": ok,
                            "tool_name": name,
                            "tool_call_id": tc_id,
                            "arguments": args,
                            "result": result,
                        }
                        if isinstance(result, dict) and result.get("ok") is False:
                            tool_result_payload.update({
                                "error_type": result.get("error_type"),
                                "error_message": result.get("error_message"),
                                "hint": result.get("hint"),
                            })
                        return json.dumps(tool_result_payload, ensure_ascii=False)

                    pending_tool_system_hints: list[str] = []

                    def _post_tool_result(item: dict[str, Any], result: Any) -> None:
                        tc_id = str(item["id"])
                        name = str(item["name"])
                        args = item["args"]
                        if isinstance(result, dict) and result.get("ok") is False:
                            logger.warning(
                                "[run:%s] 🔧 step=%d  tool=%s failed  error_type=%s error=%s",
                                run_id[:12], _step, name,
                                str(result.get("error_type") or ""),
                                str(result.get("error_message") or ""),
                            )
                        tool_content = _finalize_tool_call_part(tc_id, name, args, result)
                        # Bound the live context: large tool outputs are re-sent to the LLM on
                        # every subsequent step. Trim what enters `messages` (durable DB part
                        # state keeps the full result). Matches list_messages_effective trimming.
                        tool_content, _ = truncate_tool_result_content(tool_content)
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": tool_content,
                            "batch_id": batch_id,
                        })
                        if isinstance(result, dict):
                            plan_trigger = result.get("plan_trigger")
                            if isinstance(plan_trigger, dict) and plan_trigger.get("required") is True:
                                next_tool = str(plan_trigger.get("next_tool") or "CreatePlan")
                                instruction = str(plan_trigger.get("instruction") or "").strip()
                                hint = (
                                    "PLAN_TRIGGER_HINT：上一个工具结果要求立即进入规划。\n"
                                    f"下一步工具：{next_tool}。\n"
                                    f"指令：{instruction}\n"
                                    "若当前没有 active plan，请先调用上述规划工具，再执行探索或执行类工具。"
                                )
                                if hint not in pending_tool_system_hints:
                                    pending_tool_system_hints.append(hint)

                    suspended = False
                    batches = _partition_tool_batches(tool_calls, tools)
                    for is_safe, batch in batches:
                        _check_cancel()
                        if is_safe and len(batch) > 1:
                            batch_t0 = time.monotonic()
                            _sem = asyncio.Semaphore(max(1, int(settings.agent_max_parallel_tools)))

                            async def _parallel_one(tc: dict[str, Any]) -> tuple[int, dict[str, Any], str, Any]:
                                tc_id = str(tc.get("id") or f"tc_{uuid.uuid4().hex[:10]}")
                                name = str(tc.get("name") or "")
                                args = tc.get("arguments") or {}
                                item = {"id": tc_id, "name": name, "args": args}
                                idx = call_index_map.get(tc_id, 0)
                                try:
                                    async with _sem:
                                        _mark_tool_call_running(tc_id, name, args)
                                        result = await tool_runtime.execute_async(
                                            project_id=project_id,
                                            run_id=run_id,
                                            call=ToolCall(tool_call_id=tc_id, name=name, arguments=args),
                                            assistant_message_id=assistant_turn_id,
                                            check_cancel=_check_cancel,
                                        )
                                    return (idx, item, "ok", result)
                                except ApprovalSuspended as sus:
                                    return (idx, item, "approval", sus)
                                except Exception as e:
                                    return (idx, item, "ok", {
                                        "ok": False,
                                        "error_type": type(e).__name__,
                                        "error_message": str(e),
                                    })

                            ordered_results = await asyncio.gather(*[_parallel_one(tc) for tc in batch])
                            ordered_results.sort(key=lambda x: x[0])
                            for _idx, item, kind, result in ordered_results:
                                if kind == "approval":
                                    sus = result  # ApprovalSuspended
                                    tc_id = str(item["id"])
                                    name = str(item["name"])
                                    args = item["args"]
                                    pid = tool_call_part_ids.get(tc_id)
                                    if pid:
                                        state = {
                                            "status": "approval_required",
                                            "tool_name": name,
                                            "arguments": args,
                                            "approval_id": sus.approval_id,
                                            "preview": sus.preview,
                                            "step_id": step_id,
                                            "batch_id": batch_id,
                                        }
                                        db_store.update_part_state(
                                            project_id=project_id,
                                            part_id=pid,
                                            state_json=json.dumps(state, ensure_ascii=False),
                                        )
                                        _publish(project_id, run_id, "part_state_changed", {
                                            "turn_id": assistant_turn_id,
                                            "part_id": pid,
                                            "type": "tool_call",
                                            "tool_call_id": tc_id,
                                            "state": state,
                                        })
                                        try:
                                            con = db_store._connect(project_id)
                                            con.execute(
                                                "UPDATE tool_approvals SET turn_id=?, part_id=? WHERE id=?",
                                                (assistant_turn_id, pid, sus.approval_id),
                                            )
                                            con.commit()
                                            con.close()
                                        except Exception:
                                            pass
                                    suspended = True
                                    db_store.update_turn_status(
                                        project_id=project_id,
                                        turn_id=assistant_turn_id,
                                        status="awaiting_approval",
                                        finish_reason="approval_required",
                                    )
                                    _publish(project_id, run_id, "turn_finished", {
                                        "turn_id": assistant_turn_id,
                                        "status": "awaiting_approval",
                                        "finish_reason": "approval_required",
                                    })
                                    try:
                                        db_store.set_run_status(project_id=project_id, run_id=run_id, status="awaiting_approval")
                                        _publish(project_id, run_id, "run_status_changed", {"status": "awaiting_approval"})
                                    except Exception:
                                        pass
                                    break
                                _post_tool_result(item, result)
                            tool_only_calls_since_text += len(batch)
                            tool_only_elapsed_since_text += max(0.0, time.monotonic() - batch_t0)
                            if suspended:
                                break
                        else:
                            for tc in batch:
                                _check_cancel()
                                tc_id = str(tc.get("id") or f"tc_{uuid.uuid4().hex[:10]}")
                                name = str(tc.get("name") or "")
                                args = tc.get("arguments") or {}
                                item = {"id": tc_id, "name": name, "args": args}
                                _t0_tool = time.monotonic()
                                logger.info(
                                    "[run:%s] 🔧 step=%d  tool=%s start  args=%s",
                                    run_id[:12], _step, name,
                                    list(args.keys()) if isinstance(args, dict) else [],
                                )
                                try:
                                    _mark_tool_call_running(tc_id, name, args)
                                    result = await tool_runtime.execute_async(
                                        project_id=project_id,
                                        run_id=run_id,
                                        call=ToolCall(tool_call_id=tc_id, name=name, arguments=args),
                                        assistant_message_id=assistant_turn_id,
                                        check_cancel=_check_cancel,
                                    )
                                    logger.info(
                                        "[run:%s] 🔧 step=%d  tool=%s done  %.1fs  ok=%s",
                                        run_id[:12], _step, name,
                                        time.monotonic() - _t0_tool,
                                        result.get("ok", True) if isinstance(result, dict) else True,
                                    )
                                except ApprovalSuspended as sus:
                                    # Update tool_call part to approval_required.
                                    pid = tool_call_part_ids.get(tc_id)
                                    if pid:
                                        state = {
                                            "status": "approval_required",
                                            "tool_name": name,
                                            "arguments": args,
                                            "approval_id": sus.approval_id,
                                            "preview": sus.preview,
                                            "step_id": step_id,
                                            "batch_id": batch_id,
                                        }
                                        db_store.update_part_state(
                                            project_id=project_id,
                                            part_id=pid,
                                            state_json=json.dumps(state, ensure_ascii=False),
                                        )
                                        _publish(project_id, run_id, "part_state_changed", {
                                            "turn_id": assistant_turn_id,
                                            "part_id": pid,
                                            "type": "tool_call",
                                            "tool_call_id": tc_id,
                                            "state": state,
                                        })
                                        # Update tool_approval with turn/part references.
                                        try:
                                            con = db_store._connect(project_id)
                                            con.execute(
                                                "UPDATE tool_approvals SET turn_id=?, part_id=? WHERE id=?",
                                                (assistant_turn_id, pid, sus.approval_id),
                                            )
                                            con.commit()
                                            con.close()
                                        except Exception:
                                            pass
                                    suspended = True
                                    db_store.update_turn_status(
                                        project_id=project_id,
                                        turn_id=assistant_turn_id,
                                        status="awaiting_approval",
                                        finish_reason="approval_required",
                                    )
                                    _publish(project_id, run_id, "turn_finished", {
                                        "turn_id": assistant_turn_id,
                                        "status": "awaiting_approval",
                                        "finish_reason": "approval_required",
                                    })
                                    try:
                                        db_store.set_run_status(project_id=project_id, run_id=run_id, status="awaiting_approval")
                                        _publish(project_id, run_id, "run_status_changed", {"status": "awaiting_approval"})
                                    except Exception:
                                        pass
                                    break
                                _post_tool_result(item, result)
                                tool_only_calls_since_text += 1
                                tool_only_elapsed_since_text += max(0.0, time.monotonic() - _t0_tool)

                                # Auto-retry on truncated tool arguments.
                                if (
                                    isinstance(result, dict)
                                    and result.get("ok") is False
                                    and str(result.get("error_type") or "") == "ToolError"
                                    and str(result.get("error_message") or "").startswith("invalid_tool_arguments_json:")
                                ):
                                    if auto_retry_used < auto_retry_budget:
                                        auto_retry_used += 1
                                        diag = result.get("diagnostics") if isinstance(result, dict) else None
                                        diag2 = diag if isinstance(diag, dict) else {}
                                        tn = str(diag2.get("tool_name") or name or "Tool")
                                        if tn in ("WriteFile", "SearchReplace"):
                                            directive = (
                                                f"Do NOT repeat the same full {tn}.\n"
                                                "Retry with a SHORT/CHUNKED strategy:\n"
                                                "- WriteFile a small skeleton (<100 lines) only; then use SearchReplace to patch in multiple small hunks.\n"
                                                "- Or split into multiple small files.\n"
                                                "- Or ask user to raise max_tokens.\n"
                                            )
                                        elif tn == "Bash":
                                            directive = (
                                                "Do NOT repeat the same long Bash command.\n"
                                                "Retry with a SHORT/CHUNKED strategy:\n"
                                                "- Keep command short; write a script via WriteFile, then Bash run it.\n"
                                                "- Or split into multiple Bash calls.\n"
                                                "- Or ask user to raise max_tokens.\n"
                                            )
                                        else:
                                            directive = (
                                                f"Do NOT repeat the same large {tn} arguments.\n"
                                                "Retry with a SHORT/CHUNKED strategy:\n"
                                                "- Reduce argument size or split into multiple tool calls.\n"
                                                "- Or ask user to raise max_tokens.\n"
                                            )
                                        injected = (
                                            "IMPORTANT: The previous tool call failed because its tool arguments JSON was TRUNCATED "
                                            "(not closed). This is usually due to max_tokens/output length.\n"
                                            + directive
                                            + f"diagnostics: tool={tn}, ends_with_brace={diag2.get('ends_with_brace')}, raw_len={diag2.get('raw_len')}, pos={diag2.get('pos')}\n"
                                        )
                                        messages.append({"role": "system", "content": injected})
                                        auto_retry_notes.append(f"检测到 {tn} 的 tool arguments 被截断，已注入隐式重试引导（建议分块/缩短或提高 max_tokens）。")

                                # CreatePlan: suspend for confirmation.
                                if name == "CreatePlan" and isinstance(result, dict) and result.get("ok") is True:
                                    try:
                                        run_rec2 = db_store.get_run(project_id=project_id, run_id=run_id)
                                        cur2 = run_rec2.get("current_step")
                                        obj2 = json.loads(cur2) if isinstance(cur2, str) and cur2.strip() else None
                                        if isinstance(obj2, dict) and obj2.get("status") == "active" and obj2.get("confirmed_at") is None:
                                            suspend_text = "计划已创建。请先确认或者给出修改意见，我再继续按步骤推进。"
                                            _close_text_part()
                                            seq = _next_seq()
                                            notice_pid = db_store.create_part(
                                                project_id=project_id,
                                                turn_id=assistant_turn_id,
                                                part_seq=seq,
                                                type="control_notice",
                                                content_text=suspend_text,
                                                state_json=dumps_control_notice_state(
                                                    notice_kind="plan_confirm",
                                                    finish_reason="waiting_for_plan_confirm",
                                                ),
                                            )
                                            _publish(project_id, run_id, "part_added", {
                                                "turn_id": assistant_turn_id,
                                                "part_id": notice_pid,
                                                "part_seq": seq,
                                                "type": "control_notice",
                                                "text": suspend_text,
                                                "notice_kind": "plan_confirm",
                                                "finish_reason": "waiting_for_plan_confirm",
                                            })
                                            db_store.update_turn_status(
                                                project_id=project_id,
                                                turn_id=assistant_turn_id,
                                                status="done",
                                                finish_reason="waiting_for_plan_confirm",
                                            )
                                            _publish(project_id, run_id, "turn_finished", {
                                                "turn_id": assistant_turn_id,
                                                "finish_reason": "waiting_for_plan_confirm",
                                            })
                                            return
                                    except Exception:
                                        pass

                                # FinishPlan: terminal control tool. Once a plan is
                                # successfully finished, end this turn deterministically.
                                # Otherwise control returns to the model, which may keep
                                # emitting tool calls (e.g. repeated Bash summaries) that
                                # each suspend for approval and resume — an endless loop.
                                if name == "FinishPlan" and isinstance(result, dict) and result.get("ok") is True:
                                    raw_arts = result.get("artifacts")
                                    arts = (
                                        [str(a) for a in raw_arts if str(a).strip()]
                                        if isinstance(raw_arts, list)
                                        else []
                                    )
                                    archived_path = result.get("archived_path")
                                    ap = (
                                        str(archived_path).strip()
                                        if isinstance(archived_path, str) and archived_path.strip()
                                        else None
                                    )
                                    await _emit_plan_wrapup_summary(
                                        title=str(result.get("title") or ""),
                                        summary=str(result.get("summary") or ""),
                                        artifacts=arts,
                                        step_index=_step,
                                        archived_path=ap,
                                    )
                                    _close_reasoning_part()
                                    _close_text_part()
                                    db_store.update_turn_status(
                                        project_id=project_id,
                                        turn_id=assistant_turn_id,
                                        status="done",
                                        finish_reason="plan_finished",
                                    )
                                    _publish(project_id, run_id, "turn_finished", {
                                        "turn_id": assistant_turn_id,
                                        "finish_reason": "plan_finished",
                                    })
                                    try:
                                        cancel_guard.clear_cancel(project_id=project_id, run_id=run_id)
                                    except Exception:
                                        pass
                                    _clear_stream_closer()
                                    return

                            if suspended:
                                break
                        if suspended:
                            break
                    if not suspended and pending_tool_system_hints:
                        for hint in pending_tool_system_hints:
                            messages.append({"role": "system", "content": hint})
                    if suspended:
                        if _should_emit_tool_checkpoint(
                            is_tool_only_step=True,
                            calls_since_text=tool_only_calls_since_text,
                            elapsed_since_text_s=tool_only_elapsed_since_text,
                            calls_threshold=tool_only_checkpoint_calls,
                            elapsed_threshold_s=tool_only_checkpoint_elapsed_s,
                        ):
                            await _force_text_checkpoint(
                                instruction=(
                                    "你已经连续进行了多步工具调用。请现在给用户一个简短阶段总结："
                                    "1) 已完成了什么；2) 当前发现；3) 下一步计划。"
                                    "本次回复禁止调用工具，只输出简洁中文文本。"
                                ),
                                call_kind="chat_stream_checkpoint",
                                step_index=_step,
                            )
                        return

                    # UX checkpoint: avoid long tool-only chains with no user-facing narration.
                    should_checkpoint = _should_emit_tool_checkpoint(
                        is_tool_only_step=is_tool_only,
                        calls_since_text=tool_only_calls_since_text,
                        elapsed_since_text_s=tool_only_elapsed_since_text,
                        calls_threshold=tool_only_checkpoint_calls,
                        elapsed_threshold_s=tool_only_checkpoint_elapsed_s,
                    )
                    if should_checkpoint:
                        await _force_text_checkpoint(
                            instruction=(
                                "你已经连续进行了多步工具调用。请现在给用户一个简短阶段总结："
                                "1) 已完成了什么；2) 当前发现；3) 下一步计划。"
                                "本次回复禁止调用工具，只输出简洁中文文本。"
                            ),
                            call_kind="chat_stream_checkpoint",
                            step_index=_step,
                        )
                        tool_only_calls_since_text = 0
                        tool_only_elapsed_since_text = 0.0

                    # Separator before next LLM step.
                    _close_text_part()

                else:
                    # No more tools -> final answer reached.
                    break

                if _step == max_steps - 1:
                    reached_limit = True

            # Tool limit: emit deterministic control_notice part.
            if reached_limit:
                _close_text_part()
                notice_text = "已达到本轮工具调用上限，可继续。"
                seq = _next_seq()
                notice_pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="control_notice",
                    content_text=notice_text,
                    state_json=dumps_control_notice_state(
                        notice_kind="tool_limit",
                        finish_reason="tool_limit_reached",
                        continuable=True,
                    ),
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": notice_pid,
                    "part_seq": seq,
                    "type": "control_notice",
                    "text": notice_text,
                    "notice_kind": "tool_limit",
                    "finish_reason": "tool_limit_reached",
                    "continuable": True,
                })

                # Optional: ask LLM for a brief summary (enhancement, not required for closure).
                await _force_text_checkpoint(
                    instruction=(
                        "工具调用已达上限。请基于现有执行结果给出一个简短的最终总结，"
                        "并明确告知用户：由于步数限制已暂停，询问是否继续。"
                        "本次回复禁止调用工具。"
                    ),
                    call_kind="chat_stream_wrapup",
                    step_index=max_steps,
                )

            # Finalize turn.
            _close_reasoning_part()
            _close_text_part()

            try:
                cancel_guard.clear_cancel(project_id=project_id, run_id=run_id)
            except Exception:
                pass
            _clear_stream_closer()

            if auto_retry_notes:
                risk_text = "\n".join([f"- {x}" for x in auto_retry_notes])
                risk_notice = f"## 风险提示\n{risk_text}"
                seq = _next_seq()
                risk_pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="control_notice",
                    content_text=risk_notice,
                    state_json=dumps_control_notice_state(
                        notice_kind="risk_notice",
                        finish_reason="risk_notice",
                    ),
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": risk_pid,
                    "part_seq": seq,
                    "type": "control_notice",
                    "text": risk_notice,
                    "notice_kind": "risk_notice",
                    "finish_reason": "risk_notice",
                })

            finish_reason = "tool_limit_reached" if reached_limit else "done"
            db_store.update_turn_status(
                project_id=project_id,
                turn_id=assistant_turn_id,
                status="done",
                finish_reason=finish_reason,
                continuable=reached_limit,
            )
            _publish(project_id, run_id, "turn_finished", {
                "turn_id": assistant_turn_id,
                "status": "done",
                "finish_reason": finish_reason,
                "continuable": reached_limit,
            })

            maybe_schedule_naming(project_id=project_id, run_id=run_id, thread_id=thread_id)

        except RunCancelledError:
            try:
                db_store.set_run_status(project_id=project_id, run_id=run_id, status="interrupted")
                _publish(project_id, run_id, "run_status_changed", {"status": "interrupted"})
            except Exception:
                pass

            partial_text = "".join(latest_stream_partial).strip() if isinstance(latest_stream_partial, list) else ""
            partial_thinking = "".join(latest_stream_thinking_partial).strip() if isinstance(latest_stream_thinking_partial, list) else ""
            interruption_hint = "你中断了我上一条回答。请你从中断处继续完成；如果不想继续，请直接给我新指令。"

            try:
                if last_llm_step_index >= 0 and isinstance(last_llm_request_messages, list):
                    publish_llm_interaction(
                        project_id=project_id,
                        run_id=run_id,
                        assistant_message_id=assistant_turn_id,
                        step_index=last_llm_step_index,
                        call_kind="chat_stream_interrupted",
                        profile=profile.model_dump() if hasattr(profile, "model_dump") else {},
                        request_messages=last_llm_request_messages,
                        request_tools=last_llm_request_tools,
                        response={
                            "content": partial_text,
                            "thinking": partial_thinking,
                            "tool_calls": [],
                            "finish_reason": "interrupted",
                            "error_type": "RunCancelledError",
                        },
                        compact_config_snapshot=_compact_config_snapshot(),
                    )
            except Exception as e:
                logger.warning("[run:%s] failed to publish interrupted llm_interaction: %s", run_id[:12], e)

            # Persist interruption notice as control_notice part.
            _close_reasoning_part()
            _close_text_part()
            try:
                seq = _next_seq()
                int_pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="control_notice",
                    content_text=interruption_hint,
                    state_json=dumps_control_notice_state(
                        notice_kind="interrupted",
                        finish_reason="interrupted",
                    ),
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": int_pid,
                    "part_seq": seq,
                    "type": "control_notice",
                    "text": interruption_hint,
                    "notice_kind": "interrupted",
                    "finish_reason": "interrupted",
                })
            except Exception:
                pass

            logger.info(
                "[run:%s] ⏹️ interrupted partial_len=%d",
                run_id[:12], len(partial_text),
            )

            try:
                db_store.clear_run_cancel(project_id=project_id, run_id=run_id)
            except Exception:
                pass
            try:
                cancel_guard.clear_cancel(project_id=project_id, run_id=run_id)
            except Exception:
                pass
            try:
                cancel_guard.clear_stream_closer(project_id=project_id, run_id=run_id)
            except Exception:
                pass

            db_store.update_turn_status(
                project_id=project_id,
                turn_id=assistant_turn_id,
                status="interrupted",
                finish_reason="interrupted",
            )
            _publish(project_id, run_id, "turn_finished", {
                "turn_id": assistant_turn_id,
                "status": "interrupted",
                "finish_reason": "interrupted",
            })
            return

        except Exception as e:
            try:
                cancel_guard.clear_stream_closer(project_id=project_id, run_id=run_id)
            except Exception:
                pass
            try:
                db_store.set_run_status(project_id=project_id, run_id=run_id, status="error")
                _publish(project_id, run_id, "run_status_changed", {"status": "error"})
            except Exception:
                pass

            fallback = (
                "我在执行过程中遇到错误，但我们仍可以继续。\n\n"
                f"- 错误类型：{type(e).__name__}\n"
                f"- 错误信息：{str(e)}\n\n"
                "你可以：\n"
                "- 重新描述目标（我会换一种不依赖失败步骤的路径）。\n"
                "- 或提供更多上下文（比如文件路径、期望修改的片段）。\n"
            )
            _publish(project_id, run_id, "error_event", {
                "error_type": type(e).__name__,
                "error_message": str(e),
                "turn_id": assistant_turn_id,
            })
            try:
                _close_reasoning_part()
                _close_text_part()
                seq = _next_seq()
                err_pid = db_store.create_part(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    part_seq=seq,
                    type="control_notice",
                    content_text=fallback,
                    state_json=dumps_control_notice_state(
                        notice_kind="runner_error",
                        finish_reason="error",
                        error_type=type(e).__name__,
                    ),
                )
                _publish(project_id, run_id, "part_added", {
                    "turn_id": assistant_turn_id,
                    "part_id": err_pid,
                    "part_seq": seq,
                    "type": "control_notice",
                    "text": fallback,
                    "notice_kind": "runner_error",
                    "finish_reason": "error",
                })
                db_store.update_turn_status(
                    project_id=project_id,
                    turn_id=assistant_turn_id,
                    status="error",
                    finish_reason="error",
                )
                _publish(project_id, run_id, "turn_finished", {
                    "turn_id": assistant_turn_id,
                    "status": "error",
                    "finish_reason": "error",
                })
            except Exception:
                pass

        except BaseException as _fatal:
            if isinstance(_fatal, (SystemExit, KeyboardInterrupt)):
                raise
            logger.error(
                "[run:%s] 💀 FATAL BaseException escaped run_chat_turn: %s: %s",
                run_id[:12], type(_fatal).__name__, _fatal, exc_info=True,
            )


def _new_turn_id() -> str:
    return f"turn_{uuid.uuid4().hex[:16]}"


class _NoopAudit:
    def append_llm_call(self, *_args: Any, **_kwargs: Any) -> None:
        return


async def run_chat_turn_async(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    user_turn_id: str,
    user_text: str,
    retry_supersedes_turn_id: str | None = None,
    continue_assistant_turn_id: str | None = None,
    llm_factory=None,
) -> None:
    await _run_chat_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id=user_turn_id,
        user_text=user_text,
        retry_supersedes_turn_id=retry_supersedes_turn_id,
        continue_assistant_turn_id=continue_assistant_turn_id,
        llm_factory=llm_factory,
    )


def run_chat_turn(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    user_turn_id: str,
    user_text: str,
    retry_supersedes_turn_id: str | None = None,
    continue_assistant_turn_id: str | None = None,
    llm_factory=None,
):
    """
    Entry point for run_queue and approval resume.
    - In sync context: block until turn finishes.
    - In async context: return awaitable coroutine.
    """
    coro = run_chat_turn_async(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id=user_turn_id,
        user_text=user_text,
        retry_supersedes_turn_id=retry_supersedes_turn_id,
        continue_assistant_turn_id=continue_assistant_turn_id,
        llm_factory=llm_factory,
    )
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    return coro
