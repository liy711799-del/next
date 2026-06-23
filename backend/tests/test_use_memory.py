"""
TDD - UseMemory 工具测试

运行：pytest backend/tests/test_use_memory.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.registry import (  # noqa: E402
    assert_system_tools_have_parallel_metadata,
    system_tools,
)
from app.agentbase.tools.runtime import ToolCall, ToolError, tool_runtime  # noqa: E402
from app.context import prompt_modules, skill_index as si  # noqa: E402


def _make_memory_tree(root: Path) -> None:
    mem = root / "atoms" / "memory"
    mem.mkdir(parents=True)
    (mem / "observations.md").write_text(
        "## Fact: 本项目使用 dev shim 登录\n"
        "- Statement: dev 模式任意账号可登录\n"
        "- Evidence: dev_shim.py\n"
        "- Scope: 本地开发\n"
        "- Last Verified: 2026-06-01\n",
        encoding="utf-8",
    )
    (mem / "data-analysis_lessons.md").write_text(
        "## Lesson: CSV 编码探测\n"
        "- Context: 读取客户 CSV\n"
        "- Trigger: 打开文件乱码\n"
        "- Action: 用 chardet 探测后重读\n"
        "- Validation: 表头可读\n"
        "- Reuse Hint: 能耗 CSV 先探测编码\n",
        encoding="utf-8",
    )
    skill_dir = root / "atoms" / "skills" / "demo_skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: data-analysis\ndescription: 数据分析\n---\n\n# SOP\n",
        encoding="utf-8",
    )


def _call_use_memory(tmp_path: Path, **args) -> dict:
    si._CACHE.clear()
    with (
        patch("app.agentbase.tools.runtime.db_store") as mock_db,
        patch("app.agentbase.tools.runtime.workspace_root", return_value=tmp_path),
        patch("app.context.skill_index.workspace_root", return_value=tmp_path),
        patch("app.context.memory_index.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
    ):
        mock_db.get_thread_id.return_value = "thread-001"
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(tool_call_id="tc-um", name="UseMemory", arguments=args),
            assistant_message_id="msg-test",
        )


@pytest.fixture()
def ws(tmp_path: Path):
    _make_memory_tree(tmp_path)
    return tmp_path


def test_schema_use_memory_registered():
    assert_system_tools_have_parallel_metadata()
    tools = system_tools()
    um = next(t for t in tools if (t.get("function") or {}).get("name") == "UseMemory")
    fn = um["function"]
    assert fn.get("x_parallel_safe") is True
    assert fn["parameters"]["required"] == []


def test_list_files_and_titles(ws: Path):
    result = _call_use_memory(ws)
    assert result["ok"] is True
    assert "atoms/memory/observations.md" in result["files"]
    assert "atoms/memory/data-analysis_lessons.md" in result["files"]
    assert any("Fact: 本项目使用 dev shim 登录" in e for e in result["entries"])
    assert any("Lesson: CSV 编码探测" in e for e in result["entries"])
    assert "memory_hint" in result


def test_read_by_path(ws: Path):
    result = _call_use_memory(ws, path="observations.md")
    assert result["ok"] is True
    assert result["path"] == "atoms/memory/observations.md"
    assert "dev shim" in result["content"]
    assert any("Fact:" in e for e in result["entries"])


def test_read_by_skill(ws: Path):
    result = _call_use_memory(ws, skill="data-analysis")
    assert result["ok"] is True
    assert result["path"] == "atoms/memory/data-analysis_lessons.md"
    assert "CSV 编码探测" in result["content"]


def test_skill_missing_returns_candidates(ws: Path):
    result = _call_use_memory(ws, skill="no-such-skill")
    assert result["ok"] is True
    assert result["expected_path"] == "atoms/memory/no-such-skill_lessons.md"
    assert "atoms/memory/observations.md" in result["files"]
    assert "暂无" in result["message"]


def test_path_traversal_blocked(ws: Path):
    with pytest.raises(ToolError) as exc:
        _call_use_memory(ws, path="../etc/passwd")
    assert "invalid_memory_path" in str(exc.value)


def test_query_filters_titles_only(ws: Path):
    result = _call_use_memory(ws, query="CSV")
    assert result["ok"] is True
    assert any("CSV" in t for t in result["matched_titles"])
    assert not any("dev shim" in t for t in result["matched_titles"])


def test_skill_index_shows_memory_titles_not_body(ws: Path):
    si._CACHE.clear()
    with patch.object(si, "workspace_root", return_value=ws):
        idx = si.build_skill_index("p1")
    assert "UseMemory" in idx
    assert "Lesson: CSV 编码探测" in idx
    assert "dev_shim.py" not in idx


def test_memory_protocol_mentions_use_memory():
    proto = prompt_modules.MEMORY_PROTOCOL
    assert "UseMemory" in proto
    assert "WriteMemory" in proto
    assert "Grep/ReadFile" not in proto
