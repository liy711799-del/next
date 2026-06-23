"""
TDD - Skill 外脑索引 (Tier-0) 测试

覆盖：
  TC-SI-001  扫描 atoms/skills 的 frontmatter name+description
  TC-SI-002  缺 description 用目录名兜底
  TC-SI-003  索引含 atoms/memory 文件指针（排除 README.md）
  TC-SI-004  绝不注入 SKILL.md 正文（守 §10.11）
  TC-SI-005  空 skills 目录返回 ""
  TC-SI-006  轻量缓存命中；改 mtime 后失效

运行：
  pytest backend/tests/test_skill_index.py -v
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import app.context.skill_index as si  # noqa: E402

_TEMPLATE_TRAINING = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "workspace"
    / "atoms_template"
    / "skills"
    / "training"
)


def _make_skill(root: Path, dir_name: str, *, name: str | None, desc: str | None, body: str) -> None:
    sk = root / "atoms" / "skills" / dir_name
    sk.mkdir(parents=True, exist_ok=True)
    fm = ["---"]
    if name is not None:
        fm.append(f"name: {name}")
    if desc is not None:
        fm.append(f"description: {desc}")
    fm.append("---")
    (sk / "SKILL.md").write_text("\n".join(fm) + "\n\n" + body, encoding="utf-8")


@pytest.fixture()
def ws(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(si, "workspace_root", lambda pid: tmp_path)
    si._CACHE.clear()
    return tmp_path


def test_scan_name_and_description(ws: Path):
    _make_skill(ws, "data-analysis", name="data-analysis", desc="工业数据深度分析专家", body="UNIQUE_BODY_MARKER_XYZ 正文内容")
    out = si.build_skill_index("p1")
    assert "data-analysis: 工业数据深度分析专家" in out
    assert "项目外脑索引" in out


def test_missing_description_falls_back_to_dirname(ws: Path):
    # name 缺失 → 用目录名；description 缺失 → 只显示 name
    _make_skill(ws, "diagnosis", name=None, desc=None, body="body")
    out = si.build_skill_index("p1")
    assert "- diagnosis" in out


def test_memory_pointers_listed_excluding_readme(ws: Path):
    _make_skill(ws, "data-analysis", name="data-analysis", desc="d", body="b")
    mem = ws / "atoms" / "memory"
    mem.mkdir(parents=True, exist_ok=True)
    (mem / "observations.md").write_text("## Fact: x", encoding="utf-8")
    (mem / "README.md").write_text("template", encoding="utf-8")
    out = si.build_skill_index("p1")
    assert "atoms/memory/observations.md" in out
    assert "atoms/memory/README.md" not in out


def test_never_injects_skill_body(ws: Path):
    _make_skill(ws, "data-analysis", name="data-analysis", desc="d", body="UNIQUE_BODY_MARKER_XYZ")
    out = si.build_skill_index("p1")
    assert "UNIQUE_BODY_MARKER_XYZ" not in out  # 只放指针，绝不注入正文


def test_empty_skills_returns_empty(ws: Path):
    assert si.build_skill_index("p1") == ""


def test_cache_hit_and_invalidation(ws: Path):
    _make_skill(ws, "data-analysis", name="data-analysis", desc="v1", body="b")
    out1 = si.build_skill_index("p1")
    assert "v1" in out1
    # 不改文件 → 缓存命中（签名一致）
    assert si.build_skill_index("p1") == out1
    # 改文件内容 + bump mtime → 签名变 → 失效重建
    time.sleep(0.01)
    _make_skill(ws, "data-analysis", name="data-analysis", desc="v2", body="b2")
    os.utime(ws / "atoms" / "skills" / "data-analysis" / "SKILL.md", None)
    out2 = si.build_skill_index("p1")
    assert "v2" in out2


@pytest.fixture()
def ws_training(tmp_path: Path, monkeypatch):
    shutil.copytree(_TEMPLATE_TRAINING, tmp_path / "atoms" / "skills" / "training")
    monkeypatch.setattr(si, "workspace_root", lambda _pid: tmp_path)
    si._CACHE.clear()
    return tmp_path


def test_training_index_entry(ws_training: Path):
    out = si.build_skill_index("p1")
    assert "training:" in out or "- training:" in out
    assert "小模型训练" in out or "AutoML" in out


def test_resolve_training_hub(ws_training: Path):
    assert si.resolve_skill_dir("p1", "training") == ws_training / "atoms" / "skills" / "training"


def test_resolve_nested_auto_ml_orchestrator(ws_training: Path):
    expected = ws_training / "atoms" / "skills" / "training" / "auto-ml-orchestrator"
    assert si.resolve_skill_dir("p1", "auto-ml-orchestrator") == expected


def test_resolve_nested_data_understanding(ws_training: Path):
    expected = ws_training / "atoms" / "skills" / "training" / "01-data-understanding"
    assert si.resolve_skill_dir("p1", "data-understanding") == expected


def test_list_skill_names_includes_nested_training(ws_training: Path):
    names = si.list_skill_names("p1")
    assert "training" in names
    assert "auto-ml-orchestrator" in names
    assert "data-understanding" in names
