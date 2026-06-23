from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.main._verify_project_access", lambda *a, **k: None)
    monkeypatch.setattr("app.main.ensure_workspace_layout", lambda *a, **k: None)
    monkeypatch.setattr(
        "app.main.resolve_path",
        lambda project_id, input_path: tmp_path / str(input_path).lstrip("/"),
    )
    monkeypatch.setattr(
        "app.workspace.trash.resolve_path",
        lambda project_id, input_path: tmp_path / str(input_path).lstrip("/"),
    )
    return TestClient(app)


def _setup_trash(tmp_path: Path, *, original_path: str, trash_name: str, content: str = "hello") -> str:
    trash_dir = tmp_path / "archive" / "trash"
    trash_dir.mkdir(parents=True, exist_ok=True)
    trash_file = trash_dir / trash_name
    trash_file.write_text(content, encoding="utf-8")
    meta_dir = trash_dir / ".meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    import json

    meta_dir.joinpath(f"{trash_name}.json").write_text(
        json.dumps({"original_path": original_path, "deleted_at": "2026-01-01T00:00:00Z"}),
        encoding="utf-8",
    )
    return f"/archive/trash/{trash_name}"


def test_delete_writes_trash_and_meta(client, tmp_path: Path):
    src = tmp_path / "products" / "report.md"
    src.parent.mkdir(parents=True)
    src.write_text("data", encoding="utf-8")

    resp = client.post(
        "/api/projects/p1/files/delete",
        json={"path": "/products/report.md"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["trash_path"].startswith("archive/trash/")
    assert not src.exists()

    trash_name = body["trash_path"].split("/", 2)[-1]
    assert (tmp_path / "archive" / "trash" / trash_name).is_file()
    meta = tmp_path / "archive" / "trash" / ".meta" / f"{trash_name}.json"
    assert meta.is_file()


def test_restore_to_original_path(client, tmp_path: Path):
    trash_path = _setup_trash(
        tmp_path,
        original_path="/products/report.md",
        trash_name="1000_abcd12_report.md",
    )
    resp = client.post(
        "/api/projects/p1/files/archive/restore",
        json={"path": trash_path},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["restored_path"] == "/products/report.md"
    assert (tmp_path / "products" / "report.md").read_text(encoding="utf-8") == "hello"
    assert not (tmp_path / "archive" / "trash" / "1000_abcd12_report.md").exists()


def test_restore_conflict(client, tmp_path: Path):
    trash_path = _setup_trash(
        tmp_path,
        original_path="/products/report.md",
        trash_name="1000_abcd12_report.md",
    )
    existing = tmp_path / "products" / "report.md"
    existing.parent.mkdir(parents=True)
    existing.write_text("occupied", encoding="utf-8")

    resp = client.post(
        "/api/projects/p1/files/archive/restore",
        json={"path": trash_path},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "restore_path_exists"


def test_permanent_delete(client, tmp_path: Path):
    trash_path = _setup_trash(
        tmp_path,
        original_path="/products/report.md",
        trash_name="1000_abcd12_report.md",
    )
    resp = client.post(
        "/api/projects/p1/files/archive/permanent_delete",
        json={"path": trash_path},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert not (tmp_path / "archive" / "trash" / "1000_abcd12_report.md").exists()
    assert not (tmp_path / "archive" / "trash" / ".meta" / "1000_abcd12_report.md.json").exists()


def test_restore_rejects_non_trash_path(client):
    resp = client.post(
        "/api/projects/p1/files/archive/restore",
        json={"path": "/products/report.md"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "not_in_trash"
