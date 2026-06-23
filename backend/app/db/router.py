from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..settings import settings


@dataclass(frozen=True)
class ProjectPaths:
    project_id: str
    project_root: Path
    db_path: Path


def project_paths(project_id: str) -> ProjectPaths:
    """
    Per-project DB routing (Phase 2.5):
    - root: ATOMS_DATA_ROOT (configurable)
    - db:   ${ATOMS_DATA_ROOT}/projects/{project_id}/project.db

    Raises:
        ValueError: If PROJECT_ID env is set and doesn't match the requested project_id.
    """
    # Project isolation: reject requests for other projects
    if settings.project_id and project_id != settings.project_id:
        raise ValueError(f"Project ID mismatch: {project_id} != {settings.project_id}")

    root = Path(settings.atoms_data_root)
    project_root = root / "projects" / project_id
    db_path = project_root / "project.db"
    return ProjectPaths(project_id=project_id, project_root=project_root, db_path=db_path)


