"""飞书云文档同步 HTTP 路由（须在 catch-all 代理之前注册）。"""
from __future__ import annotations

import asyncio
import logging

from fastapi import Depends, HTTPException, Response
from fastapi.responses import JSONResponse

from app.config import Settings
from app.deps import require_project_access, require_project_admin
from app.models import (
    AddFeishuLinkRequest,
    AuthUserPublic,
    FeishuFileItem,
    FeishuLinkPreviewResponse,
    FeishuLinkResponse,
    FeishuLinkStatusItem,
    FeishuSyncRequest,
    FeishuSyncResultResponse,
    FeishuSyncStatusResponse,
)
from app import feishu_sync
from app import feishu_drive

logger = logging.getLogger(__name__)


def register_feishu_routes(app, get_settings, get_current_user):
    """注册 /api/projects/{project_id}/feishu/* 路由。"""

    @app.post(
        "/api/feishu/preview",
        response_model=FeishuLinkPreviewResponse,
    )
    async def preview_feishu_link(
        body: AddFeishuLinkRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        """新建项目阶段（项目未创建）轻量解析飞书链接标题，仅需登录用户。"""
        url = body.url.strip()
        if not url or "feishu.cn" not in url and "larksuite.com" not in url:
            raise HTTPException(status_code=422, detail="invalid_feishu_url")
        try:
            title = await feishu_sync.preview_link(url, settings, current_user.raw_token or "")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except feishu_drive.FeishuPermissionError:
            raise HTTPException(status_code=403, detail="permission_denied")
        except Exception as exc:
            logger.exception("feishu preview failed")
            raise HTTPException(status_code=502, detail=f"feishu_preview_failed: {exc}") from exc
        return FeishuLinkPreviewResponse(url=url, title=title)

    @app.post(
        "/api/projects/{project_id}/feishu/links",
        response_model=FeishuLinkResponse,
    )
    async def add_feishu_link(
        project_id: str,
        body: AddFeishuLinkRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_access(project_id, current_user, settings)
        url = body.url.strip()
        if not url or "feishu.cn" not in url and "larksuite.com" not in url:
            raise HTTPException(status_code=422, detail="invalid_feishu_url")

        try:
            _resource, title, est_files, est_secs, timeout_secs, remote_files = await feishu_sync.prescan_link(
                url, settings, current_user.raw_token or ""
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except feishu_drive.FeishuPermissionError:
            raise HTTPException(status_code=403, detail="permission_denied")
        except Exception as exc:
            logger.exception("feishu prescan failed")
            raise HTTPException(status_code=502, detail=f"feishu_prescan_failed: {exc}") from exc

        link_id = feishu_sync.new_link_id()
        file_manifest = feishu_sync._manifest_from_remote(remote_files)
        meta = {
            "link_id": link_id,
            "url": url,
            "title": title,
            "sync_status": "syncing",
            "sync_started_at": feishu_sync._now_iso(),
            "estimated_files": est_files,
            "estimated_seconds": est_secs,
            "timeout_seconds": timeout_secs,
            "file_manifest": file_manifest,
            "added_at": feishu_sync._now_iso(),
            "last_synced_at": None,
            "last_error": None,
            "files": {},
        }
        feishu_sync.write_link_meta(
            feishu_sync.link_meta_path(settings, project_id, link_id), meta
        )

        _user_token = current_user.raw_token or ""

        async def _bg_sync():
            await feishu_sync.run_feishu_sync_for_link(
                settings, project_id, link_id, user_token=_user_token, force=True
            )

        asyncio.create_task(_bg_sync())

        return FeishuLinkResponse(
            link_id=link_id,
            url=url,
            title=title,
            sync_status="syncing",
            estimated_files=est_files,
            estimated_seconds=est_secs,
            timeout_seconds=timeout_secs,
            added_at=meta["added_at"],
            file_items=feishu_sync.build_file_items(meta),
        )

    @app.delete(
        "/api/projects/{project_id}/feishu/links/{link_id}",
        status_code=204,
    )
    async def delete_feishu_link(
        project_id: str,
        link_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_admin(project_id, current_user, settings)
        meta_path = feishu_sync.link_meta_path(settings, project_id, link_id)
        if not meta_path.exists():
            raise HTTPException(status_code=404, detail="link_not_found")
        feishu_sync.delete_link_files(settings, project_id, link_id)
        return Response(status_code=204)

    @app.get(
        "/api/projects/{project_id}/feishu/status",
        response_model=FeishuSyncStatusResponse,
    )
    async def get_feishu_status(
        project_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_access(project_id, current_user, settings)
        metas = feishu_sync.list_all_link_metas(settings, project_id, reconcile=True)
        items = [
            FeishuLinkStatusItem(
                link_id=m.get("link_id", ""),
                url=m.get("url", ""),
                title=m.get("title", ""),
                sync_status=m.get("sync_status", "idle"),
                estimated_files=int(m.get("estimated_files") or 0),
                estimated_seconds=int(m.get("estimated_seconds") or 0),
                timeout_seconds=int(m.get("timeout_seconds") or 0),
                files_count=len(m.get("files") or {}),
                last_synced_at=m.get("last_synced_at"),
                last_error=m.get("last_error"),
                sync_started_at=m.get("sync_started_at"),
                file_items=[FeishuFileItem(**it) for it in feishu_sync.build_file_items(m)],
            )
            for m in metas
        ]
        return FeishuSyncStatusResponse(
            global_sync_status=feishu_sync.aggregate_global_sync_status(metas),
            links=items,
        )

    @app.post(
        "/api/projects/{project_id}/feishu/sync",
        response_model=FeishuSyncResultResponse,
    )
    async def trigger_feishu_sync(
        project_id: str,
        body: FeishuSyncRequest | None = None,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_access(project_id, current_user, settings)
        req = body or FeishuSyncRequest()
        result = await feishu_sync.trigger_sync(
            settings,
            project_id,
            user_token=current_user.raw_token or "",
            link_id=req.link_id,
            force=req.force,
        )
        return FeishuSyncResultResponse(
            triggered=result.get("triggered", []),
            has_diff=bool(result.get("has_diff")),
            changed_files=result.get("changed_files", []),
            new_files=result.get("new_files", []),
            updated_files=result.get("updated_files", []),
            failed_links=result.get("failed_links", []),
        )
