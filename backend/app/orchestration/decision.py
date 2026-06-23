"""decision_gate：6-7-8 层间决策与停机状态机（纯代码）。

循环次数运行时决定：图里不写死跑几次，只定义"何时停"。双重防死循环：
LangGraph recursion_limit + state 内 max_layers/max_total_trials/max_wall_time。

`decision_gate_node` 更新 state（推进 layer / retry / 固化 fixed_configs / 记 layer_history），
`route_after_decision` 条件边按 `last_decision` 路由。
"""

from __future__ import annotations

import time
from typing import Any

from .context import OrchestrationContext


def _hit_hard_limits(state: dict[str, Any]) -> str | None:
    """返回触发的硬上限原因；未触发返回 None。"""
    now = time.time()
    started = float(state.get("started_at") or now)
    max_wall = float(state.get("max_wall_time_s") or 0)
    if max_wall and (now - started) >= max_wall:
        return f"超出最大墙钟时间 {max_wall:.0f}s"

    total_trials = int(state.get("total_trials") or 0)
    max_trials = int(state.get("max_total_trials") or 0)
    if max_trials and total_trials >= max_trials:
        return f"超出最大实验次数 {max_trials}"

    return None


def make_decision_gate_node(ctx: OrchestrationContext):
    """构造 decision_gate node（闭包注入 continue_policy）。"""

    def decision_gate_node(state: dict[str, Any]) -> dict[str, Any]:
        layer = int(state.get("current_layer") or 1)
        retry = int(state.get("retry_count") or 0)
        max_retries = int(state.get("max_retries_per_layer") or 2)
        max_layers = int(state.get("max_layers") or 6)
        total_layers = int(state.get("total_layers") or 0)
        passed = bool(state.get("last_layer_passed"))
        metrics = dict(state.get("last_layer_metrics") or {})

        total_trials = int(state.get("total_trials") or 0) + 1

        updates: dict[str, Any] = {
            "current_sub_phase": "decision",
            "total_trials": total_trials,
        }

        # 1) 硬上限优先
        hard = _hit_hard_limits({**state, "total_trials": total_trials})
        if hard:
            updates.update(
                last_decision="terminate",
                status="terminated",
                termination_reason=hard,
                layer_history=[_history(layer, "terminate", passed, metrics, hard)],
            )
            _emit(ctx, state, layer, "terminate", hard)
            return updates

        # 2) 本层未过门槛 → 重试或终止
        if not passed:
            if retry < max_retries:
                reason = f"Layer {layer} 未过门槛，重试 ({retry + 1}/{max_retries})"
                updates.update(
                    last_decision="retry",
                    retry_count=retry + 1,
                    current_sub_phase="train",
                    job_id="",  # 清理上一次 job，保证重试幂等
                    submitted_at=0.0,
                    layer_history=[_history(layer, "retry", passed, metrics, reason)],
                )
                _emit(ctx, state, layer, "retry", reason)
                return updates
            reason = f"Layer {layer} 重试 {max_retries} 次仍未过门槛，终止"
            updates.update(
                last_decision="terminate",
                status="terminated",
                termination_reason=reason,
                layer_history=[_history(layer, "terminate", passed, metrics, reason)],
            )
            _emit(ctx, state, layer, "terminate", reason)
            return updates

        # 3) 本层通过 → 固化最优配置，记录历史
        fixed = dict(state.get("fixed_configs") or {})
        best = dict(metrics.get("best_config") or {})
        if best:
            fixed[f"layer_{layer}"] = best

        # 4) 是否再来一层
        more_by_plan = (total_layers <= 0) or (layer < total_layers)
        within_cap = layer < max_layers
        policy_continue = True
        if more_by_plan and within_cap:
            try:
                policy_continue = bool(ctx.continue_policy(state={**state, "total_trials": total_trials}))
            except Exception:
                policy_continue = True

        if more_by_plan and within_cap and policy_continue:
            reason = f"Layer {layer} 通过，进入 Layer {layer + 1}"
            updates.update(
                last_decision="next_layer",
                current_layer=layer + 1,
                retry_count=0,
                current_sub_phase="train",
                fixed_configs=fixed,
                best_so_far=best or state.get("best_so_far") or {},
                job_id="",
                submitted_at=0.0,
                layer_history=[_history(layer, "next_layer", passed, metrics, reason)],
            )
            _emit(ctx, state, layer, "next_layer", reason)
            return updates

        # 5) 收敛 / 到顶 → 交付
        reason = (
            f"Layer {layer} 通过且已达停止条件"
            f"（total_layers={total_layers}, max_layers={max_layers}, policy_continue={policy_continue}），进入交付"
        )
        updates.update(
            last_decision="deliver",
            fixed_configs=fixed,
            best_so_far=best or state.get("best_so_far") or {},
            layer_history=[_history(layer, "deliver", passed, metrics, reason)],
        )
        _emit(ctx, state, layer, "deliver", reason)
        return updates

    return decision_gate_node


def route_after_decision(state: dict[str, Any]) -> str:
    """条件边：按 last_decision 路由。"""
    decision = str(state.get("last_decision") or "")
    if decision in ("retry", "next_layer"):
        return "phase6_train"
    if decision == "deliver":
        return "phase9_deliver"
    return "__end__"


def _history(layer: int, decision: str, passed: bool, metrics: dict, reason: str) -> dict[str, Any]:
    return {
        "layer": layer,
        "decision": decision,
        "passed": passed,
        "metrics": metrics,
        "reason": reason,
        "ts": time.time(),
    }


def _emit(ctx: OrchestrationContext, state: dict[str, Any], layer: int, decision: str, reason: str) -> None:
    ctx.emit_progress(
        project_id=str(state.get("project_id") or ""),
        run_id=str(state.get("run_id") or ""),
        kind="pipeline_decision",
        payload={"layer": layer, "decision": decision, "reason": reason},
    )


# ---- 默认续跑策略：保守地按 total_layers / max_layers 决定，无额外收敛判断 ----
def default_continue_policy(*, state: dict[str, Any]) -> bool:
    """默认：只要 plan 还有下一层且未到 max_layers 就继续（由 gate 已判过界，这里恒 True）。

    若要"指标不再提升就停"，可替换为读 layer_history 的策略，或换成 LLM 判定节点。
    """
    return True
