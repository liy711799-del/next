from __future__ import annotations

import asyncio
from unittest.mock import patch

from app.agentbase.tools.skill_loader import SkillLoadError
from app.orchestration.agent_adapter import run_phase_agent
from app.orchestration.nodes import _phase_instruction


def _run(coro):
    return asyncio.run(coro)


def test_phase_agent_injects_fixed_skill_sop_before_model_execution():
    captured: list[dict[str, str | None]] = []

    async def fake_drive_turn(*, project_id, run_id, thread_id, text, display_text=None):
        captured.append({"text": text, "display_text": display_text})

    payload = {
        "ok": True,
        "tool_name": "UseSkill",
        "skill": "deep-analysis",
        "content": "---\nname: deep-analysis\n---\n数据深层统计分析专家",
        "resources": ["workflows/01-advanced-correlation-analysis.md"],
    }
    with (
        patch(
            "app.orchestration.agent_adapter._load_phase_skill",
            return_value=payload,
            create=True,
        ),
        patch("app.orchestration.agent_adapter._drive_turn", side_effect=fake_drive_turn),
        patch("app.orchestration.agent_adapter._has_active_plan", return_value=False),
        patch("app.orchestration.agent_adapter._has_unconfirmed_active_plan", return_value=False),
        patch("app.orchestration.agent_adapter._pending_approvals", return_value=[]),
    ):
        result = _run(
            run_phase_agent(
                project_id="p1",
                run_id="r1",
                thread_id="t1",
                phase="phase2_deep",
                skill="deep-analysis",
                instruction="执行深层分析",
                state={"current_layer": 1, "artifact_paths": {}},
                auto_confirm=True,
            )
        )

    assert result.ok is True
    assert len(captured) == 1
    assert "固定 Skill: deep-analysis" in str(captured[0]["text"])
    assert "数据深层统计分析专家" in str(captured[0]["text"])
    assert "workflows/01-advanced-correlation-analysis.md" in str(captured[0]["text"])
    assert "UseSkill('deep-analysis')" not in str(captured[0]["text"])
    assert captured[0]["display_text"] == "执行深层分析"


def test_phase_agent_fails_before_model_when_fixed_skill_cannot_load():
    with (
        patch(
            "app.orchestration.agent_adapter._load_phase_skill",
            side_effect=SkillLoadError("skill_not_found:deep-analysis"),
            create=True,
        ),
        patch("app.orchestration.agent_adapter._drive_turn") as drive_turn,
    ):
        result = _run(
            run_phase_agent(
                project_id="p1",
                run_id="r1",
                thread_id="t1",
                phase="phase2_deep",
                skill="deep-analysis",
                instruction="执行深层分析",
                state={},
                auto_confirm=True,
            )
        )

    assert result.ok is False
    assert result.error == "phase_skill_load_failed:phase2_deep:deep-analysis:skill_not_found:deep-analysis"
    drive_turn.assert_not_called()


def test_phase_instruction_no_longer_asks_model_to_route_skill():
    text = _phase_instruction("phase2_deep", "", {"current_layer": 1})

    assert "执行 深层数据分析（Phase 2）" in text
    assert "UseSkill" not in text
