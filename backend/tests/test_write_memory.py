"""
TDD - WriteMemory 工具测试

运行：pytest backend/tests/test_write_memory.py -v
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


def _lesson_fields(**overrides) -> dict:
    base = {
        "Context": "能耗分析",
        "Trigger": "稳态窗口难识别",
        "Action": "先画功率时序再分段",
        "Validation": "稳态段 R²>0.95",
        "Reuse Hint": "铝熔铸能耗 CSV 先做稳态检测",
    }
    base.update(overrides)
    return base


def _fact_fields(**overrides) -> dict:
    base = {
        "Statement": "A 产线称作北线",
        "Evidence": "用户口头确认",
        "Scope": "本项目铝熔铸",
        "Last Verified": "2026-06-05",
    }
    base.update(overrides)
    return base


def _call_write_memory(tmp_path: Path, **args) -> dict:
    with (
        patch("app.agentbase.tools.runtime.db_store") as mock_db,
        patch("app.agentbase.tools.runtime.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
    ):
        mock_db.get_thread_id.return_value = "thread-001"
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(tool_call_id="tc-wm", name="WriteMemory", arguments=args),
            assistant_message_id="msg-test",
        )


@pytest.fixture()
def ws(tmp_path: Path):
    (tmp_path / "atoms" / "memory").mkdir(parents=True)
    return tmp_path


def test_schema_write_memory_registered():
    assert_system_tools_have_parallel_metadata()
    tools = system_tools()
    wm = next(t for t in tools if (t.get("function") or {}).get("name") == "WriteMemory")
    fn = wm["function"]
    assert fn.get("x_parallel_safe") is False
    assert set(fn["parameters"]["required"]) == {"kind", "target", "title", "fields"}


def test_write_lesson_creates_file(ws: Path):
    result = _call_write_memory(
        ws,
        kind="lesson",
        target="data-analysis_lessons.md",
        title="稳态窗口识别",
        fields=_lesson_fields(),
        source="UpdatePlan step-2",
    )
    assert result["ok"] is True
    assert result["duplicate"] is False
    assert result["path"] == "atoms/memory/data-analysis_lessons.md"
    content = (ws / "atoms" / "memory" / "data-analysis_lessons.md").read_text(encoding="utf-8")
    assert "## Lesson: 稳态窗口识别" in content
    assert "- Trigger: 稳态窗口难识别" in content
    assert "- Source: UpdatePlan step-2" in content
    assert "promote_hint" in result


def test_write_fact_to_observations(ws: Path):
    result = _call_write_memory(
        ws,
        kind="fact",
        target="observations.md",
        title="北线别名",
        fields=_fact_fields(),
    )
    assert result["ok"] is True
    content = (ws / "atoms" / "memory" / "observations.md").read_text(encoding="utf-8")
    assert "## Fact: 北线别名" in content
    assert "- Statement: A 产线称作北线" in content
    assert "promote_hint" not in result


def test_duplicate_title_not_appended(ws: Path):
    args = dict(
        kind="lesson",
        target="data-analysis_lessons.md",
        title="稳态窗口识别",
        fields=_lesson_fields(),
    )
    first = _call_write_memory(ws, **args)
    second = _call_write_memory(ws, **args)
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    content = (ws / "atoms" / "memory" / "data-analysis_lessons.md").read_text(encoding="utf-8")
    assert content.count("## Lesson: 稳态窗口识别") == 1


def test_missing_lesson_fields_raises(ws: Path):
    fields = _lesson_fields()
    del fields["Trigger"]
    with pytest.raises(ToolError) as exc:
        _call_write_memory(
            ws,
            kind="lesson",
            target="data-analysis_lessons.md",
            title="缺字段",
            fields=fields,
        )
    assert "missing_lesson_fields" in str(exc.value)


def test_invalid_target_path_traversal(ws: Path):
    with pytest.raises(ToolError) as exc:
        _call_write_memory(
            ws,
            kind="fact",
            target="../observations.md",
            title="坏路径",
            fields=_fact_fields(),
        )
    assert "invalid_memory_target" in str(exc.value)
