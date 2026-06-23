"""
TDD - TC-RF-001 ~ TC-RF-012
测试 ReadFile 工具的核心文件读取逻辑：_read_text_with_meta / _read_text_lines。

覆盖场景：
  TC-RF-001  文件不存在 → ToolError("file_not_found")
  TC-RF-002  小文件无 limit → 全量加载，total_lines 正确
  TC-RF-003  小文件带 limit → 前 N 行，total_lines 正确
  TC-RF-004  小文件带 offset+limit → 正确切片
  TC-RF-005  小文件 max_chars 截断 → is_truncated=True，内容上限精确
  TC-RF-006  大文件 (> _STREAMING_READ_THRESHOLD) 带 limit → 流式路径：内容正确，total_lines=None
  TC-RF-007  大文件带 limit → 性能：必须快速完成（< 1 s），不加载整个文件
  TC-RF-008  大文件带 offset+limit → 流式路径返回正确切片
  TC-RF-009  超大文件 (> _MAX_FULL_LOAD_BYTES) 无 limit → ToolError 含 "file_too_large"
  TC-RF-010  中等大文件 (> _STREAMING_READ_THRESHOLD, < _MAX_FULL_LOAD_BYTES) 无 limit → 正常全量加载
  TC-RF-011  含无效 UTF-8 字节 → 不崩溃，采用 errors="replace" 返回内容
  TC-RF-012  _read_text_lines 封装：is_truncated 时追加 "...(truncated)..."

运行：
  conda activate atoms && pytest backend/tests/test_read_file_tool.py -v
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.runtime import (  # noqa: E402
    _MAX_FULL_LOAD_BYTES,
    _STREAMING_READ_THRESHOLD,
    _read_text_lines,
    _read_text_with_meta,
    ToolError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_lines(p: Path, n: int, line_template: str = "line{i}\n") -> Path:
    """Write n lines to a file; return the path."""
    p.write_text("".join(line_template.format(i=i) for i in range(n)), encoding="utf-8")
    return p


def _write_large(p: Path, target_bytes: int) -> tuple[Path, int]:
    """
    Write a text file just above target_bytes.
    Each line is "LINEXXXXXX\n" (11 bytes).  Returns (path, total_line_count).
    """
    line = "LINEXXXXXX\n"  # 11 bytes per line
    n_lines = target_bytes // len(line.encode()) + 1
    p.write_text(line * n_lines, encoding="utf-8")
    return p, n_lines


# ---------------------------------------------------------------------------
# TC-RF-001  文件不存在 → ToolError("file_not_found")
# ---------------------------------------------------------------------------

class TestFileNotFound:
    def test_raises_file_not_found(self, tmp_path: Path):
        missing = tmp_path / "no_such_file.txt"
        with pytest.raises(ToolError, match="file_not_found"):
            _read_text_with_meta(missing)


# ---------------------------------------------------------------------------
# TC-RF-002  小文件无 limit → 全量加载，total_lines 正确
# ---------------------------------------------------------------------------

class TestSmallFileFullLoad:
    def test_returns_full_content_and_total_lines(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small.txt", n=10)

        res = _read_text_with_meta(p)

        assert res["ok"] is True
        assert res["total_lines"] == 10
        assert res["total_bytes"] == p.stat().st_size
        assert res["is_truncated"] is False
        lines = res["content"].splitlines()
        assert len(lines) == 10
        assert lines[0] == "line0"
        assert lines[9] == "line9"


# ---------------------------------------------------------------------------
# TC-RF-003  小文件带 limit → 前 N 行，total_lines 正确
# ---------------------------------------------------------------------------

class TestSmallFileWithLimit:
    def test_returns_first_n_lines(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small_limit.txt", n=20)

        res = _read_text_with_meta(p, limit=5)

        assert res["ok"] is True
        assert res["total_lines"] == 20
        lines = res["content"].splitlines()
        assert len(lines) == 5
        assert lines[0] == "line0"
        assert lines[4] == "line4"

    def test_limit_zero_returns_empty_content(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small_limit0.txt", n=5)

        res = _read_text_with_meta(p, limit=0)

        assert res["ok"] is True
        assert res["content"] == ""


# ---------------------------------------------------------------------------
# TC-RF-004  小文件带 offset+limit → 正确切片
# ---------------------------------------------------------------------------

class TestSmallFileWithOffsetAndLimit:
    def test_offset_and_limit_slice(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small_offset.txt", n=20)

        res = _read_text_with_meta(p, offset=6, limit=3)  # 1-based → lines 6,7,8

        assert res["ok"] is True
        lines = res["content"].splitlines()
        assert len(lines) == 3
        assert lines[0] == "line5"   # offset=6 → 0-based index 5
        assert lines[1] == "line6"
        assert lines[2] == "line7"

    def test_offset_beyond_eof_returns_empty(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small_overflow.txt", n=5)

        res = _read_text_with_meta(p, offset=100, limit=5)

        assert res["ok"] is True
        assert res["content"] == ""


# ---------------------------------------------------------------------------
# TC-RF-005  小文件 max_chars 截断 → is_truncated=True，内容上限精确
# ---------------------------------------------------------------------------

class TestSmallFileMaxCharsTruncation:
    def test_is_truncated_when_content_exceeds_max_chars(self, tmp_path: Path):
        # 写一个 1000 字符内容的文件，max_chars=100
        content = "A" * 1000
        p = tmp_path / "large_chars.txt"
        p.write_text(content, encoding="utf-8")

        res = _read_text_with_meta(p, max_chars=100)

        assert res["is_truncated"] is True
        assert len(res["content"]) == 100

    def test_not_truncated_when_content_within_max_chars(self, tmp_path: Path):
        p = _write_lines(tmp_path / "small_ntrunc.txt", n=3)

        res = _read_text_with_meta(p, max_chars=24000)

        assert res["is_truncated"] is False


# ---------------------------------------------------------------------------
# TC-RF-006  大文件带 limit → 流式路径：内容正确，total_lines=None
# ---------------------------------------------------------------------------

class TestLargeFileStreamingWithLimit:
    def test_correct_lines_returned_and_total_lines_is_none(self, tmp_path: Path):
        # 生成一个略大于流式阈值的文件，每行内容可预测
        target = _STREAMING_READ_THRESHOLD + 100 * 1024  # threshold + 100 KB
        p, _ = _write_large(tmp_path / "large.txt", target)

        res = _read_text_with_meta(p, limit=3)

        assert res["ok"] is True
        assert res["total_lines"] is None, "流式路径不应扫描全文计算 total_lines"
        lines = res["content"].splitlines()
        assert len(lines) == 3
        # 每行内容固定为 "LINEXXXXXX"
        assert all(line == "LINEXXXXXX" for line in lines)

    def test_limit_larger_than_file_returns_all_lines(self, tmp_path: Path):
        # 小于阈值的文件 + limit 超过实际行数 → 返回所有行
        p = _write_lines(tmp_path / "few_lines.txt", n=4)

        res = _read_text_with_meta(p, limit=100)

        assert res["ok"] is True
        assert len(res["content"].splitlines()) == 4


# ---------------------------------------------------------------------------
# TC-RF-007  大文件带 limit → 性能：快速完成（< 1 s）
# ---------------------------------------------------------------------------

class TestLargeFilePerformance:
    def test_large_file_with_limit_completes_quickly(self, tmp_path: Path):
        """
        limit=5 读大文件必须快速完成：流式按行读取、早停，不全量加载。
        阈值 1 s 是保守值；实际应在毫秒级。
        """
        target = _STREAMING_READ_THRESHOLD + 5 * 1024 * 1024  # threshold + 5 MB
        p, _ = _write_large(tmp_path / "perf.txt", target)

        t0 = time.monotonic()
        res = _read_text_with_meta(p, limit=5)
        elapsed = time.monotonic() - t0

        assert res["ok"] is True
        assert len(res["content"].splitlines()) == 5
        assert elapsed < 1.0, f"大文件 limit=5 读取耗时 {elapsed:.3f}s，超过 1s 阈值"


# ---------------------------------------------------------------------------
# TC-RF-008  大文件带 offset+limit → 流式路径返回正确切片
# ---------------------------------------------------------------------------

class TestLargeFileStreamingWithOffsetAndLimit:
    def test_offset_and_limit_on_large_file(self, tmp_path: Path):
        """
        流式路径下，offset+limit 必须跳过前 offset-1 行，
        返回从第 offset 行开始的 limit 行。
        每行格式 "line{i}"，可精确验证。
        """
        # 写大于阈值的文件，每行 "line{i}\n"（约 8-10 bytes）
        n = (_STREAMING_READ_THRESHOLD // 8) + 200  # 行数足够大
        p = _write_lines(tmp_path / "large_offset.txt", n=n)

        res = _read_text_with_meta(p, offset=11, limit=3)  # 1-based 11 → 0-based 10

        assert res["ok"] is True
        lines = res["content"].splitlines()
        assert len(lines) == 3
        assert lines[0] == "line10"
        assert lines[1] == "line11"
        assert lines[2] == "line12"


# ---------------------------------------------------------------------------
# TC-RF-009  超大文件无 limit → ToolError 含 "file_too_large"
# ---------------------------------------------------------------------------

class TestOverSizeFileNoLimit:
    def test_raises_file_too_large_when_no_limit(self, tmp_path: Path):
        target = _MAX_FULL_LOAD_BYTES + 512 * 1024  # 10 MB + 512 KB
        p, _ = _write_large(tmp_path / "huge.txt", target)

        with pytest.raises(ToolError, match="file_too_large"):
            _read_text_with_meta(p)

    def test_file_too_large_error_includes_size_in_mb(self, tmp_path: Path):
        target = _MAX_FULL_LOAD_BYTES + 512 * 1024
        p, _ = _write_large(tmp_path / "huge2.txt", target)

        with pytest.raises(ToolError) as exc_info:
            _read_text_with_meta(p)

        assert "MB" in str(exc_info.value), "ToolError 应包含文件大小（MB）信息，便于 LLM 自修复"


# ---------------------------------------------------------------------------
# TC-RF-010  中等大文件 (> 流式阈值, < 全量上限) 无 limit → 正常全量加载
# ---------------------------------------------------------------------------

class TestMediumFileNoLimit:
    def test_medium_file_loads_fully_when_no_limit(self, tmp_path: Path):
        """
        文件大于 _STREAMING_READ_THRESHOLD 但小于 _MAX_FULL_LOAD_BYTES 且不带 limit，
        应走正常全量加载路径，total_lines 有值。
        """
        target = _STREAMING_READ_THRESHOLD + 100 * 1024  # 约 1.1 MB
        p, n_lines = _write_large(tmp_path / "medium.txt", target)

        res = _read_text_with_meta(p)

        assert res["ok"] is True
        assert res["total_lines"] == n_lines
        assert res["total_bytes"] == p.stat().st_size


# ---------------------------------------------------------------------------
# TC-RF-011  含无效 UTF-8 字节 → 不崩溃，采用 replace 策略返回内容
# ---------------------------------------------------------------------------

class TestInvalidUtf8:
    def test_invalid_utf8_does_not_crash(self, tmp_path: Path):
        p = tmp_path / "bad_utf8.bin"
        p.write_bytes(b"valid start\xFF\xFEinvalid bytes\nline2\n")

        res = _read_text_with_meta(p)

        assert res["ok"] is True
        assert isinstance(res["content"], str)
        assert len(res["content"]) > 0

    def test_invalid_utf8_large_file_streaming_does_not_crash(self, tmp_path: Path):
        """流式路径同样使用 errors='replace'，不崩溃。"""
        line = b"valid\xFF\xFEline\n"
        target = _STREAMING_READ_THRESHOLD + 100 * 1024
        n = target // len(line) + 1
        p = tmp_path / "bad_utf8_large.bin"
        p.write_bytes(line * n)

        res = _read_text_with_meta(p, limit=5)

        assert res["ok"] is True
        assert isinstance(res["content"], str)


# ---------------------------------------------------------------------------
# TC-RF-012  _read_text_lines 封装：is_truncated 时追加 "...(truncated)..."
# ---------------------------------------------------------------------------

class TestReadTextLines:
    def test_truncated_suffix_appended(self, tmp_path: Path):
        content = "B" * 1000
        p = tmp_path / "trunc.txt"
        p.write_text(content, encoding="utf-8")

        result = _read_text_lines(p, max_chars=50)

        # _read_text_lines appends "\n...(truncated)..." (with leading newline)
        assert result.endswith("...(truncated)...")
        assert "\n...(truncated)..." in result
        # content portion is exactly max_chars characters
        content_part = result[: result.index("\n...(truncated)...")]
        assert len(content_part) == 50

    def test_no_suffix_when_not_truncated(self, tmp_path: Path):
        p = _write_lines(tmp_path / "notrunc.txt", n=3)

        result = _read_text_lines(p)

        assert "...(truncated)..." not in result
        assert result.strip() != ""
