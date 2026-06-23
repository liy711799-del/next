"""IAM V3 HTTP 客户端（对齐 iam-server/docs/api-design/3. API文档.md 信封格式）。"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException

from .config import Settings

IAM_HTTP_TIMEOUT = 30.0


async def iam_login_password(cfg: Settings, *, tenant_id: str, account: str, password: str) -> Any:
    """POST /api/v1/auth/login（无 Bearer）。"""
    url = f"{_base(cfg)}/api/v1/auth/login"
    try:
        async with httpx.AsyncClient(timeout=IAM_HTTP_TIMEOUT) as client:
            resp = await client.post(
                url,
                headers={"Content-Type": "application/json"},
                json={"tenantId": tenant_id, "account": account, "password": password},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="iam_unavailable") from exc
    if resp.status_code >= 400:
        try:
            body = resp.json()
            detail = str(body.get("msg") or body.get("detail") or "login_failed")
        except Exception:
            detail = resp.text or "login_failed"
        raise HTTPException(status_code=resp.status_code, detail=detail)
    return iam_envelope_data(resp)


def iam_envelope_data(resp: httpx.Response) -> Any:
    """解析 IAM 统一响应 {code, msg, traceId?, data}；成功返回 data，失败抛 HTTPException。"""
    try:
        body = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail="iam_invalid_json") from exc

    if not isinstance(body, dict):
        resp.raise_for_status()
        raise HTTPException(status_code=502, detail="iam_invalid_response")

    if resp.status_code >= 400:
        msg = str(body.get("msg") or body.get("details") or resp.reason_phrase)
        raise HTTPException(status_code=resp.status_code, detail=msg)

    code = body.get("code")
    if code not in (0, None):
        http_status = int(code) if isinstance(code, int) and 100 <= code <= 599 else 400
        msg = str(body.get("msg") or "iam_error")
        raise HTTPException(status_code=http_status, detail=msg)

    return body.get("data")


def iam_auth_headers(raw_token: str | None) -> dict[str, str]:
    if not raw_token:
        raise HTTPException(status_code=401, detail="missing_token")
    return {"Authorization": f"Bearer {raw_token}", "Content-Type": "application/json"}


def _base(cfg: Settings) -> str:
    return cfg.iam_base_url.rstrip("/")


async def _iam_get(cfg: Settings, path: str, params: dict[str, Any] | None, token: str) -> Any:
    url = f"{_base(cfg)}{path}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=IAM_HTTP_TIMEOUT) as client:
            resp = await client.get(url, params=params or {}, headers=headers)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="iam_unavailable") from exc
    return iam_envelope_data(resp)


async def _iam_post(cfg: Settings, path: str, body: dict[str, Any] | None, token: str) -> Any:
    url = f"{_base(cfg)}{path}"
    headers = iam_auth_headers(token)
    try:
        async with httpx.AsyncClient(timeout=IAM_HTTP_TIMEOUT) as client:
            resp = await client.post(url, json=body or {}, headers=headers)
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="iam_unavailable") from exc
    return iam_envelope_data(resp)


async def iam_member_detail(cfg: Settings, token: str, tenant_id: str, member_id: str) -> dict[str, Any]:
    data = await _iam_get(
        cfg,
        "/api/v1/members/detail",
        {"tenantId": str(tenant_id), "memberId": str(member_id)},
        token,
    )
    return data if isinstance(data, dict) else {}


async def iam_list_project_members(cfg: Settings, token: str, project_id: str) -> dict[str, Any]:
    data = await _iam_get(cfg, "/api/v1/projects/members/list", {"projectId": str(project_id)}, token)
    return data if isinstance(data, dict) else {}


async def iam_create_project(cfg: Settings, token: str, *, tenant_id: str, project_name: str) -> dict[str, Any]:
    data = await _iam_post(cfg, "/api/v1/projects/create", {"tenantId": tenant_id, "projectName": project_name}, token)
    return data if isinstance(data, dict) else {}


async def iam_get_project_detail(cfg: Settings, token: str, project_id: str) -> dict[str, Any]:
    data = await _iam_get(cfg, "/api/v1/projects/detail", {"projectId": str(project_id)}, token)
    return data if isinstance(data, dict) else {}


async def iam_list_projects(cfg: Settings, token: str, *, tenant_id: str, page: int = 1, page_size: int = 100) -> dict[str, Any]:
    data = await _iam_get(
        cfg,
        "/api/v1/projects/list",
        {"tenantId": str(tenant_id), "page": page, "pageSize": page_size},
        token,
    )
    return data if isinstance(data, dict) else {}


async def iam_update_project(cfg: Settings, token: str, *, project_id: str, project_name: str) -> None:
    await _iam_post(cfg, "/api/v1/projects/update", {"projectId": project_id, "projectName": project_name}, token)


async def iam_delete_project(cfg: Settings, token: str, *, project_id: str) -> None:
    await _iam_post(cfg, "/api/v1/projects/delete", {"projectId": project_id}, token)


async def iam_create_role(
    cfg: Settings,
    token: str,
    *,
    tenant_id: str,
    role_name: str,
    role_level: str,
    project_id: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "tenantId": tenant_id,
        "roleName": role_name,
        "roleLevel": role_level,
    }
    if project_id:
        body["projectId"] = project_id
    if description is not None:
        body["description"] = description
    data = await _iam_post(cfg, "/api/v1/roles/create", body, token)
    return data if isinstance(data, dict) else {}


async def iam_delete_role(cfg: Settings, token: str, *, role_id: str) -> None:
    await _iam_post(cfg, "/api/v1/roles/delete", {"roleId": str(role_id)}, token)


async def iam_list_roles(
    cfg: Settings, token: str, *, tenant_id: str, role_level: str, page: int = 1, page_size: int = 100
) -> dict[str, Any]:
    data = await _iam_get(
        cfg,
        "/api/v1/roles/list",
        {"tenantId": str(tenant_id), "roleLevel": role_level, "page": page, "pageSize": page_size},
        token,
    )
    return data if isinstance(data, dict) else {}


async def iam_add_project_members(cfg: Settings, token: str, *, project_id: str, member_ids: list[str]) -> None:
    await _iam_post(cfg, "/api/v1/projects/members/add", {"projectId": project_id, "memberIds": member_ids}, token)


async def iam_assign_project_roles(
    cfg: Settings, token: str, *, project_id: str, member_id: str, role_ids: list[str]
) -> None:
    await _iam_post(
        cfg,
        "/api/v1/projects/members/assignRoles",
        {"projectId": project_id, "memberId": member_id, "roleIds": role_ids},
        token,
    )


async def iam_remove_project_member(cfg: Settings, token: str, *, project_id: str, member_id: str) -> None:
    await _iam_post(cfg, "/api/v1/projects/members/remove", {"projectId": project_id, "memberId": member_id}, token)


async def iam_list_members(
    cfg: Settings,
    token: str,
    *,
    tenant_id: str,
    keyword: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """GET /api/v1/members/list — 搜索租户成员候选人。"""
    params: dict[str, Any] = {"tenantId": tenant_id, "page": page, "pageSize": page_size}
    if keyword:
        params["keyword"] = keyword
    data = await _iam_get(cfg, "/api/v1/members/list", params, token)
    return data if isinstance(data, dict) else {}


async def iam_get_feishu_token(cfg: Settings, user_token: str) -> str:
    """GET /api/v1/internal/credentials/feishu/token，透传当前用户 JWT。"""
    if not user_token:
        raise HTTPException(status_code=401, detail="missing_token")
    url = f"{_base(cfg)}/api/v1/internal/credentials/feishu/token"
    try:
        async with httpx.AsyncClient(timeout=IAM_HTTP_TIMEOUT) as client:
            resp = await client.get(
                url,
                headers={"Authorization": f"Bearer {user_token}"},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="iam_unavailable") from exc
    data = iam_envelope_data(resp)
    token = ""
    if isinstance(data, dict):
        token = str(data.get("tenant_access_token") or data.get("tenantAccessToken") or "")
    if not token:
        raise HTTPException(status_code=502, detail="iam_missing_feishu_token")
    return token


async def iam_get_feishu_login_url(cfg: Settings, *, tenant_id: str, callback_url: str) -> str:
    """GET /api/v1/auth/oauth/feishu/login（无 Bearer）；返回飞书授权页 URL。"""
    url = f"{_base(cfg)}/api/v1/auth/oauth/feishu/login"
    try:
        async with httpx.AsyncClient(timeout=IAM_HTTP_TIMEOUT) as client:
            resp = await client.get(
                url,
                params={"tenantId": tenant_id, "callbackUrl": callback_url},
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail="iam_unavailable") from exc
    data = iam_envelope_data(resp)
    authorize_url = str(data.get("authorizeUrl") or "") if isinstance(data, dict) else ""
    if not authorize_url:
        raise HTTPException(status_code=502, detail="iam_missing_authorize_url")
    return authorize_url
