from __future__ import annotations

import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.workspace.jail import SecurityError, resolve_path  # noqa: E402


@pytest.fixture()
def ws_root(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "app.workspace.jail.workspace_root",
        lambda project_id: tmp_path,
    )
    return tmp_path


def test_resolve_path_relative(ws_root: Path):
    target = ws_root / "lab" / "foo.md"
    target.parent.mkdir(parents=True)
    target.write_text("x", encoding="utf-8")

    p = resolve_path(project_id="p1", input_path="lab/foo.md")
    assert p == target.resolve()


def test_resolve_path_leading_slash(ws_root: Path):
    target = ws_root / "products" / "report.md"
    target.parent.mkdir(parents=True)

    p = resolve_path(project_id="p1", input_path="/products/report.md")
    assert p == target.resolve()


def test_resolve_path_rejects_traversal(ws_root: Path):
    with pytest.raises(SecurityError, match="path_traversal"):
        resolve_path(project_id="p1", input_path="../outside.txt")


def test_resolve_path_rejects_home(ws_root: Path):
    with pytest.raises(SecurityError, match="home_path"):
        resolve_path(project_id="p1", input_path="~/secret")


def test_runtime_and_trash_import_without_cycle():
    import app.agentbase.tools.runtime  # noqa: F401
    import app.workspace.trash  # noqa: F401
