"""
TC-QUEUE-01: RunQueue worker 异常应 surface 到 run status，而非静默 idle。

R-P1-002
"""
from __future__ import annotations

import asyncio
import uuid
from unittest.mock import patch

from app.agentbase.run_queue import QueueItem, RunQueue
from app.db.store import db_store

from .conftest import mk_project_and_run


def test_worker_should_set_run_error_on_failure():
    """R-P1-002 fixed: an unexpected runner escape marks the run as error, not silent idle."""
    async def _run():
        project_id, run_id, thread_id = mk_project_and_run(name_prefix="queue_err_desired")
        user_turn_id = f"turn_{uuid.uuid4().hex[:10]}"
        q = RunQueue()
        key = (project_id, run_id)

        def _boom(*_a, **_k):
            raise RuntimeError("audit_injected_runner_failure")

        item = QueueItem(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            user_turn_id=user_turn_id,
            user_text="trigger failure",
            kind="input",
        )

        with q._guard:
            q._queues[key] = [item]

        with patch("app.agentbase.run_queue.run_chat_turn", side_effect=_boom):
            await q._worker(project_id, run_id)

        run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
        assert str(run_rec.get("status") or "") == "error"

    asyncio.run(_run())
