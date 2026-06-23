"""Unit tests for feishu_sync stale syncing reconciliation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import feishu_sync
from app.config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_root=str(tmp_path))


def _seed_stuck_link(settings: Settings, project_id: str, link_id: str) -> Path:
    root = Path(settings.data_root) / "projects" / project_id
    links_dir = root / "feishu_links"
    feishu_dir = root / "workspace" / "input" / "feishu"
    links_dir.mkdir(parents=True, exist_ok=True)
    feishu_dir.mkdir(parents=True, exist_ok=True)

    manifest = [
        {"token": "tok1", "name": "a.docx", "type": "docx"},
        {"token": "tok2", "name": "b.docx", "type": "docx"},
    ]
    (feishu_dir / "a.docx").write_bytes(b"a")
    (feishu_dir / "b.docx").write_bytes(b"b")

    meta = {
        "link_id": link_id,
        "url": "https://x.feishu.cn/wiki/abc",
        "title": "Stuck Wiki",
        "sync_status": "syncing",
        "estimated_files": 2,
        "estimated_seconds": 10,
        "timeout_seconds": 20,
        "file_manifest": manifest,
        "last_synced_at": "2026-06-10T06:39:16Z",
        "last_error": None,
        "sync_started_at": None,
        "files": {
            "tok1": {
                "name": "a.docx",
                "local_path": "input/feishu/a.docx",
                "modified_time": "100",
                "size": 1,
            },
            "tok2": {
                "name": "b.docx",
                "local_path": "input/feishu/b.docx",
                "modified_time": "200",
                "size": 1,
            },
        },
    }
    meta_path = links_dir / f"{link_id}.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta_path


def test_reconcile_promotes_syncing_to_idle_when_all_files_present(settings: Settings) -> None:
    link_id = "lk_stuck001"
    meta_path = _seed_stuck_link(settings, "63", link_id)

    metas = feishu_sync.list_all_link_metas(settings, "63", reconcile=True)

    assert len(metas) == 1
    assert metas[0]["sync_status"] == "idle"
    persisted = json.loads(meta_path.read_text(encoding="utf-8"))
    assert persisted["sync_status"] == "idle"
    assert persisted.get("sync_started_at") is None


def test_reconcile_keeps_syncing_when_files_missing(settings: Settings) -> None:
    link_id = "lk_partial001"
    meta_path = _seed_stuck_link(settings, "64", link_id)
    feishu_dir = Path(settings.data_root) / "projects" / "64" / "workspace" / "input" / "feishu"
    (feishu_dir / "b.docx").unlink()

    metas = feishu_sync.list_all_link_metas(settings, "64", reconcile=True)

    assert metas[0]["sync_status"] == "syncing"
    persisted = json.loads(meta_path.read_text(encoding="utf-8"))
    assert persisted["sync_status"] == "syncing"
