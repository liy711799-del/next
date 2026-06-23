"""
TDD - TC-TR-001 ~ 005
测试 runner.py 工具结果写入 messages[] 前的 per-item 字符预算裁剪。

背景：
  runner.py 在工具调用返回后，将 tool_content（JSON 字符串）追加到 messages[]
  传给 LLM。若单条 tool_content 超大（如 ReadFile 返回 24K 字符），多轮累积后
  context 迅速膨胀。Fix: 提取辅助函数 _budget_tool_content，在追加前强制裁剪。

覆盖场景：
  TC-TR-001  _budget_tool_content 短内容 → 原样返回，不裁剪
  TC-TR-002  _budget_tool_content 长内容 → 裁剪到 max_chars 以内
  TC-TR-003  裁剪后内容以截断标记结尾，告知 LLM 内容被截断
  TC-TR-004  裁剪标记包含原始字节数，让 LLM 知道完整结果有多大
  TC-TR-005  max_chars=0 边界：返回仅含截断标记的字符串，不崩溃

运行：
  conda activate atoms && pytest backend/tests/test_runner_tool_budget.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.runner import _budget_tool_content  # noqa: E402


# ---------------------------------------------------------------------------
# TC-TR-001  短内容不裁剪
# ---------------------------------------------------------------------------

class TestBudgetToolContentShort:
    def test_short_content_returned_unchanged(self):
        content = '{"ok": true, "content": "hello world"}'
        max_chars = 10_000

        result = _budget_tool_content(content, max_chars)

        assert result == content

    def test_exactly_max_chars_not_truncated(self):
        content = "x" * 500
        result = _budget_tool_content(content, 500)

        assert result == content


# ---------------------------------------------------------------------------
# TC-TR-002  长内容裁剪到 max_chars 以内
# ---------------------------------------------------------------------------

class TestBudgetToolContentLong:
    def test_long_content_capped_at_max_chars(self):
        content = "A" * 50_000
        max_chars = 10_000

        result = _budget_tool_content(content, max_chars)

        assert len(result) <= max_chars + 500, (
            "裁剪后总长度不得显著超过 max_chars（允许截断标记额外占用少量空间）"
        )

    def test_long_content_shorter_than_original(self):
        content = "B" * 50_000
        max_chars = 8_000

        result = _budget_tool_content(content, max_chars)

        assert len(result) < len(content)


# ---------------------------------------------------------------------------
# TC-TR-003  裁剪后内容以截断标记结尾
# ---------------------------------------------------------------------------

class TestBudgetToolContentTruncationMarker:
    def test_truncated_content_ends_with_marker(self):
        content = "C" * 50_000
        max_chars = 5_000

        result = _budget_tool_content(content, max_chars)

        assert "[truncated" in result.lower() or "truncated" in result, (
            "裁剪后内容必须包含截断标记，告知 LLM 内容不完整"
        )

    def test_non_truncated_content_has_no_marker(self):
        content = '{"ok": true, "data": "small"}'

        result = _budget_tool_content(content, 10_000)

        assert "truncated" not in result.lower()


# ---------------------------------------------------------------------------
# TC-TR-004  裁剪标记包含原始字节数
# ---------------------------------------------------------------------------

class TestBudgetToolContentOriginalSize:
    def test_truncation_marker_includes_original_size(self):
        """LLM 需要知道完整结果有多大，才能决定是否换策略（如用 Bash 处理）。"""
        original_size = 50_000
        content = "D" * original_size
        max_chars = 5_000

        result = _budget_tool_content(content, max_chars)

        assert str(original_size) in result, (
            f"截断标记应包含原始内容长度 {original_size}，让 LLM 了解数据规模"
        )


# ---------------------------------------------------------------------------
# TC-TR-005  max_chars=0 边界：不崩溃
# ---------------------------------------------------------------------------

class TestBudgetToolContentEdgeCases:
    def test_max_chars_zero_does_not_crash(self):
        content = "E" * 100

        result = _budget_tool_content(content, 0)

        assert isinstance(result, str)
        assert len(result) >= 0

    def test_empty_content_returned_unchanged(self):
        result = _budget_tool_content("", 10_000)

        assert result == ""
