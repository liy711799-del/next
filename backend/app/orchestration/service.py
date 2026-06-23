"""PipelineService：编排层对外入口（供 FastAPI 调用）。

职责：
- 持有 checkpointer（AsyncSqliteSaver）与已编译的图（进程级单例，懒初始化）。
- thread_id == run_id：一条流水线绑定到前端正在看的同一个 run，保证 PlanPanel 与聊天
  timeline 不脱节（前端零改动的前提）。
- LangGraph checkpoint 的 configurable.thread_id 用 run_id；state.thread_id 用 DB 里的
  thr_{run_id}（create_turn 外键要求），二者不可混用。
- 所有图操作都跑在 run_queue 的事件循环上：与现有 runner 同一 loop，asyncio 锁一致，
  且 AsyncSqliteSaver 绑定到该 loop。
- start / resume / get_state 三个外部动作。

注意：图在 phase8_await 用 interrupt 挂起，ainvoke 返回（带 __interrupt__）；外部监控发现
job 终态后调 resume_pipeline 回填产物，图从 await 原地继续。
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from ..db.store import db_store
from ..events import event_bus
from ..settings import settings
from .context import OrchestrationContext
from .decision import default_continue_policy
from .state import new_pipeline_state

logger = logging.getLogger(__name__)

_DEFAULT_RECURSION_LIMIT = 200


def _emit(*, project_id: str, run_id: str, kind: str, payload: dict[str, Any]) -> None:
    try:
        event_bus.publish(project_id=project_id, run_id=run_id, kind=kind, payload=payload)
    except Exception:
        pass


class PipelineService:
    def __init__(self) -> None:
        self._graph = None
        self._saver_cm = None
        self._saver = None
        self._ctx = None
        self._inited = False
        self._monitored_jobs: set[str] = set()

    # ---- 初始化（在 run_queue loop 上执行）----
    async def _ensure_inited(self) -> None:
        if self._inited:
            return
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        from .agent_adapter import run_phase_agent
        from .graph import build_pipeline_graph
        from .launchpad_bridge import RealLaunchpadBridge

        db_path = Path(settings.atoms_data_root) / "orchestration_checkpoints.sqlite"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._saver_cm = AsyncSqliteSaver.from_conn_string(str(db_path))
        self._saver = await self._saver_cm.__aenter__()

        ctx = OrchestrationContext(
            agent_runner=run_phase_agent,
            launchpad=RealLaunchpadBridge(),
            continue_policy=default_continue_policy,
            emit=_emit,
        )
        self._ctx = ctx
        self._graph = build_pipeline_graph(ctx, checkpointer=self._saver)
        self._inited = True
        logger.info("[orchestration] pipeline graph compiled, checkpointer=%s", db_path)

    def _config(self, run_id: str) -> dict[str, Any]:
        return {
            "configurable": {"thread_id": run_id},
            "recursion_limit": _DEFAULT_RECURSION_LIMIT,
        }

    # ---- 外部动作（同步包装，内部 schedule 到 run_queue loop）----
    def start(
        self,
        *,
        project_id: str,
        run_id: str,
        task_desc: str,
        auto_monitor: bool = True,
        **state_kwargs: Any,
    ) -> dict[str, Any]:
        """启动一条流水线（后台运行，立即返回）。"""
        from ..agentbase.run_queue import run_queue

        thread_id = self._thread_id(project_id, run_id)

        async def _go() -> None:
            await self._ensure_inited()
            init_state = new_pipeline_state(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                task_desc=task_desc,
                started_at=time.time(),
                **state_kwargs,
            )
            try:
                res = await self._graph.ainvoke(dict(init_state), self._config(run_id))
                if auto_monitor:
                    self._after_invoke(project_id=project_id, run_id=run_id, res=res)
            except Exception:
                logger.exception("[orchestration] pipeline run failed run=%s", run_id)

        run_queue.schedule_coroutine(_go())
        _emit(project_id=project_id, run_id=run_id, kind="pipeline_started", payload={"task_desc": task_desc})
        return {"ok": True, "run_id": run_id, "thread_id": thread_id}

    def resume(
        self, *, project_id: str, run_id: str, resume_value: Any, auto_monitor: bool = True
    ) -> dict[str, Any]:
        """外部监控在 job 终态后唤醒图，回填 job 产物。"""
        from langgraph.types import Command

        from ..agentbase.run_queue import run_queue

        async def _go() -> None:
            await self._ensure_inited()
            try:
                res = await self._graph.ainvoke(Command(resume=resume_value), self._config(run_id))
                if auto_monitor:
                    self._after_invoke(project_id=project_id, run_id=run_id, res=res)
            except Exception:
                logger.exception("[orchestration] pipeline resume failed run=%s", run_id)

        run_queue.schedule_coroutine(_go())
        _emit(project_id=project_id, run_id=run_id, kind="pipeline_resumed", payload={})
        return {"ok": True, "run_id": run_id}

    # ---- 自驱动监控：图在 phase8_await 挂起时，轮询 job 终态并自动 resume ----
    def _after_invoke(self, *, project_id: str, run_id: str, res: dict[str, Any]) -> None:
        job_id = self._extract_awaiting_job(res)
        if not job_id or job_id in self._monitored_jobs:
            return
        self._monitored_jobs.add(job_id)

        from ..agentbase.run_queue import run_queue

        timeout_s = float((res or {}).get("job_timeout_s") or 12 * 3600.0)

        async def _monitor() -> None:
            from langgraph.types import Command

            try:
                info = await self._ctx.launchpad.await_job_terminal(
                    job_id=job_id, timeout_s=timeout_s
                )
                status = str(info.get("status") or "").upper()
                resume_value = {
                    "passed": status == "COMPLETED",
                    "status": status,
                    "raw": info,
                }
                # 直接在本协程内 resume（同一 loop），续跑后再挂监控。
                next_res = await self._graph.ainvoke(
                    Command(resume=resume_value), self._config(run_id)
                )
                self._after_invoke(project_id=project_id, run_id=run_id, res=next_res)
            except Exception:
                logger.exception("[orchestration] job monitor failed run=%s job=%s", run_id, job_id)
            finally:
                self._monitored_jobs.discard(job_id)

        run_queue.schedule_coroutine(_monitor())

    @staticmethod
    def _extract_awaiting_job(res: dict[str, Any]) -> str:
        interrupts = (res or {}).get("__interrupt__") or []
        for it in interrupts:
            val = getattr(it, "value", None) or (it if isinstance(it, dict) else None)
            if isinstance(val, dict) and val.get("awaiting_job"):
                return str(val.get("awaiting_job"))
        return ""

    def get_state(self, *, project_id: str, run_id: str) -> dict[str, Any]:
        """读取流水线当前 checkpoint 状态（含循环位置 / 是否在等待 job）。"""
        from ..agentbase.run_queue import run_queue

        async def _go() -> dict[str, Any]:
            await self._ensure_inited()
            snap = await self._graph.aget_state(self._config(run_id))
            values = dict(snap.values or {})
            interrupts = []
            for task in (snap.tasks or []):
                for it in (getattr(task, "interrupts", None) or []):
                    interrupts.append(getattr(it, "value", None))
            return {
                "values": values,
                "next": list(snap.next or []),
                "interrupts": interrupts,
                "awaiting_job": bool(interrupts),
            }

        fut = run_queue.schedule_coroutine(_go())
        return fut.result(timeout=30)

    @staticmethod
    def _thread_id(project_id: str, run_id: str) -> str:
        """DB threads 表里的真实 thread_id（形如 thr_{run_id}），create_turn 外键要求。

        注意：LangGraph checkpoint 的 configurable.thread_id 用的是 run_id（见 _config），
        与这里的 DB thread_id 是两个不同概念，不可混用。
        """
        return db_store.get_thread_id(project_id=project_id, run_id=run_id)


pipeline_service = PipelineService()
