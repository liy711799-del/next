from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.runner import (  # noqa: E402
    _is_tool_only_step,
    _should_emit_tool_checkpoint,
)


def test_is_tool_only_step_true_when_tool_calls_and_no_text() -> None:
    assert _is_tool_only_step("", [{"id": "tc_1", "name": "ReadFile"}]) is True
    assert _is_tool_only_step("   ", [{"id": "tc_1", "name": "ReadFile"}]) is True


def test_is_tool_only_step_false_when_has_text_or_no_tools() -> None:
    assert _is_tool_only_step("先看一下目录", [{"id": "tc_1", "name": "ListDir"}]) is False
    assert _is_tool_only_step("", []) is False


def test_should_emit_tool_checkpoint_by_calls_or_elapsed() -> None:
    assert _should_emit_tool_checkpoint(
        is_tool_only_step=True,
        calls_since_text=1,
        elapsed_since_text_s=1.0,
        calls_threshold=8,
        elapsed_threshold_s=20.0,
    ) is False
    assert _should_emit_tool_checkpoint(
        is_tool_only_step=True,
        calls_since_text=8,
        elapsed_since_text_s=1.0,
        calls_threshold=8,
        elapsed_threshold_s=20.0,
    ) is True
    assert _should_emit_tool_checkpoint(
        is_tool_only_step=True,
        calls_since_text=2,
        elapsed_since_text_s=21.0,
        calls_threshold=8,
        elapsed_threshold_s=20.0,
    ) is True
    assert _should_emit_tool_checkpoint(
        is_tool_only_step=False,
        calls_since_text=2,
        elapsed_since_text_s=25.0,
        calls_threshold=8,
        elapsed_threshold_s=20.0,
    ) is False

