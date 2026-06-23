"""Phase 8 与 LaunchPad 训推引擎的真实桥实现。

复用现有 `_workflow_adapter`（submit_and_get_url / get_job_status）与
`agent_tools.core.TERMINAL_STATUSES`。提交/轮询是阻塞 HTTP，放到线程池避免堵事件循环。

唤醒模型：图在 `phase8_await` 节点 `interrupt()` 挂起；外部监控（poller / heartbeat）
发现 job 终态后调用 `service.resume_pipeline(... resume=<artifacts>)`，图从 await
原地继续。本模块同时提供一个内置 `await_job_terminal` 协程，可作为简单 poller。
"""

from __future__ import annotations

import asyncio
from typing import Any


def _terminal_statuses() -> frozenset[str]:
    try:
        from agent_tools.core import TERMINAL_STATUSES
        return frozenset(TERMINAL_STATUSES)
    except Exception:
        return frozenset({"COMPLETED", "FAILED", "CANCELLED"})


class RealLaunchpadBridge:
    """基于现有 _workflow_adapter 的 LaunchpadBridge 实现。

    submit 默认从 state['artifact_paths'] 读取本层 workflow package 目录
    （由 Phase 8 node 内 agent 打包产出，键 `layer_{N}_workflow_dir`）。
    """

    def __init__(self) -> None:
        self._terminal = _terminal_statuses()

    def is_terminal(self, status: str) -> bool:
        return str(status or "").upper() in self._terminal

    async def submit(
        self, *, project_id: str, run_id: str, state: dict[str, Any]
    ) -> dict[str, Any]:
        from ..agentbase.tools.runtime import _exec_trigger_workflow  # type: ignore

        layer = int(state.get("current_layer") or 1)
        paths = state.get("artifact_paths") or {}
        wf_dir = paths.get(f"layer_{layer}_workflow_dir")
        if not wf_dir:
            raise RuntimeError(
                f"phase8_submit: 缺少 layer_{layer}_workflow_dir（Phase 8 node 应在打包后写入 artifact_paths）"
            )
        args = {"workflow_dir": wf_dir, "inputs": state.get("job_inputs") or {}}

        def _do() -> dict[str, Any]:
            return _exec_trigger_workflow(args, project_id=project_id, run_id=run_id)

        return await asyncio.to_thread(_do)

    async def poll(self, *, job_id: str) -> dict[str, Any]:
        from ..agentbase.tools._workflow_adapter import get_job_status

        def _do() -> dict[str, Any]:
            return get_job_status(job_id)

        return await asyncio.to_thread(_do)

    async def collect(
        self, *, project_id: str, run_id: str, job_id: str, state: dict[str, Any]
    ) -> dict[str, Any]:
        """收集 job 终态产物。

        默认实现：返回轮询到的终态信息。具体 metrics/权重的回写由 Phase 8 node 内
        agent（workflow-packager skill 的 monitor-and-collect workflow）负责落盘到
        lab/experiments/，这里只汇总状态供 decision_gate 读取。
        """
        info = await self.poll(job_id=job_id)
        status = str(info.get("status") or "").upper()
        return {
            "job_id": job_id,
            "status": status,
            "succeeded": status == "COMPLETED",
            "raw": info,
        }

    async def await_job_terminal(
        self, *, job_id: str, poll_interval_s: float = 10.0, timeout_s: float = 12 * 3600.0
    ) -> dict[str, Any]:
        """内置 poller：阻塞直到 job 终态或超时。可被外部监控替代。"""
        loop = asyncio.get_event_loop()
        deadline = loop.time() + timeout_s
        while True:
            info = await self.poll(job_id=job_id)
            status = str(info.get("status") or "").upper()
            if self.is_terminal(status):
                return info
            if loop.time() >= deadline:
                return {**info, "status": status or "TIMEOUT", "timed_out": True}
            await asyncio.sleep(poll_interval_s)
