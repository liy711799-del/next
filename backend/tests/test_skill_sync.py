"""Project workspace skill sync from atoms_template (✨ picker / UseSkill)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.settings import settings
from app.workspace import paths as wp


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setattr(settings, "atoms_data_root", str(root))
    monkeypatch.setattr(settings, "project_id", None)
    return root


def _project_skills_dir(data_root: Path, project_id: str) -> Path:
    return (
        data_root
        / "projects"
        / project_id
        / "workspace"
        / "atoms"
        / "skills"
    )


def test_sync_overwrites_stale_presearch_skill(data_root):
    """Stale project SKILL.md without 落盘约定 is refreshed from template."""
    project_id = "sync_stale"
    skills_dir = _project_skills_dir(data_root, project_id)
    stale_skill = skills_dir / "enterprise-industry-presearch" / "SKILL.md"
    stale_skill.parent.mkdir(parents=True)
    stale_skill.write_text("# Old skill\nNo path rules.\n", encoding="utf-8")

    template_skill = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "workspace"
        / "atoms_template"
        / "skills"
        / "enterprise-industry-presearch"
        / "SKILL.md"
    )
    template_text = template_skill.read_text(encoding="utf-8")
    assert "## 落盘约定" in template_text

    wp.ensure_workspace_layout(project_id)

    synced = stale_skill.read_text(encoding="utf-8")
    assert "## 落盘约定" in synced
    assert "products/reports/{company_slug}_presearch_report.md" in synced


def test_sync_removes_legacy_duplicate_presearch_dir(data_root):
    """Legacy underscore skill dir is removed when canonical kebab dir exists."""
    project_id = "sync_legacy"
    skills_dir = _project_skills_dir(data_root, project_id)
    legacy = skills_dir / "enterprise_industry_presearch"
    legacy.mkdir(parents=True)
    (legacy / "SKILL.md").write_text("# legacy\n", encoding="utf-8")

    wp.ensure_workspace_layout(project_id)

    assert not legacy.exists()
    canonical = skills_dir / "enterprise-industry-presearch" / "SKILL.md"
    assert canonical.is_file()
