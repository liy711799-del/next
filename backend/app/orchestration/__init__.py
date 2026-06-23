"""LangGraph 编排层（混合架构）。

本包把 AutoML 9-Phase 流水线的**流程控制**从 LLM/orchestrator skill 移交到一张
LangGraph 状态图：顺序、6-7-8 分层循环、Phase 8 异步等待、断点续跑、动态停机全部
由代码图保证。每个 Phase node 内部仍复用现有 ATOMS single-loop agent 干活，并照常
产生现有 SSE `timeline_event` 契约（plan_* + turn/part），前端零改动。

公开入口见 `service.py`（start_pipeline / resume_pipeline / get_pipeline_state）。
"""

from .state import PipelineState, PHASE_SEQUENCE, SubPhase  # noqa: F401
from .context import OrchestrationContext, AgentRunResult  # noqa: F401
from .graph import build_pipeline_graph  # noqa: F401
