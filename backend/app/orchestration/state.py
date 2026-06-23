"""PipelineState：LangGraph 图状态（会被 checkpointer 落盘）。

设计要点：
- 全部字段必须可 JSON 序列化（checkpointer 要求），因此**不放任何 callable**；
  依赖（agent runner / launchpad client / 事件发布）走 `context.OrchestrationContext`，
  在 build 时以闭包注入，不进 state。
- 循环位置（current_layer / current_sub_phase / retry_count / last_decision）全部落盘，
  断点续跑只看 state，不依赖 LLM 上下文记忆。
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict


# Phase 节点名（与图节点 key 一致）。流水线从 phase1_data 开始。
PHASE_SEQUENCE: list[str] = [
    "phase1_data",    # Phase 1 数据理解
    "phase2_deep",    # Phase 2 深层分析
    "phase3_fe",      # Phase 3 特征工程
    "phase4_model",   # Phase 4 模型选型
    "phase5_plan",    # Phase 5 实验计划
    "phase6_train",   # Phase 6 训练代码
    "phase7_eval",    # Phase 7 评估代码
    "phase8_submit",  # Phase 8 打包提交（下接 await/collect）
    "phase9_deliver", # Phase 9 交付
]

# 6-7-8 层内循环的子阶段（落盘用，断点可精确续上）。
SubPhase = Literal[
    "train",      # Phase 6
    "eval",       # Phase 7
    "submit",     # Phase 8 提交
    "await",      # Phase 8 等待 job 终态（interrupt 挂起）
    "collect",    # Phase 8 收集产物
    "decision",   # 层间决策
    "done",
]

# 层间决策结果。
Decision = Literal["retry", "next_layer", "deliver", "terminate"]


def _merge_dict(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    """dict 字段的 reducer：浅合并，右覆盖左。"""
    out: dict[str, Any] = dict(left or {})
    out.update(right or {})
    return out


class PipelineState(TypedDict, total=False):
    # --- 标识 ---
    project_id: str
    run_id: str
    thread_id: str
    task_desc: str

    # --- 产物指针（各 phase 报告/代码/计划的相对路径），dict 合并 ---
    artifact_paths: Annotated[dict[str, Any], _merge_dict]

    # --- 宏观进度 ---
    current_phase: str
    status: str               # running / completed / terminated / failed
    termination_reason: str

    # --- 6-7-8 循环态 ---
    current_layer: int
    total_layers: int         # 来自 experiment_plan；0 = 未知/自适应
    current_sub_phase: str    # SubPhase
    retry_count: int
    fixed_configs: Annotated[dict[str, Any], _merge_dict]   # 逐层固化的最优配置
    best_so_far: dict[str, Any]
    last_decision: str        # Decision
    layer_history: Annotated[list[dict[str, Any]], operator.add]  # 每层决策 append

    # 本层执行结果（供 decision_gate 读）
    last_layer_metrics: dict[str, Any]
    last_layer_passed: bool

    # --- Phase 8 异步 job ---
    job_id: str
    job_status: str
    job_results: dict[str, Any]
    submitted_at: float
    job_timeout_s: float

    # --- 停机硬上限（防死循环）---
    max_layers: int
    max_retries_per_layer: int
    max_total_trials: int
    total_trials: int
    max_wall_time_s: float
    started_at: float

    # --- 行为开关 ---
    auto_confirm: bool        # node 内 agent CreatePlan 后是否自动确认（自治模式）


def new_pipeline_state(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    task_desc: str,
    started_at: float,
    max_layers: int = 6,
    max_retries_per_layer: int = 2,
    max_total_trials: int = 40,
    max_wall_time_s: float = 24 * 3600.0,
    job_timeout_s: float = 12 * 3600.0,
    auto_confirm: bool = True,
) -> PipelineState:
    """构造一份初始 state。"""
    return PipelineState(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        task_desc=task_desc,
        artifact_paths={},
        current_phase="phase1_data",
        status="running",
        termination_reason="",
        current_layer=1,
        total_layers=0,
        current_sub_phase="train",
        retry_count=0,
        fixed_configs={},
        best_so_far={},
        last_decision="",
        layer_history=[],
        last_layer_metrics={},
        last_layer_passed=False,
        job_id="",
        job_status="",
        job_results={},
        submitted_at=0.0,
        job_timeout_s=job_timeout_s,
        max_layers=max_layers,
        max_retries_per_layer=max_retries_per_layer,
        max_total_trials=max_total_trials,
        total_trials=0,
        max_wall_time_s=max_wall_time_s,
        started_at=started_at,
        auto_confirm=auto_confirm,
    )
