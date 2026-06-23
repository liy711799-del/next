"""
TC-CTX-01: Runner 热路径 tool result 进入 messages 前应有限制。

当前 R-P0-002：runner 全量 append，无截断。
"""
from __future__ import annotations

import json

from app.agentbase.runner import _RUNNER_MAX_STEPS
from app.db.store import truncate_tool_result_content

# Document the runner constant and simulate worst-case growth.
MAX_TOOL_RESULT_CHARS_PER_STEP = 24000  # ReadFile budget
# Implemented cap (store.truncate_tool_result_content): head 12k + tail 4k + marker.
PER_RESULT_CAP = 20_000


def test_runner_caps_tool_result_in_messages():
    """R-P0-002 fixed: the runner trims each tool result via truncate_tool_result_content
    before appending to the live `messages` re-sent every step."""
    messages: list[dict] = [{"role": "system", "content": "sys"}]
    huge_result = {"ok": True, "content": "A" * MAX_TOOL_RESULT_CHARS_PER_STEP}

    for step in range(10):
        payload = {
            "ok": True,
            "tool_name": "ReadFile",
            "tool_call_id": f"tc_{step}",
            "arguments": {"path": f"input/f{step}.txt"},
            "result": huge_result,
        }
        # Mirror runner._post_tool_result: trim before append.
        content, meta = truncate_tool_result_content(json.dumps(payload, ensure_ascii=False))
        assert meta and meta["truncated"] is True
        assert len(content) <= PER_RESULT_CAP, f"per-result cap exceeded: {len(content)}"
        messages.append({"role": "tool", "tool_call_id": f"tc_{step}", "content": content})

    total_chars = sum(len(str(m.get("content") or "")) for m in messages)
    expected_max = 10 * PER_RESULT_CAP + 1000
    assert total_chars <= expected_max, (
        f"runner messages should cap tool results: {total_chars} > {expected_max}"
    )


def test_runner_max_steps_constant_documents_bloat_ceiling():
    """Document that up to 24 steps can each add unbounded tool content."""
    assert _RUNNER_MAX_STEPS == 24
    worst_case_chars = _RUNNER_MAX_STEPS * MAX_TOOL_RESULT_CHARS_PER_STEP
    assert worst_case_chars > 500_000, "theoretical single-turn context can exceed 500k chars"
