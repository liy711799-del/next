from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import logging

from ..db.router import project_paths

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class WorkspacePaths:
    project_id: str
    project_root: Path
    workspace_root: Path


def workspace_paths(project_id: str) -> WorkspacePaths:
    """
    Workspace routing (Phase 1):
    - physical root: ${ATOMS_DATA_ROOT}/projects/{project_id}/workspace
    - agent sees this as "/" (Path Jail root)
    """
    pp = project_paths(project_id)
    ws_root = pp.project_root / "workspace"
    return WorkspacePaths(project_id=project_id, project_root=pp.project_root, workspace_root=ws_root)


def workspace_root(project_id: str) -> Path:
    return workspace_paths(project_id).workspace_root


def prefect_workspace_root(project_id: str) -> Path:
    """LaunchPad workflow 输出目录（``{project_root}/prefect_workspace``）。"""
    return workspace_paths(project_id).project_root / "prefect_workspace"


_ATOMS_TEMPLATE_DIR = Path(__file__).resolve().parent / "atoms_template"
_WORKSPACE_TEMPLATE_DIR = Path(__file__).resolve().parent / "workspace_template"

# Legacy skill dirs superseded by kebab-case canonical names in atoms_template/skills/.
_LEGACY_SKILL_DIRS_TO_REMOVE = (
    "enterprise_industry_presearch",
    "industrial_process_presearch",
)

_LEGACY_SKILL_DIR_CANONICAL = {
    "enterprise_industry_presearch": "enterprise-industry-presearch",
    "industrial_process_presearch": "industrial-process-presearch",
}


def _sync_template_skills(*, atoms_dir: Path) -> None:
    """
    Mirror repo atoms_template/skills into project workspace (system-managed SOP).
    Frontend ✨ picker and UseSkill both read project workspace — not atoms_template directly.
    """
    src_skills = _ATOMS_TEMPLATE_DIR / "skills"
    dst_skills = atoms_dir / "skills"
    if not src_skills.is_dir():
        return
    dst_skills.mkdir(parents=True, exist_ok=True)

    for src in src_skills.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(src_skills)
        dst = dst_skills / rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        except Exception as e:
            logger.warning("skill_sync_failed project_skills=%s err=%s", rel, e)

    for legacy, canonical in _LEGACY_SKILL_DIR_CANONICAL.items():
        legacy_dir = dst_skills / legacy
        canonical_dir = dst_skills / canonical
        if legacy_dir.is_dir() and canonical_dir.is_dir():
            try:
                shutil.rmtree(legacy_dir)
                logger.info("Removed legacy skill dir %s (canonical %s exists)", legacy, canonical)
            except Exception as e:
                logger.warning("legacy_skill_dir_remove_failed dir=%s err=%s", legacy, e)


def _seed_workspace_helpers(*, workspace_root: Path) -> None:
    """
    Seed workspace-root helpers (lab/scripts/*), not under atoms/.
    Only fills missing files — does not overwrite user edits.
    """
    src = _WORKSPACE_TEMPLATE_DIR / "lab" / "scripts" / "matplotlib_cjk.py"
    if not src.is_file():
        return
    dst = workspace_root / "lab" / "scripts" / "matplotlib_cjk.py"
    if dst.exists():
        return
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    except Exception as e:
        logger.warning("workspace_helper_seed_failed helper=matplotlib_cjk err=%s", e)


def _seed_atoms_dir(*, workspace_root: Path, atoms_dir: Path) -> None:
    """
    Seed project workspace from system template (repo-shipped).
    - workspace/ATOMS.md (Project Constitution)
    - workspace/atoms/* (Skills, Hooks, etc.)
    - Only fills missing files/dirs.
    """
    src_root = _ATOMS_TEMPLATE_DIR
    if not src_root.exists() or not src_root.is_dir():
        return

    # 1. Seed root ATOMS.md if missing
    template_atoms_md = src_root / "ATOMS.md"
    template_atoms_md_lower = src_root / "atoms.md"
    dst_atoms_md = workspace_root / "ATOMS.md"
    
    src_md = None
    if template_atoms_md.exists():
        src_md = template_atoms_md
    elif template_atoms_md_lower.exists():
        src_md = template_atoms_md_lower

    if src_md and not dst_atoms_md.exists():
        try:
            shutil.copy2(src_md, dst_atoms_md)
        except Exception:
            pass

    # 2. Seed atoms/ directory (excluding root-level files like ATOMS.md if they were accidentally in template)
    for src in src_root.rglob("*"):
        if src.name in ("ATOMS.md", "atoms.md") and src.parent == src_root:
            continue
        
        rel = src.relative_to(src_root)
        dst = atoms_dir / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        # file
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src, dst)
        except Exception:
            pass


def ensure_workspace_layout(project_id: str) -> WorkspacePaths:
    """
    Create standard workspace skeleton if missing.
    This is idempotent and safe to call multiple times.
    Phase 2: Transition from .atoms/ to atoms/ and ATOMS.md
    """
    ws = workspace_paths(project_id)
    root = ws.workspace_root
    root.mkdir(parents=True, exist_ok=True)

    legacy_atoms_dir = root / ".atoms"
    atoms_dir = root / "atoms"
    atoms_md_path = root / "ATOMS.md"

    # Migration logic: .atoms -> atoms
    if legacy_atoms_dir.exists() and legacy_atoms_dir.is_dir():
        if not atoms_dir.exists():
            try:
                # Best-effort rename
                shutil.move(str(legacy_atoms_dir), str(atoms_dir))
                logger.info(f"Migrated legacy .atoms to atoms for project {project_id}")
            except Exception as e:
                logger.warning(f"Failed to move .atoms to atoms: {e}. Trying copy.")
                try:
                    shutil.copytree(str(legacy_atoms_dir), str(atoms_dir), dirs_exist_ok=True)
                except Exception as e2:
                    logger.error(f"Failed to copy .atoms to atoms: {e2}")
        
        # Constitutional migration: .atoms/atoms.md -> ATOMS.md
        legacy_md = atoms_dir / "atoms.md"  # atoms_dir is the migrated path
        if legacy_md.exists() and not atoms_md_path.exists():
            try:
                shutil.copy2(str(legacy_md), str(atoms_md_path))
                logger.info(f"Migrated legacy atoms.md to ATOMS.md for project {project_id}")
            except Exception:
                pass

    # Ensure atoms/ brain structure
    atoms_dir.mkdir(parents=True, exist_ok=True)
    (atoms_dir / "skills").mkdir(parents=True, exist_ok=True)
    (atoms_dir / "hooks").mkdir(parents=True, exist_ok=True)
    (atoms_dir / "knowledge").mkdir(parents=True, exist_ok=True)
    (atoms_dir / "memory").mkdir(parents=True, exist_ok=True)
    (atoms_dir / "audit").mkdir(parents=True, exist_ok=True)

    # Seed workspace from system template (best-effort, only fills missing)
    _seed_atoms_dir(workspace_root=root, atoms_dir=atoms_dir)
    # Keep shipped skills in sync so ✨ picker / UseSkill see latest SOP (e.g. 落盘约定).
    _sync_template_skills(atoms_dir=atoms_dir)

    # 分层治理目录 2.0 (全要素融入)
    # Lab: 探索与中间态
    (root / "lab" / "knowledge").mkdir(parents=True, exist_ok=True)
    (root / "lab" / "scripts").mkdir(parents=True, exist_ok=True)
    _seed_workspace_helpers(workspace_root=root)
    (root / "lab" / "data").mkdir(parents=True, exist_ok=True)
    (root / "lab" / "extracted").mkdir(parents=True, exist_ok=True)
    (root / "lab" / "simulations").mkdir(parents=True, exist_ok=True)
    (root / "lab" / "guides").mkdir(parents=True, exist_ok=True)
    (root / "solutions").mkdir(parents=True, exist_ok=True)

    # Products: 交付与黄金资产
    (root / "products" / "reports").mkdir(parents=True, exist_ok=True)
    (root / "products" / "data").mkdir(parents=True, exist_ok=True)
    (root / "products" / "entities").mkdir(parents=True, exist_ok=True)
    (root / "products" / "tools").mkdir(parents=True, exist_ok=True)
    (root / "products" / "models").mkdir(parents=True, exist_ok=True)
    (root / "products" / "configs").mkdir(parents=True, exist_ok=True)
    (root / "products" / "dag").mkdir(parents=True, exist_ok=True)
    (root / "products" / "guides").mkdir(parents=True, exist_ok=True)
    
    # Archive & Input
    (root / "archive" / "trash").mkdir(parents=True, exist_ok=True)
    (root / "input" / "raw").mkdir(parents=True, exist_ok=True)

    # config.json
    config_json = atoms_dir / "config.json"
    if not config_json.exists():
        config_json.write_text("{}", encoding="utf-8")

    return ws
