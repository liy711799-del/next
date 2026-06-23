"""
Phase 3 压力探测：并行工具分区、长历史 assemble、cancel_guard 注册。

不依赖 HTTP；测量耗时与资源边界。
"""
from __future__ import annotations

import time
import uuid

import pytest

from app.agentbase.cancel_guard import cancel_guard
from app.agentbase.runner import _partition_tool_batches
from app.agentbase.tools.registry import system_tools
from app.context.assembler import assemble_context
from app.context.token_estimator import estimate_tokens_message

from .conftest import mk_project_and_run, seed_user_assistant_turns


def test_partition_parallel_batches_respects_generate_image_collision():
    tools = system_tools()
    tcs = [
        {"id": "tc1", "name": "GenerateImage", "arguments": {"path": "lab/diagrams/a.png", "prompt": "p1"}},
        {"id": "tc2", "name": "GenerateImage", "arguments": {"path": "lab/diagrams/a.png", "prompt": "p2"}},
        {"id": "tc3", "name": "ReadFile", "arguments": {"path": "input/x.txt"}},
        {"id": "tc4", "name": "ReadFile", "arguments": {"path": "input/y.txt"}},
    ]
    batches = _partition_tool_batches(tcs, tools)
    # Same-path GenerateImage must not share a parallel batch.
    gi_batches = [b for is_safe, b in batches if is_safe and any(x["name"] == "GenerateImage" for x in b)]
    for batch in gi_batches:
        paths = [x["arguments"]["path"] for x in batch if x["name"] == "GenerateImage"]
        assert len(paths) == len(set(paths)), "same output path must not be parallel"


def test_assemble_large_history_latency():
    project_id, run_id, thread_id = mk_project_and_run(name_prefix="stress_hist")
    seed_user_assistant_turns(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        n_pairs=100,
        chars_per_msg=2000,
    )
    t0 = time.monotonic()
    assembled = assemble_context(
        project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id
    )
    elapsed = time.monotonic() - t0
    tokens = sum(estimate_tokens_message(m) for m in assembled.messages)
    assert elapsed < 10.0, f"assemble 100 pairs took {elapsed:.1f}s"
    assert tokens > 50_000, "precondition: large history"
    assert assembled.context_manifest.get("history_count", 0) >= 100


def test_cancel_guard_subprocess_registration():
    project_id, run_id, _ = mk_project_and_run(name_prefix="stress_cancel")
    class _FakeProc:
        def __init__(self):
            self.killed = False
            self._rc = None

        def poll(self):
            return self._rc

        def terminate(self):
            pass

        def kill(self):
            self.killed = True
            self._rc = -9

        def wait(self, timeout=None):
            return self._rc if self._rc is not None else 0

    proc = _FakeProc()
    cancel_guard.register_subprocess(project_id=project_id, run_id=run_id, proc=proc)
    cancel_guard.request_cancel(project_id=project_id, run_id=run_id)
    assert cancel_guard.is_cancel_requested(project_id=project_id, run_id=run_id)
    cancel_guard.clear_cancel(project_id=project_id, run_id=run_id)
    cancel_guard.unregister_subprocess(project_id=project_id, run_id=run_id, proc=proc)


def test_parallel_readfile_batch_partition():
    tools = system_tools()
    tcs = [{"id": f"tc{i}", "name": "ReadFile", "arguments": {"path": f"input/f{i}.txt"}} for i in range(8)]
    batches = _partition_tool_batches(tcs, tools)
    parallel = [b for is_safe, b in batches if is_safe and len(b) > 1]
    assert parallel, "8 parallel-safe ReadFile calls should batch together"
    assert sum(len(b) for _, b in batches) == 8
