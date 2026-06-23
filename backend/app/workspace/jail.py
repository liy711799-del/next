"""Workspace Path Jail: safe resolution of agent/API paths within project workspace."""
from __future__ import annotations

from pathlib import Path

from app.workspace.paths import workspace_root


class SecurityError(RuntimeError):
    pass


def resolve_path(*, project_id: str, input_path: str) -> Path:
    """
    Path Jail:
    - workspace root is jail root
    - '/' is treated as workspace root
    - attempts to escape (.. / symlinks) are blocked via resolve + relative_to
    """
    if not isinstance(input_path, str):
        raise SecurityError("invalid_path_type")
    raw = input_path.strip() or "/"
    # Normalize: treat leading '/' as workspace-rooted path, not OS absolute.
    if raw.startswith("/"):
        raw = raw.lstrip("/") or "."
    # Disallow OS absolute paths that may appear after stripping (e.g. 'C:\\' not relevant on darwin)
    if raw.startswith("~"):
        raise SecurityError("home_path_not_allowed")

    root = workspace_root(project_id).resolve()
    target = (root / raw).resolve()
    try:
        _ = target.relative_to(root)
    except Exception as e:
        raise SecurityError("path_traversal_attempt") from e

    return target
