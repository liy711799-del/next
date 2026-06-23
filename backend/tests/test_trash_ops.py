from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.workspace.trash import soft_delete_item, validate_soft_delete_source  # noqa: E402


@pytest.fixture()
def ws_root(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        "app.workspace.jail.resolve_path",
        lambda project_id, input_path: tmp_path / str(input_path).lstrip("/"),
    )
    monkeypatch.setattr(
        "app.workspace.trash.resolve_path",
        lambda project_id, input_path: tmp_path / str(input_path).lstrip("/"),
    )
    return tmp_path


def test_soft_delete_writes_trash_and_meta(ws_root: Path):
    src = ws_root / "products" / "report.md"
    src.parent.mkdir(parents=True)
    src.write_text("data", encoding="utf-8")

    body = soft_delete_item(project_id="p1", input_path="/products/report.md")
    assert body["status"] == "ok"
    assert body["trash_path"].startswith("archive/trash/")
    assert not src.exists()

    trash_name = body["trash_path"].split("/", 2)[-1]
    assert (ws_root / "archive" / "trash" / trash_name).is_file()
    meta = ws_root / "archive" / "trash" / ".meta" / f"{trash_name}.json"
    assert meta.is_file()


def test_soft_delete_idempotent(ws_root: Path):
    body = soft_delete_item(project_id="p1", input_path="/products/missing.md")
    assert body["status"] == "already_deleted"


def test_soft_delete_rejects_trash_source(ws_root: Path):
    trash_file = ws_root / "archive" / "trash" / "1000_abcd12_report.md"
    trash_file.parent.mkdir(parents=True)
    trash_file.write_text("x", encoding="utf-8")

    with pytest.raises(HTTPException) as exc:
        validate_soft_delete_source(project_id="p1", input_path="/archive/trash/1000_abcd12_report.md")
    assert exc.value.detail == "cannot_delete_trash_item"
