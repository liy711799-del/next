"""
Static audit: skill template write paths must not use forbidden workspace prefixes.

Forbidden write prefixes (see runtime._WRITE_ALLOWED_PREFIXES):
  output/, sources/, figures/, package/ (bare roots)

Run:
  pytest backend/tests/test_skill_write_paths.py -v
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

_SKILLS_ROOT = Path(__file__).resolve().parents[1] / "app" / "workspace" / "atoms_template" / "skills"
_SCAN_SUFFIXES = {".md", ".tpl"}

# Path-like tokens inside backticks that must not appear as write targets.
_FORBIDDEN_PATH_FRAGMENTS = (
    "output/experiments/",
    "output/best_model.pkl",
    "output/feature_pipeline.pkl",
)

# Legacy duplicate skill dirs (hyphen versions are canonical).
_REMOVED_SKILL_DIRS = (
    "enterprise_industry_presearch",
    "industrial_process_presearch",
)

_TRAINING_PHASE_SKILLS = (
    "01-data-understanding",
    "02-deep-analysis",
    "03-feature-engineering",
    "04-model-selection",
    "05-experiment-planning",
    "06-training-code-gen",
    "07-evaluation-code-gen",
)

_BACKTICK_PATH = re.compile(r"`([^`\n]+)`")


def _iter_skill_text_files():
    for path in _SKILLS_ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix in _SCAN_SUFFIXES or path.name.endswith((".py.tpl", ".json.tpl")):
            yield path


@pytest.mark.parametrize("dirname", _REMOVED_SKILL_DIRS)
def test_legacy_presearch_dirs_removed(dirname: str):
    assert not (_SKILLS_ROOT / dirname).exists(), f"legacy skill dir still exists: {dirname}"


def test_training_skills_no_forbidden_output_paths():
    training = _SKILLS_ROOT / "training"
    violations: list[str] = []
    for path in training.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix not in _SCAN_SUFFIXES and not path.name.endswith((".py.tpl", ".json.tpl")):
            continue
        text = path.read_text(encoding="utf-8")
        for frag in _FORBIDDEN_PATH_FRAGMENTS:
            if frag in text:
                violations.append(f"{path.relative_to(_SKILLS_ROOT)}: contains {frag!r}")
    assert not violations, "Forbidden paths in training skills:\n" + "\n".join(violations)


def test_citation_management_audit_path_is_whitelisted():
    skill = _SKILLS_ROOT / "citation-management" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "lab/knowledge/citation_audit.md" in text
    assert "`citation_audit.md`" not in text


def test_register_workflow_has_register_workflow_doc():
    wf = _SKILLS_ROOT / "register-workflow" / "workflows" / "01-register-workflow.md"
    assert wf.is_file(), "missing register-workflow workflow doc"


def test_data_analysis_uses_tag_entity_map_not_topology_entity_map():
    """data-analysis Tag map must not collide with process-understanding topology entity_map.json."""
    da_skill = _SKILLS_ROOT / "data-analysis" / "SKILL.md"
    text = da_skill.read_text(encoding="utf-8")
    assert "tag_entity_map.json" in text
    assert "products/extracted/entity_map.json" not in text

    proc = _SKILLS_ROOT / "process-understanding-extraction" / "SKILL.md"
    proc_text = proc.read_text(encoding="utf-8")
    assert "products/extracted/entity_map.json" in proc_text
    assert "topology-only" in proc_text or "拓扑" in proc_text


_BARE_FIGURES_GLOB = re.compile(r"(?<![\w/])figures/\*\.png")


def test_experiment_plan_templates_no_bare_figures_glob():
    for name in ("experiment_plan.md.tpl", "experiment_plan.json.tpl"):
        path = _SKILLS_ROOT / "training" / "05-experiment-planning" / "templates" / name
        text = path.read_text(encoding="utf-8")
        assert not _BARE_FIGURES_GLOB.search(text), f"{name} still has bare figures/*.png"
        assert "lab/experiments/{exp_id}/eval/figures/" in text


def test_model_deliverables_documents_experiment_log_copy_rule():
    skill = _SKILLS_ROOT / "training" / "09-model-deliverables" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "lab/experiments/experiment_log.csv" in text
    assert "products/experiments/experiment_log.csv" in text
    assert "复制" in text

    assembly = _SKILLS_ROOT / "training" / "09-model-deliverables" / "workflows" / "04-deliverables-assembly.md"
    asm_text = assembly.read_text(encoding="utf-8")
    assert "products/experiments/experiment_log.csv" in asm_text
    assert "复制" in asm_text


def test_training_phases_01_to_07_have_write_path_section():
    missing = []
    for dirname in _TRAINING_PHASE_SKILLS:
        skill_md = _SKILLS_ROOT / "training" / dirname / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        if "落盘约定" not in text:
            missing.append(dirname)
    assert not missing, f"training skills missing 落盘约定: {missing}"


def test_no_lab_data_raw_in_orchestrator_readiness():
    path = _SKILLS_ROOT / "training" / "auto-ml-orchestrator" / "references" / "readiness_check.md"
    text = path.read_text(encoding="utf-8")
    assert "lab/data/raw" not in text
    assert "input/raw/" in text


def test_manufacturing_skill_documents_lab_diagrams_for_figures():
    skill = _SKILLS_ROOT / "manufacturing-data-qa-analysis" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "lab/diagrams/" in text
    assert "workflow06_figures.md" in text


_PRESEARCH_SKILL_DIRS = (
    "enterprise-industry-presearch",
    "industrial-process-presearch",
)

_MISLEADING_DIAGRAMS_REF = re.compile(r"(?<!\.\./)\.\./diagrams/")


def _has_misleading_diagrams_example(text: str) -> bool:
    """Flag ../diagrams/ used as a path example, not in 禁止/勿用 prohibition lines."""
    for line in text.splitlines():
        if not _MISLEADING_DIAGRAMS_REF.search(line):
            continue
        if "禁止" in line or "勿用" in line or "未使用" in line or "误导" in line:
            continue
        return True
    return False


def test_presearch_skills_have_luopan_section():
    missing: list[str] = []
    for dirname in _PRESEARCH_SKILL_DIRS:
        skill_md = _SKILLS_ROOT / dirname / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8")
        if "落盘约定" not in text:
            missing.append(f"{dirname}: missing 落盘约定")
            continue
        if "禁止" not in text or "子目录" not in text:
            missing.append(f"{dirname}: missing 禁止子目录 wording")
    assert not missing, "\n".join(missing)


def test_presearch_skills_no_misleading_diagrams_example():
    violations: list[str] = []
    for dirname in _PRESEARCH_SKILL_DIRS:
        skill_dir = _SKILLS_ROOT / dirname
        for path in skill_dir.rglob("*"):
            if not path.is_file() or path.suffix != ".md":
                continue
            text = path.read_text(encoding="utf-8")
            if _has_misleading_diagrams_example(text):
                violations.append(str(path.relative_to(_SKILLS_ROOT)))
    assert not violations, "Misleading ../diagrams/ refs in:\n" + "\n".join(violations)


def test_no_bare_figures_glob_in_training_templates():
    violations: list[str] = []
    for path in (_SKILLS_ROOT / "training").rglob("*"):
        if not path.is_file():
            continue
        if path.suffix not in _SCAN_SUFFIXES and not path.name.endswith(".json.tpl"):
            continue
        text = path.read_text(encoding="utf-8")
        # Allow lab/experiments/.../figures/ but not bare figures/*.png at workspace root
        if _BARE_FIGURES_GLOB.search(text):
            violations.append(str(path.relative_to(_SKILLS_ROOT)))
    assert not violations, "Bare figures/*.png in:\n" + "\n".join(violations)
