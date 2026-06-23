"""
P0 Skill 阵列升级回归测试。

运行：pytest backend/tests/test_skill_index_p0_upgrade.py -v
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import app.context.skill_index as si  # noqa: E402

_TEMPLATE_SKILLS = _BACKEND_ROOT / "app" / "workspace" / "atoms_template" / "skills"

# P0 目标：23 个顶层 Skill 目录（含 training 入口、chart-diagram-qa 与 developing-launchpad-workflow-package）
EXPECTED_SKILL_DIRS = {
    "chart-diagram-qa",
    "research-playbook",
    "scientific-brainstorming",
    "scientific-critical-thinking",
    "hypothesis-generation",
    "exploratory-data-analysis",
    "statistical-analysis",
    "what-if-oracle",
    "literature-review",
    "paper-lookup",
    "citation-management",
    "enterprise-industry-presearch",
    "industrial-process-presearch",
    "diagnosis",
    "data-analysis",
    "manufacturing-data-qa-analysis",
    "process-understanding-extraction",
    "guide-generation",
    "industrial-modeling",
    "schema-extraction",
    "register-workflow",
    "developing-launchpad-workflow-package",
    "training",
}

# Skills without 三段式「适用」in frontmatter (legacy single-line description).
_LEGACY_DESCRIPTION_SKILL_DIRS = frozenset({"developing-launchpad-workflow-package"})

NEW_P0_NAMES = {
    "research-playbook",
    "scientific-brainstorming",
    "scientific-critical-thinking",
    "hypothesis-generation",
    "exploratory-data-analysis",
    "statistical-analysis",
    "what-if-oracle",
    "literature-review",
    "paper-lookup",
    "citation-management",
}


@pytest.fixture()
def ws_from_template(tmp_path: Path, monkeypatch):
    """将 atoms_template/skills 复制到临时 workspace。"""
    dst = tmp_path / "atoms" / "skills"
    dst.mkdir(parents=True)
    for d in _TEMPLATE_SKILLS.iterdir():
        if d.is_dir() and (d / "SKILL.md").is_file():
            shutil.copytree(d, dst / d.name)
    monkeypatch.setattr(si, "workspace_root", lambda _pid: tmp_path)
    si._CACHE.clear()
    return tmp_path


def test_template_has_expected_top_level_skills():
    found = {p.parent.name for p in _TEMPLATE_SKILLS.glob("*/SKILL.md")}
    assert found == EXPECTED_SKILL_DIRS
    assert len(found) == 23


def test_all_skills_have_description_block(ws_from_template):
    skills_dir = ws_from_template / "atoms" / "skills"
    for md in skills_dir.glob("*/SKILL.md"):
        text = md.read_text(encoding="utf-8")
        assert text.startswith("---"), f"{md.parent.name} missing frontmatter"
        assert "description:" in text[:800], f"{md.parent.name} missing description"
        if md.parent.name in _LEGACY_DESCRIPTION_SKILL_DIRS:
            continue
        assert "适用" in text[:1200] or "适用：" in text[:1200], (
            f"{md.parent.name} description should mention 适用"
        )


def test_index_lists_all_skills(ws_from_template):
    out = si.build_skill_index("p0_proj")
    assert "项目外脑索引" in out
    for name in NEW_P0_NAMES:
        assert name in out, f"missing index entry for {name}"
    assert "research-playbook" in out
    assert "编排" in out
    assert "training" in out
    assert "小模型训练" in out or "AutoML" in out
    assert "chart-diagram-qa" in out, "missing index entry for chart-diagram-qa"
    assert "图表" in out or "视觉验收" in out or "Chart QA" in out


def test_index_never_leaks_body(ws_from_template):
    skills_dir = ws_from_template / "atoms" / "skills"
    for md in skills_dir.glob("*/SKILL.md"):
        body_marker = f"UNIQUE_MARKER_{md.parent.name}"
        # 模板正文不应出现在索引；此处验证索引不含典型正文标题
        text = md.read_text(encoding="utf-8")
        if "## 决策树" in text:
            assert "## 决策树" not in si.build_skill_index("p0_proj")


def test_research_playbook_routing_table(ws_from_template):
    playbook = ws_from_template / "atoms" / "skills" / "research-playbook" / "SKILL.md"
    content = playbook.read_text(encoding="utf-8")
    assert "scientific-brainstorming" in content
    assert "enterprise-industry-presearch" in content
    assert "exploratory-data-analysis" in content


def test_ensure_workspace_layout_seeds_new_skills(tmp_path, monkeypatch):
    """TC-SK-01：新项目 seed 后应包含全部 template skills。"""
    from app.settings import settings
    from app.workspace import paths as wp

    data_root = tmp_path / "data"
    monkeypatch.setattr(settings, "atoms_data_root", str(data_root))
    monkeypatch.setattr(settings, "project_id", None)
    wp.ensure_workspace_layout("test_seed_proj")
    proj_skills = (
        data_root / "projects" / "test_seed_proj" / "workspace" / "atoms" / "skills"
    )
    seeded = {p.parent.name for p in proj_skills.glob("*/SKILL.md")}
    assert EXPECTED_SKILL_DIRS.issubset(seeded)


def test_assemble_context_includes_playbook_in_index(ws_from_template, monkeypatch):
    """TC-SK-02：assemble_context system 含 research-playbook 索引。"""
    from unittest.mock import patch

    from app.context.assembler import assemble_context

    monkeypatch.setattr(si, "workspace_root", lambda _pid: ws_from_template)
    si._CACHE.clear()

    with patch("app.context.assembler.workspace_root", lambda _pid: ws_from_template), patch(
        "app.context.assembler.db_store"
    ) as mock_store:
        mock_store.get_run.return_value = {}
        mock_store.get_latest_conversation_summary.return_value = None
        mock_store.list_turns_with_parts.return_value = [
            {"id": "u1", "role": "user", "parts": [{"type": "text", "content_text": "预研"}]},
        ]
        ctx = assemble_context(
            project_id="p0",
            run_id="r0",
            user_text="",
            thread_id="t0",
            user_message_id="u1",
        )
    system = ctx.messages[0]["content"]
    assert "research-playbook" in system
    assert "scientific-brainstorming" in system


def test_assemble_context_includes_training_in_index(ws_from_template, monkeypatch):
    """TC-SK-03：assemble_context system 含 training 外脑索引。"""
    from unittest.mock import patch

    from app.context.assembler import assemble_context

    monkeypatch.setattr(si, "workspace_root", lambda _pid: ws_from_template)
    si._CACHE.clear()

    with patch("app.context.assembler.workspace_root", lambda _pid: ws_from_template), patch(
        "app.context.assembler.db_store"
    ) as mock_store:
        mock_store.get_run.return_value = {}
        mock_store.get_latest_conversation_summary.return_value = None
        mock_store.list_turns_with_parts.return_value = [
            {"id": "u1", "role": "user", "parts": [{"type": "text", "content_text": "训练模型"}]},
        ]
        ctx = assemble_context(
            project_id="p0",
            run_id="r0",
            user_text="",
            thread_id="t0",
            user_message_id="u1",
        )
    system = ctx.messages[0]["content"]
    assert "training" in system
    assert "小模型训练" in system or "AutoML" in system
