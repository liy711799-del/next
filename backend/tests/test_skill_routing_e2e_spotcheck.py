"""
E2E 抽检（结构化，不依赖 LLM）：验证模糊调研与数据验证路径的 description 路由关键词。

运行：pytest backend/tests/test_skill_routing_e2e_spotcheck.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import app.context.skill_index as si  # noqa: E402

_TEMPLATE_SKILLS = _BACKEND_ROOT / "app" / "workspace" / "atoms_template" / "skills"


def _read_description(skill_dir: str) -> str:
    md = _TEMPLATE_SKILLS / skill_dir / "SKILL.md"
    text = md.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    block = text[3:end] if end != -1 else text[3:]
    for line in block.splitlines():
        if line.startswith("description:"):
            # 多行 description 简化：取 frontmatter 块内全部
            return block
    return ""


def test_spotcheck_fuzzy_research_routing_keywords():
    """模糊调研：playbook / brainstorming / enterprise 应在索引中可区分。"""
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        dst = root / "atoms" / "skills"
        for d in ("research-playbook", "scientific-brainstorming", "enterprise-industry-presearch"):
            shutil.copytree(_TEMPLATE_SKILLS / d, dst / d)
        si._CACHE.clear()
        # 仅测三 skill 子集
        from unittest.mock import patch

        with patch.object(si, "workspace_root", return_value=root):
            # 手动 render 等价验证
            idx = si.build_skill_index("x")
        assert "research-playbook" in idx
        assert "编排" in _read_description("research-playbook")
        assert "发散" in _read_description("scientific-brainstorming") or "早期" in _read_description(
            "scientific-brainstorming"
        )
        assert "售前" in _read_description("enterprise-industry-presearch") or "企业" in _read_description(
            "enterprise-industry-presearch"
        )


def test_spotcheck_data_validation_routing_keywords():
    """有数据验证：EDA → statistical-analysis / data-analysis 边界清晰。"""
    eda = _read_description("exploratory-data-analysis")
    stats = _read_description("statistical-analysis")
    analyze = _read_description("data-analysis")
    assert "首触" in eda or "初探" in eda
    assert "statistical-analysis" in eda or "data-analysis" in eda
    assert "exploratory-data-analysis" in stats or "首触" in stats
    assert "exploratory-data-analysis" in analyze
