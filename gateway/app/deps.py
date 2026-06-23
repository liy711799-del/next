from __future__ import annotations

import jwt
from fastapi import Header, HTTPException, Query, Request

from . import iam_api
from .config import settings as global_settings
from .config import Settings
from .iam_roles import (
    is_iam_project_admin_role,
    is_tenant_admin_for_gateway,
    tenant_role_tokens_from_iam,
    tenant_roles_to_best_mvp_string,
)
from .models import AuthUserPublic


def _settings_for_request(request: Request) -> Settings:
    s = getattr(request.app.state, "settings", None)
    return s if isinstance(s, Settings) else global_settings


def _dev_user(cfg: Settings) -> AuthUserPublic:
    return AuthUserPublic(
        id=cfg.dev_member_id,
        username="dev",
        is_admin=True,
        is_active=True,
        tenant_id=cfg.dev_tenant_id,
        account_id=cfg.dev_member_id,
        account_role="admin",
        raw_token=None,
    )


def _decode_access_token(token: str, cfg: Settings) -> dict:
    if not cfg.iam_jwt_secret_key:
        raise HTTPException(status_code=401, detail="jwt_secret_not_configured")
    try:
        return jwt.decode(
            token,
            cfg.iam_jwt_secret_key,
            algorithms=[cfg.iam_jwt_algorithm],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="token_expired") from None
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="invalid_token") from None


def _extract_token(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> str | None:
    jwt_token = None
    if authorization and authorization.startswith("Bearer "):
        jwt_token = authorization.split(" ", 1)[1].strip()
    if not jwt_token and token:
        jwt_token = token
    return jwt_token or None


def _joined_project_row(detail: dict, project_id: str) -> dict | None:
    for row in detail.get("joinedProjects") or []:
        if isinstance(row, dict) and str(row.get("projectId") or "") == str(project_id):
            return row
    return None


async def _project_membership(
    cfg: Settings, token: str, tenant_id: str, project_id: str, member_id: str
) -> tuple[bool, bool]:
    """通过 members/detail.joinedProjects 判断成员身份，避免拉全量 projects/members/list。"""
    detail = await iam_api.iam_member_detail(cfg, token, tenant_id, member_id)
    member_row = _joined_project_row(detail, project_id)
    if member_row is None:
        return (False, False)

    prs_raw = member_row.get("projectRoles")
    if prs_raw is None:
        prs: list = []
    elif isinstance(prs_raw, list):
        prs = prs_raw
    else:
        raise HTTPException(status_code=502, detail="iam_invalid_project_roles_type")

    is_proj_admin = any(is_iam_project_admin_role(p, project_id) for p in prs if isinstance(p, dict))
    return (True, is_proj_admin)


def _build_user_from_claims_and_detail(
    claims: dict, token: str, detail: dict, cfg: Settings
) -> AuthUserPublic:
    member_id = str(claims.get("sub") or "")
    tid_claim = claims.get("tenant_id")
    tenant_id = str(tid_claim) if tid_claim is not None else None
    tenant_roles = detail.get("tenantRoles") or []
    if not isinstance(tenant_roles, list):
        tenant_roles = []
    tr_str = tenant_role_tokens_from_iam(tenant_roles)
    account_role = tenant_roles_to_best_mvp_string(tr_str)
    is_admin = is_tenant_admin_for_gateway(tr_str)
    username = str(detail.get("account") or member_id)
    return AuthUserPublic(
        id=member_id,
        username=username,
        is_admin=is_admin,
        is_active=True,
        tenant_id=tenant_id,
        account_id=member_id,
        account_role=account_role,
        proj_role=None,
        raw_token=token,
    )


async def _resolve_user_from_token(token: str, cfg: Settings) -> AuthUserPublic:
    claims = _decode_access_token(token, cfg)
    tid = claims.get("tenant_id")
    if tid is None:
        raise HTTPException(status_code=401, detail="invalid_token")
    tenant_id = str(tid)
    member_id = str(claims.get("sub") or "")
    if not member_id:
        raise HTTPException(status_code=401, detail="invalid_token")
    detail = await iam_api.iam_member_detail(cfg, token, tenant_id, member_id)
    return _build_user_from_claims_and_detail(claims, token, detail, cfg)


async def _membership_for_user(
    project_id: str, current_user: AuthUserPublic, cfg: Settings
) -> tuple[bool, bool]:
    if current_user.is_admin:
        return (True, True)
    if not current_user.raw_token or not current_user.tenant_id:
        return (False, False)
    return await _project_membership(
        cfg, current_user.raw_token, current_user.tenant_id, project_id, current_user.id
    )


async def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
) -> AuthUserPublic:
    cfg = _settings_for_request(request)
    if not cfg.auth_enabled:
        return _dev_user(cfg)

    jwt_token = _extract_token(authorization, token)
    if not jwt_token:
        raise HTTPException(status_code=401, detail="missing_token")

    return await _resolve_user_from_token(jwt_token, cfg)


async def get_current_user_from_token(
    token: str | None, project_id: str | None = None, *, cfg: Settings | None = None
) -> AuthUserPublic:
    resolved = cfg or global_settings
    if not resolved.auth_enabled:
        return _dev_user(resolved)
    if not token:
        raise HTTPException(status_code=401, detail="missing_token")
    return await _resolve_user_from_token(token, resolved)


def require_admin(current_user: AuthUserPublic) -> AuthUserPublic:
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="admin_required")
    return current_user


async def user_has_project_access(
    project_id: str, current_user: AuthUserPublic, cfg: Settings
) -> bool:
    is_member, _ = await _membership_for_user(project_id, current_user, cfg)
    return is_member


async def require_project_access(project_id: str, current_user: AuthUserPublic, cfg: Settings) -> None:
    if not current_user.raw_token or not current_user.tenant_id:
        if not current_user.is_admin:
            raise HTTPException(status_code=401, detail="missing_token")
    is_member, _ = await _membership_for_user(project_id, current_user, cfg)
    if not is_member:
        raise HTTPException(status_code=403, detail="forbidden")


async def member_is_project_admin(
    cfg: Settings, token: str, tenant_id: str, project_id: str, member_id: str
) -> bool:
    _, is_proj_admin = await _project_membership(cfg, token, tenant_id, project_id, member_id)
    return is_proj_admin


async def require_project_admin(project_id: str, current_user: AuthUserPublic, cfg: Settings) -> None:
    if not current_user.raw_token or not current_user.tenant_id:
        if not current_user.is_admin:
            raise HTTPException(status_code=401, detail="missing_token")
    is_member, is_proj_admin = await _membership_for_user(project_id, current_user, cfg)
    if is_member and is_proj_admin:
        return
    raise HTTPException(status_code=403, detail="forbidden")
