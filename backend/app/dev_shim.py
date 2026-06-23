"""Dev-only auth + project CRUD shim.

Loaded only when APP_ENV=dev and PROJECT_ID is unset (local dev, not Pod).
Provides endpoints normally served by Gateway so the frontend works standalone.
"""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, HTTPException, Query

from .db import db_store
from .db.router import project_paths
from .models import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    AuthLoginRequest,
    AuthLoginResponse,
    AuthUserPublic,
    ProjectCreateRequest,
    ProjectCreateResponse,
    ProjectListItem,
    ProjectPatchRequest,
)
from .settings import settings
from .workspace.paths import ensure_workspace_layout


DEV_USER = AuthUserPublic(id="dev-admin", username="dev", is_admin=True, is_active=True)

dev_router = APIRouter()


def _dev_token() -> str:
    """Generate a JWT for the dev user."""
    exp_minutes = int(settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": DEV_USER.id,
        "username": DEV_USER.username,
        "is_admin": True,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=exp_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


# --- Auth shim ---


@dev_router.post("/api/auth/login", response_model=AuthLoginResponse)
def dev_login(_req: AuthLoginRequest) -> AuthLoginResponse:
    """Accept any credentials, return dev admin token."""
    return AuthLoginResponse(
        access_token=_dev_token(),
        token_type="bearer",
        user=DEV_USER,
    )


@dev_router.get("/api/auth/auto-login", response_model=AuthLoginResponse)
def dev_auto_login() -> AuthLoginResponse:
    """Passwordless auto-login for desktop/dev mode. Not available in production."""
    return AuthLoginResponse(
        access_token=_dev_token(),
        token_type="bearer",
        user=DEV_USER,
    )


@dev_router.get("/api/auth/me", response_model=AuthUserPublic)
def dev_me() -> AuthUserPublic:
    """Return dev admin user."""
    return DEV_USER


# --- Project CRUD ---


@dev_router.post("/api/projects", response_model=ProjectCreateResponse)
def dev_create_project(req: ProjectCreateRequest) -> ProjectCreateResponse:
    p = db_store.create_project(owner_id=DEV_USER.id, name=req.name)
    ensure_workspace_layout(p.project_id)
    return ProjectCreateResponse(project_id=p.project_id)


@dev_router.get("/api/projects", response_model=list[ProjectListItem])
def dev_list_projects(limit: int = Query(default=200, ge=1, le=2000)) -> list[ProjectListItem]:
    rows = db_store.list_projects_for_user(
        owner_id=DEV_USER.id,
        include_all=False,
        limit=limit,
    )
    return [ProjectListItem(**r) for r in rows]


@dev_router.patch("/api/projects/{project_id}", response_model=ProjectListItem)
def dev_patch_project(project_id: str, req: ProjectPatchRequest) -> ProjectListItem:
    if req.name is None:
        raise HTTPException(status_code=400, detail="no_changes")
    try:
        db_store.set_project_name(project_id=project_id, name=req.name)
    except KeyError:
        raise HTTPException(status_code=404, detail="project_not_found")
    proj = db_store.get_project(project_id=project_id)
    return ProjectListItem(
        project_id=str(proj["id"]),
        name=str(proj["name"]),
        created_at=str(proj["created_at"]),
    )


@dev_router.delete("/api/projects/{project_id}")
def dev_delete_project(project_id: str) -> dict:
    pp = project_paths(project_id)
    if not pp.project_root.exists():
        raise HTTPException(status_code=404, detail="project_not_found")
    try:
        shutil.rmtree(pp.project_root)
    except Exception:
        raise HTTPException(status_code=500, detail="delete_failed")
    return {"ok": True}


# --- Admin stubs (minimal for frontend compatibility) ---


@dev_router.get("/api/admin/users", response_model=list[AuthUserPublic])
def dev_list_users() -> list[AuthUserPublic]:
    return [DEV_USER]


@dev_router.post("/api/admin/users", response_model=AuthUserPublic)
def dev_create_user(_req: AdminCreateUserRequest) -> AuthUserPublic:
    """No-op: dev mode has no real user store."""
    return DEV_USER


@dev_router.patch("/api/admin/users/{user_id}", response_model=AuthUserPublic)
def dev_update_user(user_id: str, _req: AdminUpdateUserRequest) -> AuthUserPublic:
    """No-op: dev mode has no real user store."""
    if user_id != DEV_USER.id:
        raise HTTPException(status_code=404, detail="user_not_found")
    return DEV_USER
