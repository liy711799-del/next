"""
TC-GREP-01: Grep ReDoS / 大文件 / 大目录 应有界，不阻塞、不 OOM。

R-P1-001 fixed: regex engine + per-match timeout + file-size/line/file-count caps + wall-clock
deadline + line-by-line streaming. _grep now returns (hits, meta).
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.agentbase.tools.runtime import ToolCall, ToolError, _grep, tool_runtime

from .conftest import mk_project_and_run


def test_grep_redos_completes_quickly(tmp_path: Path):
    """Malicious regex must NOT hang: the regex engine + caps keep it well under the deadline."""
    big = tmp_path / "redos_target.txt"
    big.write_text("a" * 60 + "!\n" + ("padding\n" * 50_000), encoding="utf-8")

    t0 = time.monotonic()
    hits, meta = _grep(big, pattern=r"(a+)+$", recursive=False, max_hits=5)
    elapsed = time.monotonic() - t0

    assert elapsed < 15.0, f"grep ReDoS took {elapsed:.1f}s (R-P1-001)"
    assert isinstance(hits, list)
    assert isinstance(meta, dict)


def test_grep_streams_large_file_without_oom(tmp_path: Path):
    """A sub-cap large file is scanned line-by-line (no full read into memory)."""
    f = tmp_path / "big.txt"
    f.write_text("needle\n" + ("x" * 500_000), encoding="utf-8")
    t0 = time.monotonic()
    hits, meta = _grep(f, pattern="needle", recursive=False)
    elapsed = time.monotonic() - t0
    assert len(hits) >= 1
    assert elapsed < 15.0


def test_grep_rejects_oversized_single_file(tmp_path: Path):
    """A single-file target above the size cap is rejected (agent should use Bash)."""
    f = tmp_path / "huge.txt"
    f.write_text("x" * (3 * 1024 * 1024), encoding="utf-8")  # 3MB > 2MB cap
    with pytest.raises(ToolError, match="file_too_large|grep_file_limit"):
        _grep(f, pattern="x", recursive=False)


def test_grep_skips_oversized_files_in_dir(tmp_path: Path):
    """Oversized files are skipped (not fatal) during a directory walk."""
    (tmp_path / "small.txt").write_text("needle\n", encoding="utf-8")
    (tmp_path / "huge.txt").write_text("needle\n" + "x" * (3 * 1024 * 1024), encoding="utf-8")
    hits, meta = _grep(tmp_path, pattern="needle", recursive=True)
    assert any(h["path"] == "small.txt" for h in hits)
    assert meta["skipped_large"] >= 1


def test_grep_skips_archive_dir_from_root(tmp_path: Path):
    (tmp_path / "visible.txt").write_text("needle\n", encoding="utf-8")
    trash_file = tmp_path / "archive" / "trash" / "deleted.md"
    trash_file.parent.mkdir(parents=True, exist_ok=True)
    trash_file.write_text("needle\n", encoding="utf-8")

    hits, _ = _grep(tmp_path, pattern="needle", recursive=True)
    paths = {h["path"] for h in hits}
    assert "visible.txt" in paths
    assert not any("archive" in p for p in paths)

    trash_hits, _ = _grep(trash_file.parent, pattern="needle", recursive=True)
    assert any("deleted.md" in h["path"] for h in trash_hits)


def test_grep_tool_on_workspace_dir_is_bounded():
    project_id, run_id, _ = mk_project_and_run(name_prefix="grep_dir")
    from app.workspace.paths import workspace_root

    root = workspace_root(project_id)
    data_dir = root / "input" / "grep_stress"
    data_dir.mkdir(parents=True, exist_ok=True)
    for i in range(20):
        (data_dir / f"f{i}.txt").write_text(f"line{i}\n" * 1000, encoding="utf-8")

    t0 = time.monotonic()
    result = tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id="tc_grep_stress",
            name="Grep",
            arguments={"path": "input/grep_stress", "pattern": "line1", "recursive": True},
        ),
        assistant_message_id=None,
    )
    elapsed = time.monotonic() - t0
    assert result.get("ok") is True
    assert "truncated" in result and "files_scanned" in result
    assert elapsed < 30.0
