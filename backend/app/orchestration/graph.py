"""build_pipeline_graph：把 9-Phase 流水线编排成一张 LangGraph 状态图。

控制流全部代码化：
- 顺序：phase1..5 普通边（从 phase1_data 开始，无独立 env_setup 节点）。
- 6-7-8 循环：phase6 → phase7 → phase8_submit → phase8_await(interrupt) → phase8_collect
  → decision_gate →（条件边）retry/next_layer 回 phase6 / deliver 去 phase9 / terminate 去 END。
- 失败隔离：每个节点后用条件边检查 status，失败 → handle_fail → END。
- Phase 8 异步：await 节点 interrupt 挂起；外部 resume 回填产物后原地继续。
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from .context import OrchestrationContext
from .decision import make_decision_gate_node, route_after_decision
from .nodes import (
    finalize_node,
    handle_fail_node,
    make_agent_phase_node,
    make_phase8_await_node,
    make_phase8_collect_node,
    make_phase8_submit_node,
)
from .state import PipelineState

# 线性 agent phase 的 happy-path 顺序。
_LINEAR_AGENT_PHASES: list[tuple[str, str]] = [
    ("phase1_data", "phase2_deep"),
    ("phase2_deep", "phase3_fe"),
    ("phase3_fe", "phase4_model"),
    ("phase4_model", "phase5_plan"),
    ("phase5_plan", "phase6_train"),
    ("phase6_train", "phase7_eval"),
    ("phase7_eval", "phase8_submit"),
]


def _route_or_fail(happy_next: str):
    """条件边：status 失败/终止 → handle_fail；否则 → happy_next。"""

    def _router(state: dict[str, Any]) -> str:
        if state.get("status") in ("failed", "terminated"):
            return "handle_fail"
        return happy_next

    return _router


def build_pipeline_graph(ctx: OrchestrationContext, *, checkpointer: Any = None):
    """构建并编译流水线图。

    Args:
        ctx: 依赖注入容器（agent_runner / launchpad / continue_policy / emit）。
        checkpointer: LangGraph checkpointer（None=不持久化，仅用于纯内存测试）。
    """
    g = StateGraph(PipelineState)

    # --- agent 类节点 ---
    agent_phases = [
        "phase1_data", "phase2_deep", "phase3_fe",
        "phase4_model", "phase5_plan", "phase6_train", "phase7_eval",
        "phase9_deliver",
    ]
    for phase in agent_phases:
        g.add_node(phase, make_agent_phase_node(ctx, phase))

    # --- Phase 8 三节点 + 决策 + 收尾/失败 ---
    g.add_node("phase8_submit", make_phase8_submit_node(ctx))
    g.add_node("phase8_await", make_phase8_await_node(ctx))
    g.add_node("phase8_collect", make_phase8_collect_node(ctx))
    g.add_node("decision_gate", make_decision_gate_node(ctx))
    g.add_node("handle_fail", handle_fail_node)
    g.add_node("finalize", finalize_node)

    # --- 边 ---
    g.add_edge(START, "phase1_data")

    # 线性 agent phase：每步带失败分支。
    for src, dst in _LINEAR_AGENT_PHASES:
        g.add_conditional_edges(src, _route_or_fail(dst), {dst: dst, "handle_fail": "handle_fail"})

    # Phase 8 内部：submit → await → collect（均带失败分支）。
    g.add_conditional_edges(
        "phase8_submit", _route_or_fail("phase8_await"),
        {"phase8_await": "phase8_await", "handle_fail": "handle_fail"},
    )
    g.add_edge("phase8_await", "phase8_collect")
    g.add_conditional_edges(
        "phase8_collect", _route_or_fail("decision_gate"),
        {"decision_gate": "decision_gate", "handle_fail": "handle_fail"},
    )

    # 决策闸门：循环回 phase6 / 交付 / 终止。
    g.add_conditional_edges(
        "decision_gate", route_after_decision,
        {"phase6_train": "phase6_train", "phase9_deliver": "phase9_deliver", "__end__": END},
    )

    # Phase 9 → finalize（带失败分支）→ END。
    g.add_conditional_edges(
        "phase9_deliver", _route_or_fail("finalize"),
        {"finalize": "finalize", "handle_fail": "handle_fail"},
    )
    g.add_edge("finalize", END)
    g.add_edge("handle_fail", END)

    return g.compile(checkpointer=checkpointer)
