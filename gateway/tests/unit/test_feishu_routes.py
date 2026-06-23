"""飞书路由差异用例（从 Atoms-next 择优迁入，去掉与 BDD 重叠的 happy path）。

聚焦 BDD 未覆盖的分支：
- delete link 删除 meta 与落盘文件
- preview 无权限 → 403 permission_denied
- add link 无权限 → 403 且磁盘不残留 meta
- status 聚合 files_count / estimated_*
- trigger sync 透传 has_diff
- 非法 url → 422
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app import feishu_drive, feishu_sync
from app.config import Settings
from app.main import create_app


@pytest.fixture
def tmp_settings(tmp_path: Path) -> Settings:
    return Settings(app_env="dev", data_root=str(tmp_path))


@pytest.fixture
def app(tmp_settings: Settings):
    from app.heartbeat import HeartbeatTracker
    from app.lifecycle import LifecycleController
    from app.pod_manager.base import PodInfo, PodManager, PodState

    class _MockPodManager(PodManager):
        def __init__(self):
            self.pods: dict[str, PodInfo] = {}

        async def create_pod(self, project_id: str) -> PodInfo:
            pod = PodInfo(project_id=project_id, state=PodState.ACTIVE, endpoint="http://x:8000", created_at=0)
            self.pods[project_id] = pod
            return pod

        async def destroy_pod(self, project_id: str) -> None:
            self.pods.pop(project_id, None)

        async def get_pod(self, project_id: str):
            return self.pods.get(project_id)

        async def list_pods(self):
            return list(self.pods.values())

        async def wait_ready(self, project_id: str, timeout: float = 60.0) -> bool:
            return True

        async def signal_pod(self, project_id: str, signal=None) -> None:
            pass

    pm = _MockPodManager()
    ht = HeartbeatTracker()
    lc = LifecycleController(pod_manager=pm, heartbeat_tracker=ht, config=tmp_settings.lifecycle)
    application = create_app(
        pod_manager=pm,
        heartbeat_tracker=ht,
        lifecycle_controller=lc,
        settings_override=tmp_settings,
    )
    # ASGITransport 不触发 lifespan，手动注入 state（lifespan 中本会赋值）。
    application.state.settings = tmp_settings
    return application


def _client(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_add_feishu_link_invalid_url_422(app):
    with patch("app.feishu_routes.require_project_access", new_callable=AsyncMock):
        async with _client(app) as client:
            resp = await client.post(
                "/api/projects/p1/feishu/links",
                json={"url": "https://example.com/not-feishu"},
            )
    assert resp.status_code == 422


async def test_get_feishu_status_aggregates(app, tmp_settings: Settings):
    feishu_sync.write_link_meta(
        feishu_sync.link_meta_path(tmp_settings, "p1", "lk_a"),
        {
            "link_id": "lk_a",
            "url": "https://x.feishu.cn/wiki/A",
            "title": "A",
            "sync_status": "idle",
            "estimated_files": 6,
            "estimated_seconds": 20,
            "timeout_seconds": 40,
            "files": {"t1": {}},
        },
    )
    with patch("app.feishu_routes.require_project_access", new_callable=AsyncMock):
        async with _client(app) as client:
            resp = await client.get("/api/projects/p1/feishu/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["global_sync_status"] == "idle"
    assert len(body["links"]) == 1
    assert body["links"][0]["files_count"] == 1
    assert body["links"][0]["estimated_files"] == 6
    assert body["links"][0]["estimated_seconds"] == 20


async def test_delete_feishu_link_removes_meta_and_files(app, tmp_settings: Settings):
    link_id = "lk_del"
    feishu_dir = feishu_sync.feishu_input_dir(tmp_settings, "p1")
    feishu_dir.mkdir(parents=True, exist_ok=True)
    (feishu_dir / "test.docx").write_bytes(b"x")
    feishu_sync.write_link_meta(
        feishu_sync.link_meta_path(tmp_settings, "p1", link_id),
        {
            "link_id": link_id,
            "url": "https://x.feishu.cn/docx/X",
            "files": {"tok1": {"local_path": "input/feishu/test.docx"}},
        },
    )
    with patch("app.feishu_routes.require_project_admin", new_callable=AsyncMock):
        async with _client(app) as client:
            resp = await client.delete(f"/api/projects/p1/feishu/links/{link_id}")
    assert resp.status_code == 204
    assert not feishu_sync.link_meta_path(tmp_settings, "p1", link_id).exists()
    assert not (feishu_dir / "test.docx").exists()


async def test_delete_feishu_link_404_when_missing(app):
    with patch("app.feishu_routes.require_project_admin", new_callable=AsyncMock):
        async with _client(app) as client:
            resp = await client.delete("/api/projects/p1/feishu/links/nope")
    assert resp.status_code == 404


async def test_trigger_feishu_sync_passthrough(app):
    with patch("app.feishu_routes.require_project_access", new_callable=AsyncMock):
        with patch(
            "app.feishu_sync.trigger_sync",
            new_callable=AsyncMock,
            return_value={"triggered": ["lk_1"], "has_diff": True, "changed_files": ["a.docx"]},
        ):
            async with _client(app) as client:
                resp = await client.post(
                    "/api/projects/p1/feishu/sync",
                    json={"force": False},
                )
    assert resp.status_code == 200
    assert resp.json()["has_diff"] is True


async def test_preview_feishu_link_permission_denied_403(app):
    with patch(
        "app.feishu_sync.preview_link",
        new_callable=AsyncMock,
        side_effect=feishu_drive.FeishuPermissionError("permission denied"),
    ):
        async with _client(app) as client:
            resp = await client.post(
                "/api/feishu/preview",
                json={"url": "https://x.feishu.cn/wiki/NoPerm"},
            )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "permission_denied"


async def test_add_feishu_link_permission_denied_403_no_meta(app, tmp_settings: Settings):
    with patch("app.feishu_routes.require_project_access", new_callable=AsyncMock):
        with patch(
            "app.feishu_sync.prescan_link",
            new_callable=AsyncMock,
            side_effect=feishu_drive.FeishuPermissionError("permission denied"),
        ):
            async with _client(app) as client:
                resp = await client.post(
                    "/api/projects/p1/feishu/links",
                    json={"url": "https://x.feishu.cn/wiki/NoPerm"},
                )
    assert resp.status_code == 403
    assert resp.json()["detail"] == "permission_denied"
    links_dir = Path(tmp_settings.data_root) / "projects" / "p1" / "feishu_links"
    assert not links_dir.exists() or list(links_dir.glob("*.json")) == []
