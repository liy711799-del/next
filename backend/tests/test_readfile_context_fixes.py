"""
TDD - TC-RF-BIN-001 ~ 007, TC-RF-TN-001 ~ 005
测试 ReadFile 工具的两处 context 优化：
  (A) 二进制文件检测 — 拒绝读取 .xlsx/.xls/.docx/.pdf 等，避免乱码塞满上下文
  (B) 截断说明字段 — is_truncated=True 时在结果中注入 truncation_note，
      明确告知 LLM 是 max_chars 截断（不是 limit=），以及 total_lines/total_bytes

覆盖场景：
  TC-RF-BIN-001  ReadFile .xlsx → ok=False, error_type=BinaryFileNotSupported
  TC-RF-BIN-002  ReadFile .xls  → ok=False, error_type=BinaryFileNotSupported
  TC-RF-BIN-003  ReadFile .docx → ok=False, error_type=BinaryFileNotSupported
  TC-RF-BIN-004  ReadFile .pdf  → ok=False, error_type=BinaryFileNotSupported
  TC-RF-BIN-005  ReadFile .txt  → 正常读取，不触发二进制检测
  TC-RF-BIN-006  ReadFile .csv  → 正常读取，不触发二进制检测
  TC-RF-BIN-007  BinaryFileNotSupported error_message 包含使用建议（ReadDocument/AnalyzeImage）

  TC-RF-TN-001   大文件（> max_chars）→ result 包含 truncation_note 字段
  TC-RF-TN-002   truncation_note 说明是 max_chars 截断，而非 limit=
  TC-RF-TN-003   truncation_note 包含 total_lines 和 total_bytes 数值
  TC-RF-TN-004   result 顶层包含 total_lines, total_bytes, is_truncated 字段
  TC-RF-TN-005   未截断时 result 不含 truncation_note 字段

运行：
  conda activate atoms && pytest backend/tests/test_readfile_context_fixes.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.runtime import ToolCall, tool_runtime  # noqa: E402


# ---------------------------------------------------------------------------
# 公共 mock helper
# ---------------------------------------------------------------------------

def _make_patches(tmp_path: Path):
    """返回调用 _execute_inner 所需的最小 patch 集合。"""
    return [
        patch("app.agentbase.tools.runtime.db_store"),
        patch("app.agentbase.tools.runtime.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
    ]


def _call_read_file(tmp_path: Path, file_path: str, **extra_args) -> dict:
    """通过 _execute_inner 调用 ReadFile，返回结果 dict。"""
    patches = _make_patches(tmp_path)
    with patches[0] as mock_db, patches[1], patches[2], patches[3]:
        mock_db.get_thread_id.return_value = "thread-001"
        result = tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(
                tool_call_id="tc-test",
                name="ReadFile",
                arguments={"path": file_path, **extra_args},
            ),
            assistant_message_id="msg-test",
        )
    return result


# ---------------------------------------------------------------------------
# (A) 二进制文件检测 TC-RF-BIN-001 ~ 007
# ---------------------------------------------------------------------------

class TestBinaryFileDetection:

    # TC-RF-BIN-001
    def test_xlsx_returns_binary_not_supported_error(self, tmp_path: Path):
        p = tmp_path / "data.xlsx"
        p.write_bytes(b"PK\x03\x04fake xlsx binary content")

        result = _call_read_file(tmp_path, "/data.xlsx")

        assert result["ok"] is False
        assert result["error_type"] == "BinaryFileNotSupported"

    # TC-RF-BIN-002
    def test_xls_returns_binary_not_supported_error(self, tmp_path: Path):
        p = tmp_path / "data.xls"
        p.write_bytes(b"\xd0\xcf\x11\xe0fake xls binary")

        result = _call_read_file(tmp_path, "/data.xls")

        assert result["ok"] is False
        assert result["error_type"] == "BinaryFileNotSupported"

    # TC-RF-BIN-003
    def test_docx_returns_binary_not_supported_error(self, tmp_path: Path):
        p = tmp_path / "report.docx"
        p.write_bytes(b"PK\x03\x04fake docx binary content")

        result = _call_read_file(tmp_path, "/report.docx")

        assert result["ok"] is False
        assert result["error_type"] == "BinaryFileNotSupported"

    # TC-RF-BIN-004
    def test_pdf_returns_binary_not_supported_error(self, tmp_path: Path):
        p = tmp_path / "doc.pdf"
        p.write_bytes(b"%PDF-1.4 fake pdf content")

        result = _call_read_file(tmp_path, "/doc.pdf")

        assert result["ok"] is False
        assert result["error_type"] == "BinaryFileNotSupported"

    # TC-RF-BIN-005
    def test_txt_file_reads_normally(self, tmp_path: Path):
        p = tmp_path / "notes.txt"
        p.write_text("hello world\n", encoding="utf-8")

        result = _call_read_file(tmp_path, "/notes.txt")

        assert result["ok"] is True
        assert "hello world" in result["content"]

    # TC-RF-BIN-006
    def test_csv_file_reads_normally(self, tmp_path: Path):
        p = tmp_path / "data.csv"
        p.write_text("col1,col2\n1,2\n3,4\n", encoding="utf-8")

        result = _call_read_file(tmp_path, "/data.csv")

        assert result["ok"] is True
        assert "col1" in result["content"]

    # TC-RF-BIN-007
    def test_binary_error_message_contains_usage_hint(self, tmp_path: Path):
        """error_message 必须告知 LLM 正确的替代工具（ReadDocument 或 AnalyzeImage）。"""
        p = tmp_path / "data.xlsx"
        p.write_bytes(b"PK\x03\x04fake xlsx")

        result = _call_read_file(tmp_path, "/data.xlsx")

        assert result["ok"] is False
        msg = result.get("error_message", "")
        # 必须包含替代方案，让 LLM 知道下一步怎么做
        assert "ReadDocument" in msg or "AnalyzeImage" in msg, (
            f"error_message 应包含使用建议（ReadDocument/AnalyzeImage），实际: {msg!r}"
        )


# ---------------------------------------------------------------------------
# (B) 截断说明字段 TC-RF-TN-001 ~ 005
# ---------------------------------------------------------------------------

class TestTruncationNote:

    def _make_large_file(self, tmp_path: Path, chars: int = 30000) -> Path:
        """创建超过默认 max_chars(24000) 的文本文件，内容可预测。"""
        p = tmp_path / "large.csv"
        # 每行 100 chars + 换行，确保行数和内容可控
        line = "A" * 99 + "\n"
        n_lines = chars // len(line) + 1
        p.write_text(line * n_lines, encoding="utf-8")
        return p

    # TC-RF-TN-001
    def test_truncated_result_contains_truncation_note(self, tmp_path: Path):
        self._make_large_file(tmp_path)

        result = _call_read_file(tmp_path, "/large.csv")

        assert result["ok"] is True
        assert result["is_truncated"] is True
        assert "truncation_note" in result, (
            "is_truncated=True 时 result 必须包含 truncation_note 字段"
        )

    # TC-RF-TN-002
    def test_truncation_note_says_max_chars_not_limit(self, tmp_path: Path):
        """LLM 必须能区分：是 max_chars 截断（增大 limit= 无效）。"""
        self._make_large_file(tmp_path)

        result = _call_read_file(tmp_path, "/large.csv")

        note = result.get("truncation_note", "")
        assert "max_chars" in note or "budget" in note, (
            f"truncation_note 应说明是 max_chars/budget 截断，实际: {note!r}"
        )
        # 不能错误地暗示增大 limit= 有帮助
        assert "limit=" not in note or "NOT" in note or "无效" in note, (
            "truncation_note 不能让 LLM 误以为增大 limit= 能显示更多内容"
        )

    # TC-RF-TN-003
    def test_truncation_note_includes_file_stats(self, tmp_path: Path):
        """truncation_note 应包含 total_lines 和 total_bytes，让 LLM 了解文件规模。"""
        p = self._make_large_file(tmp_path)
        expected_bytes = p.stat().st_size

        result = _call_read_file(tmp_path, "/large.csv")

        note = result.get("truncation_note", "")
        assert "total_lines" in note or str(result.get("total_lines", "")) in note, (
            "truncation_note 应包含 total_lines 信息"
        )
        assert "total_bytes" in note or str(expected_bytes) in note, (
            "truncation_note 应包含 total_bytes 信息"
        )

    # TC-RF-TN-004
    def test_result_has_top_level_stats_fields(self, tmp_path: Path):
        """result 顶层必须有 total_lines, total_bytes, is_truncated，供上层使用。"""
        self._make_large_file(tmp_path)

        result = _call_read_file(tmp_path, "/large.csv")

        assert "total_lines" in result, "result 缺少 total_lines 字段"
        assert "total_bytes" in result, "result 缺少 total_bytes 字段"
        assert "is_truncated" in result, "result 缺少 is_truncated 字段"
        assert isinstance(result["total_lines"], int)
        assert isinstance(result["total_bytes"], int)
        assert result["total_bytes"] > 0

    # TC-RF-TN-005
    def test_no_truncation_note_when_content_fits(self, tmp_path: Path):
        """未截断时不应存在 truncation_note，避免干扰 LLM。"""
        p = tmp_path / "small.csv"
        p.write_text("col1,col2\n1,2\n", encoding="utf-8")

        result = _call_read_file(tmp_path, "/small.csv")

        assert result["ok"] is True
        assert result["is_truncated"] is False
        assert "truncation_note" not in result, (
            "未截断时 result 不应包含 truncation_note"
        )
