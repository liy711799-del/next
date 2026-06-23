"""Phase 1 foundation: registry metadata, tool batch partition, run_queue scheduler."""
from __future__ import annotations

import asyncio
import concurrent.futures

from app.agentbase.run_queue import RunQueue
from app.agentbase.runner import _partition_tool_batches
from app.agentbase.tools.registry import assert_system_tools_have_parallel_metadata, system_tools


def test_system_tools_all_have_parallel_safe() -> None:
    assert_system_tools_have_parallel_metadata()
    tools = system_tools()
    names = []
    for t in tools:
        fn = t.get("function") or {}
        names.append(str(fn.get("name")))
    assert "Grep" in names
    grep = next(x for x in tools if (x.get("function") or {}).get("name") == "Grep")
    assert (grep["function"].get("x_parallel_safe")) is True


def test_partition_respects_parallel_safe_metadata() -> None:
    tools = system_tools()
    tcs = [
        {"id": "a", "name": "ReadFile", "arguments": {}},
        {"id": "b", "name": "ReadFile", "arguments": {}},
        {"id": "c", "name": "Bash", "arguments": {"command": "echo"}},
    ]
    batches = _partition_tool_batches(tcs, tools)
    assert len(batches) == 2
    assert batches[0][0] is True and len(batches[0][1]) == 2
    assert batches[1][0] is False and batches[1][1][0]["name"] == "Bash"


def test_run_queue_schedule_coroutine_runs_on_queue_loop() -> None:
    rq = RunQueue()
    seen: list[int] = []

    async def _probe() -> str:
        seen.append(id(asyncio.get_running_loop()))
        return "ok"

    fut: concurrent.futures.Future = rq.schedule_coroutine(_probe())
    assert fut.result(timeout=5.0) == "ok"
    assert seen and seen[0] == id(rq._loop)

