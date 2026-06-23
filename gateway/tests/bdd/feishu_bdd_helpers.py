"""Shared Feishu mocks and on-disk fixtures for BDD journey tests."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import feishu_sync
from app.config import Settings

BDD_LINK_ID = "lk_bdd001"
BDD_FEISHU_URL = "https://x.feishu.cn/wiki/abc"

REMOTE_BASE = [
    {"token": "tok1", "name": "a.docx", "type": "docx", "modified_time": "100"},
    {"token": "tok2", "name": "b.docx", "type": "docx", "modified_time": "200"},
]

REMOTE_WITH_NEW = REMOTE_BASE + [
    {"token": "tok3", "name": "c.docx", "type": "docx", "modified_time": "300"},
]


def seed_project_feishu_link(settings: Settings, project_id: str) -> None:
    """Write link meta + 2 local synced files for incremental sync BDD."""
    root = Path(settings.data_root) / "projects" / project_id
    links_dir = root / "feishu_links"
    feishu_dir = root / "workspace" / "input" / "feishu"
    links_dir.mkdir(parents=True, exist_ok=True)
    feishu_dir.mkdir(parents=True, exist_ok=True)

    (feishu_dir / "a.docx").write_bytes(b"file-a")
    (feishu_dir / "b.docx").write_bytes(b"file-b")

    meta = {
        "link_id": BDD_LINK_ID,
        "url": BDD_FEISHU_URL,
        "title": "BDD Wiki",
        "sync_status": "idle",
        "estimated_files": 2,
        "estimated_seconds": 10,
        "timeout_seconds": 20,
        "file_manifest": feishu_sync._manifest_from_remote(REMOTE_BASE),
        "added_at": "2026-06-10T00:00:00Z",
        "last_synced_at": "2026-06-10T00:00:00Z",
        "last_error": None,
        "files": {
            "tok1": {
                "name": "a.docx",
                "local_path": "input/feishu/a.docx",
                "modified_time": "100",
                "size": 6,
            },
            "tok2": {
                "name": "b.docx",
                "local_path": "input/feishu/b.docx",
                "modified_time": "200",
                "size": 6,
            },
        },
    }
    (links_dir / f"{BDD_LINK_ID}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def seed_stuck_feishu_link(settings: Settings, project_id: str) -> None:
    """写入一条 sync_status=syncing 但所有文件已落盘的「卡死」link meta。

    复现「编辑页一打开就转圈」根因：sync_status 残留 syncing。读 status 时
    reconcile 应自愈为 idle。
    """
    root = Path(settings.data_root) / "projects" / project_id
    links_dir = root / "feishu_links"
    feishu_dir = root / "workspace" / "input" / "feishu"
    links_dir.mkdir(parents=True, exist_ok=True)
    feishu_dir.mkdir(parents=True, exist_ok=True)

    (feishu_dir / "a.docx").write_bytes(b"file-a")
    (feishu_dir / "b.docx").write_bytes(b"file-b")

    meta = {
        "link_id": BDD_LINK_ID,
        "url": BDD_FEISHU_URL,
        "title": "BDD Wiki",
        "sync_status": "syncing",
        "sync_started_at": None,
        "estimated_files": 2,
        "estimated_seconds": 10,
        "timeout_seconds": 20,
        "file_manifest": feishu_sync._manifest_from_remote(REMOTE_BASE),
        "added_at": "2026-06-10T00:00:00Z",
        "last_synced_at": "2026-06-10T00:00:00Z",
        "last_error": None,
        "files": {
            "tok1": {
                "name": "a.docx",
                "local_path": "input/feishu/a.docx",
                "modified_time": "100",
                "size": 6,
            },
            "tok2": {
                "name": "b.docx",
                "local_path": "input/feishu/b.docx",
                "modified_time": "200",
                "size": 6,
            },
        },
    }
    (links_dir / f"{BDD_LINK_ID}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


class FeishuBddMocks:
    """Context-manager friendly Feishu patches for a single scenario."""

    def __init__(self, *, remote_files: list[dict] | None = None) -> None:
        self.remote_files = remote_files or REMOTE_BASE
        self._patches: list = []

    def __enter__(self) -> FeishuBddMocks:
        async def _prescan(url: str, cfg: Settings, user_token: str):
            resource = feishu_sync.parse_feishu_url(url)
            return (
                resource,
                "BDD Wiki",
                len(self.remote_files),
                10,
                20,
                list(self.remote_files),
            )

        async def _preview(url: str, cfg: Settings, user_token: str) -> str:
            return "BDD Wiki"

        async def _list_remote(resource, access_token: str):
            return list(self.remote_files)

        async def _export(file_token: str, obj_type: str, access_token: str):
            return (b"exported-content", "docx")

        async def _download(file_token: str, access_token: str):
            return b"binary-content"

        self._patches = [
            patch("app.feishu_sync.prescan_link", new=AsyncMock(side_effect=_prescan)),
            patch("app.feishu_sync.preview_link", new=AsyncMock(side_effect=_preview)),
            patch("app.feishu_sync._list_remote_files", new=AsyncMock(side_effect=_list_remote)),
            patch("app.feishu_drive.export_doc", new=AsyncMock(side_effect=_export)),
            patch("app.feishu_drive.download_binary", new=AsyncMock(side_effect=_download)),
            patch("app.feishu_drive.get_tenant_token", new=AsyncMock(return_value="feishu-tenant-token")),
        ]
        for p in self._patches:
            p.start()
        return self

    def __exit__(self, *args) -> None:
        for p in reversed(self._patches):
            p.stop()
