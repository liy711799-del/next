"""OrchestrationContext：依赖注入容器。

state 必须可序列化、不放 callable，所以所有"会产生副作用/需要替身"的依赖都收敛到本
context，在 build_pipeline_graph 时以闭包传入各 node。测试（POC）通过注入 mock
实现，无需真实 LLM / LaunchPad 即可验证图的控制流。

四类依赖：
1. agent_runner：在指定 run 上驱动一个 phase 的 ATOMS agent，返回产物。
2. launchpad：提交 / 轮询 job。
3. emit：发布编排层进度事件（与 node 内 agent 的 timeline_event 同一条 SSE 通道）。
4. continue_policy：层间"是否再来一层"的决策（代码或 LLM 实现）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class AgentRunResult:
    """一个 phase node 内 agent 执行后的结构化结果。"""

    ok: bool
    artifacts: dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    error: str = ""


class AgentRunner(Protocol):
    """在 run_id/thread_id 上驱动某个 phase 的 ATOMS agent。

    实现必须保证：node 内 agent 照常产生现有 SSE 契约（plan_* + turn/part），
    以保证前端零改动。
    """

    async def __call__(
        self,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        phase: str,
        skill: str,
        instruction: str,
        state: dict[str, Any],
        auto_confirm: bool,
    ) -> AgentRunResult: ...


class LaunchpadBridge(Protocol):
    """Phase 8 与训推引擎的桥。"""

    async def submit(
        self, *, project_id: str, run_id: str, state: dict[str, Any]
    ) -> dict[str, Any]:
        """提交 job，返回 {job_id, status, prefect_url?}。"""

    async def poll(self, *, job_id: str) -> dict[str, Any]:
        """查询 job，返回 {status, ...}；status ∈ LaunchPad 状态机。"""

    def is_terminal(self, status: str) -> bool: ...

    async def collect(
        self, *, project_id: str, run_id: str, job_id: str, state: dict[str, Any]
    ) -> dict[str, Any]:
        """收集 job 产物（metrics / 权重路径等），返回 layer 结果 dict。"""


class ContinuePolicy(Protocol):
    """层间"是否再来一层"决策。

    返回 True = 还值得再来一层；False = 收敛/无更多工作，去交付。
    代码实现（看 total_layers/improvement）或 LLM 实现均可。
    """

    def __call__(self, *, state: dict[str, Any]) -> bool: ...


EmitFn = Any  # Callable[[str(run_id), str(kind), dict(payload)], None]


@dataclass
class OrchestrationContext:
    agent_runner: AgentRunner
    launchpad: LaunchpadBridge
    continue_policy: ContinuePolicy
    emit: EmitFn | None = None

    def emit_progress(self, *, project_id: str, run_id: str, kind: str, payload: dict[str, Any]) -> None:
        if self.emit is None:
            return
        try:
            self.emit(project_id=project_id, run_id=run_id, kind=kind, payload=payload)
        except Exception:
            pass


# Phase → 对应 skill 名 + 人类可读说明（node 内 agent bootstrap 用）。
PHASE_SKILL_MAP: dict[str, tuple[str, str]] = {
    "phase1_data": ("data-understanding", "数据理解与画像（Phase 1）"),
    "phase2_deep": ("deep-analysis", "深层数据分析（Phase 2）"),
    "phase3_fe": ("feature-engineering", "特征工程代码工厂（Phase 3）"),
    "phase4_model": ("model-selection", "模型选型（Phase 4）"),
    "phase5_plan": ("experiment-planning", "分层实验计划设计（Phase 5）"),
    "phase6_train": ("training-code-gen", "训练代码生成（Phase 6，逐层）"),
    "phase7_eval": ("evaluation-code-gen", "评估代码生成（Phase 7，逐层）"),
    "phase8_submit": ("workflow-packager", "打包提交 LaunchPad 执行（Phase 8，逐层）"),
    "phase9_deliver": ("model-deliverables", "最终产物交付（Phase 9）"),
}
