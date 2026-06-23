"""Glob tool: name/path discovery across the tree, bounded and noise-pruned."""
from __future__ import annotations

from pathlib import Path

from app.agentbase.tools.runtime import ToolCall, _glob, tool_runtime
from app.agentbase.tools.registry import system_tools, assert_system_tools_have_parallel_metadata
from app.db.store import db_store


def _seed(d: Path) -> None:
    (d / "sub").mkdir()
    (d / "input" / "x").mkdir(parents=True)
    (d / "a.csv").write_text("x")
    (d / "sub" / "b.csv").write_text("x")
    (d / "sub" / "c.txt").write_text("x")
    (d / "input" / "x" / "y.json").write_text("x")
    (d / ".hidden").mkdir()
    (d / ".hidden" / "h.csv").write_text("x")
    (d / "node_modules").mkdir()
    (d / "node_modules" / "n.csv").write_text("x")


def test_glob_registered_and_parallel_safe():
    assert_system_tools_have_parallel_metadata()
    glob = next(t for t in system_tools() if t["function"]["name"] == "Glob")
    assert glob["function"]["x_parallel_safe"] is True


def test_glob_recursive_and_single_level(tmp_path: Path):
    _seed(tmp_path)
    rec, _ = _glob(tmp_path, pattern="**/*.csv", max_results=100, max_entries=10000)
    assert rec == ["a.csv", "sub/b.csv"]  # incl. root level; dot/noise dirs pruned

    name_anywhere, _ = _glob(tmp_path, pattern="*.csv", max_results=100, max_entries=10000)
    assert name_anywhere == ["a.csv", "sub/b.csv"]  # slash-free → basename at any depth

    scoped, _ = _glob(tmp_path, pattern="sub/*.csv", max_results=100, max_entries=10000)
    assert scoped == ["sub/b.csv"]  # path with slash → exact level

    nested, _ = _glob(tmp_path, pattern="input/**/*.json", max_results=100, max_entries=10000)
    assert nested == ["input/x/y.json"]


def test_glob_prunes_dot_and_noise_dirs(tmp_path: Path):
    _seed(tmp_path)
    everything, _ = _glob(tmp_path, pattern="**/*", max_results=1000, max_entries=10000)
    assert not any("node_modules" in m or m.startswith(".") for m in everything)


def test_glob_skips_archive_dir(tmp_path: Path):
    (tmp_path / "visible.txt").write_text("x")
    trash_file = tmp_path / "archive" / "trash" / "deleted.md"
    trash_file.parent.mkdir(parents=True, exist_ok=True)
    trash_file.write_text("x")

    matches, _ = _glob(tmp_path, pattern="**/*", max_results=1000, max_entries=10000)
    assert "visible.txt" in matches
    assert not any("archive" in m for m in matches)

    scoped, _ = _glob(trash_file.parent, pattern="**/*", max_results=100, max_entries=10000)
    assert any("deleted.md" in m for m in scoped)


def test_glob_result_cap(tmp_path: Path):
    for i in range(50):
        (tmp_path / f"f{i}.txt").write_text("x")
    matches, meta = _glob(tmp_path, pattern="*.txt", max_results=10, max_entries=10000)
    assert len(matches) == 10
    assert meta["truncated"] is True


def test_glob_tool_dispatch():
    from app.workspace.paths import workspace_root

    created = db_store.create_project(owner_id="test_owner", name="glob_dispatch")
    project_id = created.project_id
    run = db_store.create_run(project_id, "run", None)

    root = workspace_root(project_id)
    (root / "input" / "deep").mkdir(parents=True, exist_ok=True)
    (root / "input" / "deep" / "data.csv").write_text("x")
    result = tool_runtime.execute(
        project_id=project_id,
        run_id=run.run_id,
        call=ToolCall(tool_call_id="tc_glob", name="Glob", arguments={"pattern": "**/*.csv"}),
        assistant_message_id=None,
    )
    assert result.get("ok") is True
    assert "input/deep/data.csv" in result["matches"]
