"""
TDD - UseSkill 工具测试

运行：pytest backend/tests/test_use_skill.py -v
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

_TEMPLATE_TRAINING = (
    _BACKEND_ROOT / "app" / "workspace" / "atoms_template" / "skills" / "training"
)

from app.agentbase.tools.registry import (  # noqa: E402
    assert_system_tools_have_parallel_metadata,
    system_tools,
)
from app.agentbase.tools.skill_loader import load_skill_payload  # noqa: E402
from app.agentbase.tools.runtime import ToolCall, ToolError, tool_runtime  # noqa: E402
from app.context import prompt_modules, skill_index as si  # noqa: E402


def _make_skill_tree(root: Path) -> Path:
    skill_dir = root / "atoms" / "skills" / "demo_skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo-analysis\n"
        "description: 演示技能\n"
        "---\n\n"
        "# Demo SOP\n"
        "Follow these steps.\n",
        encoding="utf-8",
    )
    (skill_dir / "workflows").mkdir()
    (skill_dir / "workflows" / "01-start.md").write_text("Step one workflow.", encoding="utf-8")
    (skill_dir / "checklists").mkdir()
    (skill_dir / "checklists" / "handoff.md").write_text("- [ ] item A", encoding="utf-8")
    (skill_dir / "references").mkdir()
    (skill_dir / "references" / "guide.md").write_text("Reference text.", encoding="utf-8")
    return skill_dir


def _call_use_skill(tmp_path: Path, **args) -> dict:
    si._CACHE.clear()
    with (
        patch("app.agentbase.tools.runtime.db_store") as mock_db,
        patch("app.context.skill_index.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
    ):
        mock_db.get_thread_id.return_value = "thread-001"
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(tool_call_id="tc-us", name="UseSkill", arguments=args),
            assistant_message_id="msg-test",
        )


@pytest.fixture()
def ws(tmp_path: Path):
    _make_skill_tree(tmp_path)
    return tmp_path


@pytest.fixture()
def ws_training(tmp_path: Path):
    shutil.copytree(_TEMPLATE_TRAINING, tmp_path / "atoms" / "skills" / "training")
    return tmp_path


def test_schema_use_skill_registered():
    assert_system_tools_have_parallel_metadata()
    tools = system_tools()
    us = next(t for t in tools if (t.get("function") or {}).get("name") == "UseSkill")
    fn = us["function"]
    assert fn.get("x_parallel_safe") is True
    assert fn["parameters"]["required"] == ["name"]


def test_load_by_frontmatter_name(ws: Path):
    result = _call_use_skill(ws, name="demo-analysis")
    assert result["ok"] is True
    assert result["skill"] == "demo-analysis"
    assert "Demo SOP" in result["content"]
    assert "workflows/01-start.md" in result["resources"]
    assert "checklists/handoff.md" in result["resources"]
    assert "references/guide.md" in result["resources"]
    assert "CreatePlan" in result["plan_hint"]
    assert result["plan_trigger"]["required"] is True
    assert result["plan_trigger"]["next_tool"] == "CreatePlan"
    assert "Skill SOP" in result["plan_trigger"]["instruction"]


def test_load_by_directory_name_fallback(ws: Path):
    result = _call_use_skill(ws, name="demo_skill")
    assert result["ok"] is True
    assert result["skill"] == "demo-analysis"
    assert "Demo SOP" in result["content"]


def test_load_resource(ws: Path):
    result = _call_use_skill(ws, name="demo-analysis", resource="checklists/handoff.md")
    assert result["ok"] is True
    assert result["resource"] == "checklists/handoff.md"
    assert "item A" in result["content"]
    assert "plan_hint" not in result


def test_resource_path_traversal_blocked(ws: Path):
    with pytest.raises(ToolError) as exc:
        _call_use_skill(ws, name="demo-analysis", resource="../../etc/passwd")
    assert "path_traversal" in str(exc.value) or "resource_not_found" in str(exc.value)


def test_unknown_skill_raises(ws: Path):
    with pytest.raises(ToolError) as exc:
        _call_use_skill(ws, name="no-such-skill")
    assert "skill_not_found" in str(exc.value)
    assert "demo-analysis" in str(exc.value)


def test_skill_index_hint_mentions_use_skill(ws: Path):
    si._CACHE.clear()
    with patch.object(si, "workspace_root", return_value=ws):
        idx = si.build_skill_index("p1")
    assert "UseSkill" in idx
    assert "开工前必须先扫本索引" in idx
    assert "明确无关才跳过" in idx
    assert "plan_trigger" in idx
    assert "触发 CreatePlan" in idx


def test_plan_protocol_routes_to_use_skill():
    proto = prompt_modules.PLAN_PROTOCOL
    assert "UseSkill" in proto
    assert "不要用 `ReadFile` 读 `atoms/skills/`" in proto
    assert "不受静态知识锁限制" in proto
    assert "主动匹配" in proto
    assert "不能忽略明显相关的 Skill" in proto
    assert "Plan 门禁" in proto
    assert "plan_trigger" in proto
    assert "极小任务可跳过" in proto


def test_create_plan_schema_mentions_skill_gate():
    tools = system_tools()
    cp = next(t for t in tools if (t.get("function") or {}).get("name") == "CreatePlan")
    desc = cp["function"]["description"]
    assert "plan_trigger" in desc
    assert "UseSkill" in desc
    assert "反粗粒度" in desc
    assert "5–12 步" in desc
    steps_desc = cp["function"]["parameters"]["properties"]["steps"]["description"]
    assert "偏细不偏粗" in steps_desc


def test_runner_injects_plan_trigger_hint():
    runner_src = (_BACKEND_ROOT / "app" / "agentbase" / "runner.py").read_text(encoding="utf-8")
    assert "PLAN_TRIGGER_HINT" in runner_src
    assert "plan_trigger" in runner_src
    assert "pending_tool_system_hints" in runner_src


def test_training_in_skill_index(ws_training: Path):
    si._CACHE.clear()
    with patch.object(si, "workspace_root", return_value=ws_training):
        idx = si.build_skill_index("p1")
    assert "training:" in idx or "- training:" in idx
    assert "AutoML" in idx or "小模型训练" in idx
    assert "auto-ml-orchestrator" not in idx.split("</skills>")[0]


def test_use_skill_training_hub(ws_training: Path):
    result = _call_use_skill(ws_training, name="training")
    assert result["ok"] is True
    assert result["skill"] == "training"
    assert "Training Hub" in result["content"] or "小模型训练" in result["content"]


def test_use_skill_auto_ml_orchestrator_nested(ws_training: Path):
    result = _call_use_skill(ws_training, name="auto-ml-orchestrator")
    assert result["ok"] is True
    assert result["skill"] == "auto-ml-orchestrator"
    assert "Auto ML Orchestrator" in result["content"]


def test_use_skill_data_understanding_nested(ws_training: Path):
    result = _call_use_skill(ws_training, name="data-understanding")
    assert result["ok"] is True
    assert result["skill"] == "data-understanding"
    assert "数据理解" in result["content"] or "data" in result["content"].lower()


def test_shared_loader_loads_nested_phase_skill(ws_training: Path):
    with patch.object(si, "workspace_root", return_value=ws_training):
        result = load_skill_payload(project_id="p1", name="deep-analysis")

    assert result["ok"] is True
    assert result["skill"] == "deep-analysis"
    assert "数据深层统计分析专家" in result["content"]
    assert "workflows/01-advanced-correlation-analysis.md" in result["resources"]


def test_shared_loader_loads_only_requested_phase_resource(ws_training: Path):
    with patch.object(si, "workspace_root", return_value=ws_training):
        result = load_skill_payload(
            project_id="p1",
            name="deep-analysis",
            resource="workflows/01-advanced-correlation-analysis.md",
        )

    assert result["ok"] is True
    assert result["skill"] == "deep-analysis"
    assert result["resource"] == "workflows/01-advanced-correlation-analysis.md"
    assert "content" in result
    assert "resources" not in result


def test_internal_use_skill_execution_has_no_tool_stream_side_effect(ws_training: Path):
    with (
        patch.object(si, "workspace_root", return_value=ws_training),
        patch("app.agentbase.tools.runtime.emit_tool_stream") as emit_stream,
    ):
        result = tool_runtime.execute_use_skill_internal(
            project_id="p1",
            name="deep-analysis",
        )

    assert result["skill"] == "deep-analysis"
    emit_stream.assert_not_called()


def test_list_skill_names_includes_nested_training(ws_training: Path):
    with patch.object(si, "workspace_root", return_value=ws_training):
        names = si.list_skill_names("p1")
    assert "training" in names
    assert "auto-ml-orchestrator" in names
    assert "data-understanding" in names
