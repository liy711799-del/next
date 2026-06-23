"""run_phase_agent：把现有 ATOMS single-loop runner 包成 LangGraph node 的"工人"。

设计要点（保证前端零改动 + 不刷屏 + 不提前进下一 phase）：
- 在**同一个** run_id/thread_id 上驱动 agent，node 内 agent 照常 UseSkill + CreatePlan
  + 系统工具 + FinishPlan，沿用现有 SSE 契约（plan_* + turn/part）。
- 注入的 user 气泡极少：每个 phase 仅"阶段指令" + 计划确认后的"开始执行"两条。
- 自治模式（auto_confirm）：
  1) CreatePlan 后自动 confirm；
  2) 变更工具挂起等审批时**自动批准并续跑同一 assistant turn**（不产生新 user 气泡，
     等价于前端 Boost）；
  3) 一个 turn 因 24 步上限中断、但计划仍未 FinishPlan 时，**续跑同一 assistant turn**。
- 判停依据是 turn 的真实 finish_reason + 计划是否还 active，而不是机械地按计划状态狂发"请继续"。
- 真正推不动（达硬上限计划仍未收尾 / 真异常）时返回 ok=False，让图走 handle_fail，
  绝不静默推进到下一 phase。
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from ..db.store import db_store
from ..events import event_bus
from .context import AgentRunResult

logger = logging.getLogger(__name__)

# 单 phase 内最多驱动多少"步"（含初始指令、确认、审批续跑、上限续跑、催继续）。
# 给得足够大以容纳多步计划 + 多次审批，仍能防住真正卡死。
_MAX_DRIVE_ROUNDS = 80
# 计划已确认但 turn 以 done/risk_notice 结束、且无待批准时，最多温和催继续几次。
_MAX_SOFT_NUDGE = 3


def _new_turn_id() -> str:
    return f"turn_{uuid.uuid4().hex[:16]}"


def _load_plan(project_id: str, run_id: str) -> dict[str, Any] | None:
    try:
        run = db_store.get_run(project_id=project_id, run_id=run_id)
    except Exception:
        return None
    raw = run.get("current_step")
    if not raw:
        return None
    try:
        plan = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return None
    return plan if isinstance(plan, dict) else None


def _has_active_plan(project_id: str, run_id: str) -> bool:
    plan = _load_plan(project_id, run_id)
    return bool(plan and plan.get("status") == "active")


def _has_unconfirmed_active_plan(project_id: str, run_id: str) -> bool:
    plan = _load_plan(project_id, run_id)
    return bool(plan and plan.get("status") == "active" and not plan.get("confirmed_at"))


def _pending_approvals(project_id: str, run_id: str) -> list[dict[str, Any]]:
    try:
        items = db_store.list_tool_approvals(project_id=project_id, run_id=run_id)
    except Exception:
        return []
    return [it for it in items if str(it.get("status") or "") == "pending"]


def _latest_assistant_turn(project_id: str, run_id: str, thread_id: str) -> dict[str, Any] | None:
    try:
        return db_store.get_latest_assistant_turn(project_id=project_id, thread_id=thread_id)
    except Exception:
        return None


async def _run_turn(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    user_turn_id: str,
    user_text: str,
    continue_assistant_turn_id: str | None = None,
) -> None:
    from ..agentbase.runner import run_chat_turn_async  # lazy：避免 import 期耦合 llm/openai

    await run_chat_turn_async(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id=user_turn_id,
        user_text=user_text,
        continue_assistant_turn_id=continue_assistant_turn_id,
    )


async def _drive_turn(*, project_id: str, run_id: str, thread_id: str, text: str) -> None:
    """注入一条 user 驱动 turn（新建 user turn + 新 assistant turn）。会产生一个 user 气泡。"""
    user_turn_id = _new_turn_id()
    try:
        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="user",
            kind="user_input",
            turn_id=user_turn_id,
            status="done",
        )
        db_store.create_part(
            project_id=project_id,
            turn_id=user_turn_id,
            part_seq=1,
            type="text",
            content_text=text,
        )
    except Exception as exc:
        logger.exception("drive_turn: create user turn failed")
        raise RuntimeError(f"drive_turn_failed:{exc}") from exc

    try:
        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="turn_started",
            payload={"turn_id": user_turn_id, "role": "user", "kind": "input", "content": text},
        )
    except Exception:
        pass

    await _run_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id=user_turn_id,
        user_text=text,
    )


async def _resume_same_turn(
    *, project_id: str, run_id: str, thread_id: str, assistant_turn_id: str
) -> bool:
    """续跑指定 assistant turn（不产生新 user 气泡）。返回是否成功发起。"""
    if not assistant_turn_id:
        return False
    anchor = ""
    try:
        t = db_store.get_turn(project_id=project_id, turn_id=assistant_turn_id)
        anchor = str(t.get("anchor_turn_id") or "")
    except Exception:
        anchor = ""
    if not anchor:
        return False
    await _run_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id=anchor,
        user_text="",
        continue_assistant_turn_id=assistant_turn_id,
    )
    return True


def _auto_approve(project_id: str, run_id: str, appr: dict[str, Any]) -> str | None:
    """自动批准一个挂起的工具调用并落库执行，发布与 HTTP 批准端点一致的 SSE 事件。

    返回需要续跑的 assistant turn_id（批准成功且非幂等命中时），否则 None。
    """
    from ..agentbase.tools.runtime import tool_runtime

    approval_id = str(appr.get("id") or "")
    tool_call_id = str(appr.get("tool_call_id") or "")
    tool_name = str(appr.get("tool_name") or "")
    args_dict = appr.get("arguments") or {}
    part_id = str(appr.get("part_id") or "")
    assistant_message_id = appr.get("assistant_message_id")
    assistant_turn_id = str(appr.get("turn_id") or "")

    try:
        event_bus.publish(
            project_id=project_id, run_id=run_id, kind="tool_call_started",
            payload={"tool_call_id": tool_call_id, "tool_name": tool_name,
                     "arguments": args_dict, "message_id": assistant_message_id},
        )
    except Exception:
        pass

    try:
        result_obj = tool_runtime.execute_approval_decision(
            project_id=project_id,
            run_id=run_id,
            approval_id=approval_id,
            decision="APPROVED",
            decided_by="orchestrator",
        )
    except Exception:
        logger.exception("auto_approve: execute_approval_decision failed appr=%s", approval_id)
        return None

    try:
        event_bus.publish(
            project_id=project_id, run_id=run_id, kind="tool_call_result",
            payload={"tool_call_id": tool_call_id, "tool_name": tool_name,
                     "result": result_obj, "message_id": assistant_message_id},
        )
    except Exception:
        pass

    already_executed = bool(isinstance(result_obj, dict) and result_obj.get("already_executed"))
    if part_id and not already_executed:
        part_state = {
            "status": "done",
            "tool_name": tool_name,
            "arguments": args_dict,
            "result": result_obj,
            "approval_id": approval_id,
        }
        try:
            db_store.update_part_state(
                project_id=project_id, part_id=part_id,
                state_json=json.dumps(part_state, ensure_ascii=False),
            )
            event_bus.publish(
                project_id=project_id, run_id=run_id, kind="part_state_changed",
                payload={"turn_id": assistant_turn_id, "part_id": part_id,
                         "type": "tool_call", "tool_call_id": tool_call_id, "state": part_state},
            )
        except Exception:
            pass

    try:
        event_bus.publish(
            project_id=project_id, run_id=run_id, kind="tool_approval_decided",
            payload={"approval_id": approval_id, "status": "executed",
                     "tool_call_id": tool_call_id, "tool_name": tool_name,
                     "message_id": assistant_message_id},
        )
    except Exception:
        pass

    if already_executed:
        return None
    return assistant_turn_id


async def run_phase_agent(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    phase: str,
    skill: str,
    instruction: str,
    state: dict,
    auto_confirm: bool,
) -> AgentRunResult:
    """驱动一个 phase 的 ATOMS agent 到「计划 FinishPlan / 无 active 计划」才返回。"""
    rounds = 0
    nudges = 0
    try:
        # 1) 注入本阶段指令（唯一必发的 user 气泡）。
        await _drive_turn(project_id=project_id, run_id=run_id, thread_id=thread_id, text=instruction)
        rounds += 1

        while rounds < _MAX_DRIVE_ROUNDS:
            # a) 计划已创建但未确认 → 自动确认 + 发一条「开始执行」。
            if _has_unconfirmed_active_plan(project_id, run_id):
                if not auto_confirm:
                    return AgentRunResult(
                        ok=True,
                        summary="等待用户确认计划（auto_confirm=False）",
                        artifacts={"awaiting_plan_confirm": True},
                    )
                from ..agentbase.plan_confirm import confirm_active_plan  # lazy
                confirm_active_plan(project_id=project_id, run_id=run_id)
                await _drive_turn(
                    project_id=project_id, run_id=run_id, thread_id=thread_id,
                    text="计划已确认，开始执行。",
                )
                rounds += 1
                continue

            # b) 有待批准的变更工具 → 自动批准（变更工具串行，通常仅 1 个）后续跑同一
            #    assistant turn（无新气泡）。批准全部，只续跑一次。
            pend = _pending_approvals(project_id, run_id)
            if pend:
                resume_turn = ""
                for appr in pend:
                    rt = _auto_approve(project_id, run_id, appr)
                    if rt:
                        resume_turn = rt
                rounds += 1
                if resume_turn:
                    ok = await _resume_same_turn(
                        project_id=project_id, run_id=run_id, thread_id=thread_id,
                        assistant_turn_id=resume_turn,
                    )
                    if ok:
                        continue
                # 批准了但无法续跑（幂等命中/异常）：落到下面判停逻辑，避免空转。

            # c) 计划仍 active（已确认、无待批准）：看上一个 turn 为何结束。
            if _has_active_plan(project_id, run_id):
                last = _latest_assistant_turn(project_id, run_id, thread_id)
                fr = str((last or {}).get("finish_reason") or "")
                a_turn = str((last or {}).get("id") or "")
                if fr == "tool_limit_reached" and a_turn:
                    # 撞 24 步上限但计划未完：续跑同一 turn 继续推进（无新气泡）。
                    ok = await _resume_same_turn(
                        project_id=project_id, run_id=run_id, thread_id=thread_id,
                        assistant_turn_id=a_turn,
                    )
                    rounds += 1
                    if ok:
                        continue
                # done / risk_notice / 其它：模型自己停了但计划没收尾 → 温和催继续（少量）。
                if nudges < _MAX_SOFT_NUDGE:
                    nudges += 1
                    await _drive_turn(
                        project_id=project_id, run_id=run_id, thread_id=thread_id,
                        text="请继续推进当前计划的剩余步骤，完成后 FinishPlan。",
                    )
                    rounds += 1
                    continue
                # 催了仍不收尾：判失败，交给图 handle_fail，不静默推进。
                return AgentRunResult(
                    ok=False,
                    error=f"phase {phase} 计划长时间未 FinishPlan（finish_reason={fr}）",
                )

            # d) 无 active 计划 → 本 phase 完成。
            break

        if _has_active_plan(project_id, run_id):
            return AgentRunResult(
                ok=False, error=f"phase {phase} 达到驱动上限仍未完成计划",
            )
        return AgentRunResult(ok=True, summary=f"phase {phase} 完成（{rounds} 轮驱动）")
    except Exception as exc:  # noqa: BLE001
        logger.exception("run_phase_agent failed: phase=%s", phase)
        return AgentRunResult(ok=False, error=str(exc))
