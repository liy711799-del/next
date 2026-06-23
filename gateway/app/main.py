"""Gateway main application - Complete architecture.

Architecture:
1. Global Service Layer - Authentication and project management
2. Proxy Layer - Route requests to Agent Pods
3. Lifecycle Management - Pod creation, heartbeat tracking, idle cleanup

This combines:
- Auth routes copied from backend (no shared library)
- Pod management for project-level isolation
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import sqlite3
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path as _Path
from typing import Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from .auth import create_access_token, hash_password, verify_password
from .config import Settings
from .db.user_store import user_store
from .deps import (
    get_current_user,
    member_is_project_admin,
    require_admin,
    require_project_access,
    require_project_admin,
    user_has_project_access,
)
from .feishu_routes import register_feishu_routes
from .heartbeat import HeartbeatTracker
from . import iam_api
from .iam_project import delete_iam_project_full_chain, rollback_iam_created_project
from .iam_roles import (
    is_iam_project_admin_role,
    project_admin_role_description,
    project_admin_role_name,
    tenant_role_tokens_from_iam,
    tenant_roles_to_best_mvp_string,
)
from .lifecycle import LifecycleController, LifecycleConfig
from .models import (
    AddProjectMemberRequest,
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    AuthLoginRequest,
    AuthLoginResponse,
    AuthUserPublic,
    ProjectCreateRequest,
    ProjectCreateResponse,
    ProjectDetailResponse,
    ProjectListItem,
    ProjectPatchRequest,
    LLMProfilePublic,
)
from .pod_manager.base import PodManager, PodState

logger = logging.getLogger(__name__)

# Import backend modules for project management
_BACKEND_PATH = _Path(__file__).resolve().parents[2] / "backend"

# Manually load backend app as 'backend_app' to avoid conflict with gateway 'app'
import importlib.util

backend_module_name = "backend_app"

if backend_module_name not in sys.modules:
    # Load backend/app/__init__.py
    backend_app_path = _BACKEND_PATH / "app" / "__init__.py"
    if backend_app_path.exists():
        spec = importlib.util.spec_from_file_location(backend_module_name, backend_app_path)
        if spec and spec.loader:
            backend_app_module = importlib.util.module_from_spec(spec)
            sys.modules[backend_module_name] = backend_app_module
            spec.loader.exec_module(backend_app_module)
    else:
        logger.error(f"Backend app not found at {backend_app_path}")

try:
    from backend_app.db import db_store as backend_db_store  # noqa: E402
    from backend_app.workspace.paths import ensure_workspace_layout  # noqa: E402
except ImportError as e:
    logger.error(f"Failed to import backend modules: {e}")
    # Fallback or re-raise depending on strictness. 
    # Since these are required for project management, we should probably fail.
    raise

def _create_pod_manager(deployment_mode: str, config: Settings) -> PodManager:
    """
    Create PodManager based on deployment mode.

    Args:
        deployment_mode: Deployment mode ("docker" or "kubernetes")
        config: Application settings

    Returns:
        Configured PodManager instance

    Raises:
        ValueError: If deployment_mode is unknown
    """
    if deployment_mode == "docker":
        from .pod_manager.docker import DockerPodManager
        return DockerPodManager(
            agent_image=config.agent_image,
            docker_network=config.docker_network,
            docker_volume=config.docker_volume,
            data_root=config.data_root,
            pod_memory_limit=config.pod_memory_limit,
            pod_cpu_limit=config.pod_cpu_limit,
            llm_profiles_json=config.llm_profiles_json,
            llm_default_profile_id=config.llm_default_profile_id,
            llm_profiles_json_cloud=config.llm_profiles_json_cloud,
            llm_profiles_json_local=config.llm_profiles_json_local,
            llm_default_profile_id_cloud=config.llm_default_profile_id_cloud,
            llm_default_profile_id_local=config.llm_default_profile_id_local,
            agent_log_root=config.agent_log_root,
        )
    elif deployment_mode == "kubernetes":
        from .pod_manager.k8s import K8sPodManager
        return K8sPodManager(
            namespace=config.k8s_namespace,
            agent_image=config.agent_image,
            k8s_pvc_name=config.k8s_pvc_name,
            pod_memory_request=config.pod_memory_request,
            pod_cpu_request=config.pod_cpu_request,
            pod_memory_limit=config.pod_memory_limit,
            pod_cpu_limit=str(config.pod_cpu_limit),
            llm_profiles_json=config.llm_profiles_json,
            llm_default_profile_id=config.llm_default_profile_id,
            llm_profiles_json_cloud=config.llm_profiles_json_cloud,
            llm_profiles_json_local=config.llm_profiles_json_local,
            llm_default_profile_id_cloud=config.llm_default_profile_id_cloud,
            llm_default_profile_id_local=config.llm_default_profile_id_local,
        )
    else:
        raise ValueError(f"Unknown deployment mode: {deployment_mode}")


def _register_routes(app: FastAPI) -> None:
    """
    Register all routes to the FastAPI app.

    Args:
        app: FastAPI application instance
    """
    # Health check
    @app.get("/health")
    async def health(
        pod_manager: PodManager = Depends(get_pod_manager),
        settings: Settings = Depends(get_settings),
    ):
        """Gateway health check."""
        pods = await pod_manager.list_pods()
        pod_stats = {
            "total": len(pods),
            "active": len([p for p in pods if p.state == PodState.ACTIVE]),
            "starting": len([p for p in pods if p.state == PodState.STARTING]),
            "cooling": len([p for p in pods if p.state == PodState.COOLING]),
        }

        return {
            "status": "ok",
            "service": "gateway",
            "deployment_mode": settings.deployment_mode,
            "pods": pod_stats,
        }

    # Authentication routes (IAM in prod; local SQLite fallback in dev without IAM)
    @app.post("/api/auth/login", response_model=AuthLoginResponse)
    async def api_auth_login(
        req: AuthLoginRequest,
        settings: Settings = Depends(get_settings),
    ):
        if settings.auth_enabled:
            account = (req.account or req.username or "").strip()
            if not account:
                raise HTTPException(status_code=400, detail="account_required")
            tenant_id = req.tenant_id.strip()
            data = await iam_api.iam_login_password(
                settings,
                tenant_id=str(tenant_id),
                account=account,
                password=req.password,
            )
            access = str(data.get("accessToken") or "")
            if not access:
                raise HTTPException(status_code=502, detail="iam_missing_access_token")
            token_type = str(data.get("tokenType") or "Bearer").lower()
            claims: dict = {}
            if settings.iam_jwt_secret_key:
                try:
                    claims = jwt.decode(
                        access,
                        settings.iam_jwt_secret_key,
                        algorithms=[settings.iam_jwt_algorithm],
                    )
                except Exception:
                    claims = {}
            uid = str(claims.get("sub") or account)
            tid = str(claims.get("tenant_id") or tenant_id)
            user = AuthUserPublic(
                id=uid,
                username=account,
                is_admin=False,
                is_active=True,
                tenant_id=tid,
                account_role=None,
                raw_token=access,
            )
            return AuthLoginResponse(access_token=access, token_type=token_type, user=user)

        user = user_store.get_user_by_username(username=req.username or req.account or "")
        if user is None or not verify_password(req.password, user.hashed_password):
            raise HTTPException(status_code=401, detail="invalid_credentials")
        if not user.is_active:
            raise HTTPException(status_code=403, detail="user_disabled")
        token = create_access_token(
            user_id=user.id, username=user.username, is_admin=user.is_admin
        )
        return AuthLoginResponse(
            access_token=token,
            user=AuthUserPublic(
                id=user.id,
                username=user.username,
                is_admin=bool(user.is_admin),
                is_active=bool(user.is_active),
            ),
        )

    @app.get("/api/auth/me", response_model=AuthUserPublic)
    async def api_auth_me(current_user: AuthUserPublic = Depends(get_current_user)):
        return current_user

    @app.get("/api/auth/oauth/feishu/login")
    async def feishu_oauth_login(
        tenant_id: str = Query(..., alias="tenantId"),
        callback_url: str = Query(..., alias="callbackUrl"),
        settings: Settings = Depends(get_settings),
    ):
        authorize_url = await iam_api.iam_get_feishu_login_url(
            settings,
            tenant_id=tenant_id,
            callback_url=callback_url,
        )
        return {"authorize_url": authorize_url}

    @app.get("/api/llm/profiles", response_model=list[LLMProfilePublic])
    def api_llm_profiles(
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        """Get available LLM profiles from unified config."""
        import json

        profiles: list[LLMProfilePublic] = []
        seen_ids: set[str] = set()

        def _parse_max_tokens(item: dict) -> int | None:
            if "max_tokens" not in item:
                return None
            v = item.get("max_tokens")
            if v is None or v == "":
                return None
            try:
                iv = int(v)
            except Exception:
                raise HTTPException(status_code=500, detail="invalid_max_tokens")
            return iv if iv > 0 else None

        def _parse_raw(raw_json: str | None) -> None:
            if not raw_json or not str(raw_json).strip():
                return
            try:
                data = json.loads(raw_json)
                if not isinstance(data, list):
                    return
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    pid = str(item.get("id") or "")
                    if pid in seen_ids:
                        raise HTTPException(
                            status_code=500,
                            detail=f"duplicate_llm_profile_id:{pid}",
                        )
                    seen_ids.add(pid)
                    profiles.append(
                        LLMProfilePublic(
                            id=pid,
                            label=str(item.get("label") or item.get("id") or ""),
                            base_url=str(item.get("base_url") or ""),
                            model=str(item.get("model") or ""),
                            temperature=float(item.get("temperature") or 0.7),
                            max_tokens=_parse_max_tokens(item),
                        )
                    )
            except HTTPException:
                raise
            except Exception as e:
                logger.error(f"Failed to parse LLM profiles chunk: {e}")

        if settings.llm_profiles_json and settings.llm_profiles_json.strip():
            _parse_raw(settings.llm_profiles_json)
        else:
            _parse_raw(settings.llm_profiles_json_cloud)
            _parse_raw(settings.llm_profiles_json_local)

        return profiles

    # Admin routes
    @app.get("/api/admin/users", response_model=list[AuthUserPublic])
    def api_admin_list_users(current_user: AuthUserPublic = Depends(get_current_user)):
        """List users (admin) - copied from backend/app/main.py."""
        require_admin(current_user)
        items = user_store.list_users(limit=500)
        return [AuthUserPublic(**x) for x in items]

    @app.post("/api/admin/users", response_model=AuthUserPublic)
    def api_admin_create_user(
        req: AdminCreateUserRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
    ):
        """Create user (admin) - copied from backend/app/main.py."""
        require_admin(current_user)
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        hashed = hash_password(req.password)
        try:
            user = user_store.create_user(
                user_id=user_id,
                username=req.username,
                hashed_password=hashed,
                is_admin=bool(req.is_admin),
                is_active=bool(req.is_active),
            )
        except ValueError as e:
            if str(e) == "username_taken":
                raise HTTPException(status_code=409, detail="username_taken")
            raise
        return AuthUserPublic(
            id=user.id,
            username=user.username,
            is_admin=bool(user.is_admin),
            is_active=bool(user.is_active),
        )

    @app.patch("/api/admin/users/{user_id}", response_model=AuthUserPublic)
    def api_admin_update_user(
        user_id: str,
        req: AdminUpdateUserRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
    ):
        """Update user (admin) - copied from backend/app/main.py."""
        require_admin(current_user)
        if req.is_active is not None:
            user_store.set_user_active(user_id=user_id, is_active=bool(req.is_active))
        if req.is_admin is not None:
            user_store.set_user_admin(user_id=user_id, is_admin=bool(req.is_admin))
        user = user_store.get_user_by_id(user_id=user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="user_not_found")
        return AuthUserPublic(
            id=user.id,
            username=user.username,
            is_admin=bool(user.is_admin),
            is_active=bool(user.is_active),
        )

    @app.get("/api/admin/pods/status")
    async def api_admin_pods_status(
        pod_manager: PodManager = Depends(get_pod_manager),
        heartbeat_tracker: HeartbeatTracker = Depends(get_heartbeat_tracker),
        lifecycle_controller: LifecycleController = Depends(get_lifecycle_controller),
    ):
        """
        Get idle status for all pods with detailed timing information.
        
        Returns:
        - idle_duration: Seconds since last activity (null if active connections)
        - connection_count: Number of active SSE connections
        - state: Pod lifecycle state (active/cooling/starting/dormant)
        - cooling_start_time: When cooling started (only for cooling pods)
        - idle_timeout: Configured idle timeout in seconds
        - cooling_period: Configured cooling period in seconds
        - pod_age: Seconds since pod was created
        """
        import time
        
        pods = await pod_manager.list_pods()
        config = lifecycle_controller.get_config()
        result = {}
        
        for pod in pods:
            idle_duration = heartbeat_tracker.get_idle_duration(pod.project_id)
            connection_count = heartbeat_tracker.get_connection_count(pod.project_id)
            cooling_start = lifecycle_controller.get_cooling_start_time(pod.project_id)
            pod_age = time.time() - pod.created_at
            
            pod_data = {
                "state": pod.state.value,
                "idle_duration": idle_duration if idle_duration != float("inf") else None,
                "connection_count": connection_count,
                "endpoint": pod.endpoint,
                "idle_timeout": config.idle_timeout,
                "cooling_period": config.cooling_period,
                "pod_age": pod_age,
                "created_at": pod.created_at,
            }
            
            # Add cooling info if in COOLING state
            if cooling_start is not None:
                pod_data["cooling_start_time"] = cooling_start
                pod_data["cooling_elapsed"] = time.time() - cooling_start
            
            result[pod.project_id] = pod_data
        
        return result

    def _extract_tenant_role(tenant_roles_raw: list) -> str | None:
        return tenant_roles_to_best_mvp_string(tenant_role_tokens_from_iam(tenant_roles_raw))

    # Member management API (IAM proxy)
    @app.get("/api/v1/tenants/{tenant_id}/users")
    async def search_tenant_users(
        tenant_id: str,
        keyword: str = Query(""),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100, alias="pageSize"),
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="no_token")
        data = await iam_api.iam_list_members(
            settings, token,
            tenant_id=tenant_id, keyword=keyword, page=page, page_size=page_size,
        )
        raw_list = data.get("list") or []
        items = [
            {
                "member_id": str(m.get("memberId") or ""),
                "account": str(m.get("account") or ""),
                "display_name": str(m.get("displayName") or m.get("account") or ""),
                "tenant_role": _extract_tenant_role(m.get("tenantRoles") or []),
            }
            for m in raw_list
        ]
        return {"items": items, "total": data.get("total") or len(items)}

    @app.get("/api/v1/tenants/{tenant_id}/projects/{project_id}/members")
    async def list_project_members(
        tenant_id: str,
        project_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="no_token")
        data = await iam_api.iam_list_project_members(settings, token, project_id)
        raw_list = data.get("list") or []
        items = [
            {
                "member_id": str(m.get("memberId") or ""),
                "account": str(m.get("account") or ""),
                "display_name": str(m.get("displayName") or m.get("account") or ""),
                "is_project_admin": any(
                    is_iam_project_admin_role(r, project_id)
                    for r in (m.get("projectRoles") or [])
                    if isinstance(r, dict)
                ),
                "project_roles": [
                    {"role_id": str(r.get("roleId") or ""), "role_name": str(r.get("roleName") or "")}
                    for r in (m.get("projectRoles") or [])
                    if isinstance(r, dict)
                ],
                "tenant_role": _extract_tenant_role(m.get("tenantRoles") or []),
            }
            for m in raw_list
        ]
        return {"items": items}

    @app.post("/api/v1/tenants/{tenant_id}/projects/{project_id}/members", status_code=201)
    async def add_project_member(
        tenant_id: str,
        project_id: str,
        body: AddProjectMemberRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_admin(project_id, current_user, settings)
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="no_token")
        await iam_api.iam_add_project_members(
            settings, token, project_id=project_id, member_ids=[body.member_id]
        )
        return {"ok": True}

    @app.delete("/api/v1/tenants/{tenant_id}/projects/{project_id}/members/{member_id}", status_code=200)
    async def remove_project_member(
        tenant_id: str,
        project_id: str,
        member_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_admin(project_id, current_user, settings)
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="no_token")
        if await member_is_project_admin(settings, token, current_user.tenant_id or "", project_id, member_id):
            raise HTTPException(status_code=403, detail="cannot_remove_project_admin")
        await iam_api.iam_remove_project_member(
            settings, token, project_id=project_id, member_id=member_id
        )
        return {"ok": True}

    # Project management routes
    @app.get("/api/projects", response_model=list[ProjectListItem])
    async def list_projects(
        limit: int = Query(default=200, ge=1, le=2000),
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        if not settings.auth_enabled:
            rows = backend_db_store.list_projects_for_user(
                owner_id=current_user.id, include_all=False, limit=limit
            )
            return [ProjectListItem(**r) for r in rows]

        tid = current_user.tenant_id
        if not tid:
            raise HTTPException(status_code=400, detail="tenant_id_missing")
        if not current_user.raw_token:
            raise HTTPException(status_code=401, detail="missing_token")

        if current_user.is_admin:
            data = await iam_api.iam_list_projects(
                settings, current_user.raw_token, tenant_id=tid, page=1, page_size=min(limit, 100)
            ) or {}
            filtered = data.get("list") or []
        else:
            # 非管理员：用 members/detail.joinedProjects，避免 projects/list + N×members/list
            detail = await iam_api.iam_member_detail(
                settings, current_user.raw_token, tid, current_user.id
            )
            filtered = [
                p for p in (detail.get("joinedProjects") or [])
                if isinstance(p, dict) and str(p.get("projectId") or "")
            ][:limit]

        return [
            ProjectListItem(
                project_id=str(item.get("projectId", "")),
                name=str(item.get("projectName", "")),
                created_at=str(item.get("createdAt") or ""),
            )
            for item in filtered
        ]

    @app.get("/api/projects/{project_id}", response_model=ProjectDetailResponse)
    async def get_project_detail(
        project_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        await require_project_access(project_id, current_user, settings)
        if not current_user.raw_token:
            raise HTTPException(status_code=401, detail="missing_token")
        data = await iam_api.iam_get_project_detail(settings, current_user.raw_token, project_id) or {}
        return ProjectDetailResponse(
            project_id=str(data.get("projectId", "")),
            name=str(data.get("projectName", "")),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
        )

    @app.post("/api/projects", response_model=ProjectCreateResponse)
    async def create_project(
        req: ProjectCreateRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        if not settings.auth_enabled:
            p = backend_db_store.create_project(owner_id=current_user.id, name=req.name)
            ensure_workspace_layout(p.project_id)
            return ProjectCreateResponse(project_id=p.project_id)

        tid = current_user.tenant_id
        if not tid:
            raise HTTPException(status_code=400, detail="tenant_id_missing")
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="missing_token")
        owner_id = str(current_user.id)

        data = await iam_api.iam_create_project(settings, token, tenant_id=tid, project_name=req.name)
        pid = str(data.get("projectId") or "")
        project_name = str(data.get("projectName") or req.name)
        if not pid:
            raise HTTPException(status_code=502, detail="iam_missing_project_id")

        role_id: str | None = None
        try:
            role_data = await iam_api.iam_create_role(
                settings,
                token,
                tenant_id=tid,
                role_name=project_admin_role_name(project_name),
                role_level="PROJECT",
                project_id=pid,
                description=project_admin_role_description(project_name),
            )
            role_id = str(role_data.get("roleId") or "")
            if not role_id:
                raise HTTPException(status_code=502, detail="iam_missing_role_id")
            await iam_api.iam_add_project_members(settings, token, project_id=pid, member_ids=[owner_id])
            await iam_api.iam_assign_project_roles(
                settings, token, project_id=pid, member_id=owner_id, role_ids=[role_id]
            )
        except HTTPException:
            await rollback_iam_created_project(settings, token, tid, pid, owner_id, role_id)
            raise
        except Exception as e:
            logger.error("create_project IAM chain failed: %s", e)
            await rollback_iam_created_project(settings, token, tid, pid, owner_id, role_id)
            raise HTTPException(status_code=502, detail="iam_project_bootstrap_failed") from e

        try:
            ensure_workspace_layout(pid)
        except Exception as e:
            logger.error("ensure_workspace_layout failed after IAM create: %s", e)
            await rollback_iam_created_project(settings, token, tid, pid, owner_id, role_id)
            raise HTTPException(status_code=500, detail="workspace_init_failed") from e

        try:
            backend_db_store.ensure_project_record_if_missing(
                project_id=pid,
                owner_id=owner_id,
                display_name=project_name,
            )
        except Exception as e:
            logger.error("ensure_project_record_if_missing failed: %s", e)
            await rollback_iam_created_project(settings, token, tid, pid, owner_id, role_id)
            raise HTTPException(status_code=500, detail="project_db_bootstrap_failed") from e

        return ProjectCreateResponse(project_id=pid)

    @app.patch("/api/projects/{project_id}", response_model=ProjectListItem)
    async def patch_project(
        project_id: str,
        req: ProjectPatchRequest,
        current_user: AuthUserPublic = Depends(get_current_user),
        settings: Settings = Depends(get_settings),
    ):
        if not settings.auth_enabled:
            _require_project_owner(project_id, current_user)
            if req.name is None:
                raise HTTPException(status_code=400, detail="no_changes")
            try:
                backend_db_store.set_project_name(project_id=project_id, name=req.name)
            except KeyError:
                raise HTTPException(status_code=404, detail="project_not_found")
            pp = _Path(settings.data_root) / "projects" / project_id / "project.db"
            con = sqlite3.connect(str(pp))
            con.row_factory = sqlite3.Row
            row = con.execute("SELECT id, name, created_at FROM projects LIMIT 1").fetchone()
            con.close()
            if row is None:
                raise HTTPException(status_code=404, detail="project_not_found")
            return ProjectListItem(
                project_id=str(row["id"]),
                name=str(row["name"]),
                created_at=str(row["created_at"]),
            )

        await require_project_access(project_id, current_user, settings)
        await require_project_admin(project_id, current_user, settings)
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="missing_token")
        if req.name is not None:
            await iam_api.iam_update_project(
                settings, token, project_id=project_id, project_name=str(req.name)
            )
        data = await iam_api.iam_get_project_detail(settings, token, project_id) or {}
        return ProjectListItem(
            project_id=str(data.get("projectId", "")),
            name=str(data.get("projectName", "")),
            created_at=str(data.get("createdAt") or ""),
        )

    @app.delete("/api/projects/{project_id}")
    async def delete_project(
        project_id: str,
        current_user: AuthUserPublic = Depends(get_current_user),
        pod_manager: PodManager = Depends(get_pod_manager),
        settings: Settings = Depends(get_settings),
    ):
        if not settings.auth_enabled:
            _require_project_owner(project_id, current_user)
            await pod_manager.destroy_pod(project_id)
            root = _Path(settings.data_root) / "projects" / project_id
            if not root.exists():
                raise HTTPException(status_code=404, detail="project_not_found")
            try:
                shutil.rmtree(root)
            except Exception:
                raise HTTPException(status_code=500, detail="delete_failed")
            return {"ok": True}

        await require_project_admin(project_id, current_user, settings)
        tid = current_user.tenant_id
        if not tid:
            raise HTTPException(status_code=400, detail="tenant_id_missing")
        token = current_user.raw_token
        if not token:
            raise HTTPException(status_code=401, detail="missing_token")

        asyncio.create_task(pod_manager.destroy_pod(project_id))
        await delete_iam_project_full_chain(settings, token, tid, project_id)

        root = _Path(settings.data_root) / "projects" / project_id
        if root.exists():
            try:
                shutil.rmtree(root)
            except Exception as e:
                logger.error("Project %s deleted in IAM but workspace rmtree failed: %s", project_id, e)
        return {"ok": True}

    register_feishu_routes(app, get_settings, get_current_user)

    # Proxy routes
    @app.api_route(
        "/api/projects/{project_id}/runs/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    )
    async def proxy_runs(
        project_id: str,
        path: str,
        request: Request,
        current_user: AuthUserPublic = Depends(get_current_user),
        pod_manager: PodManager = Depends(get_pod_manager),
        lifecycle_controller: LifecycleController = Depends(get_lifecycle_controller),
        heartbeat_tracker: HeartbeatTracker = Depends(get_heartbeat_tracker),
        settings: Settings = Depends(get_settings),
    ):
        """Proxy run requests to Agent Pod."""
        if settings.auth_enabled:
            await require_project_access(project_id, current_user, settings)
        else:
            _require_project_owner(project_id, current_user)
        endpoint = await ensure_pod_ready(project_id, pod_manager, lifecycle_controller)

        if "stream" in path and request.method == "GET":
            return await proxy_sse_stream(
                project_id, endpoint, path, request, heartbeat_tracker
            )

        return await proxy_http_request(
            project_id, endpoint, f"runs/{path}", request, heartbeat_tracker
        )

    @app.api_route(
        "/api/projects/{project_id}/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    )
    async def proxy_other(
        project_id: str,
        path: str,
        request: Request,
        current_user: AuthUserPublic = Depends(get_current_user),
        pod_manager: PodManager = Depends(get_pod_manager),
        lifecycle_controller: LifecycleController = Depends(get_lifecycle_controller),
        heartbeat_tracker: HeartbeatTracker = Depends(get_heartbeat_tracker),
        settings: Settings = Depends(get_settings),
    ):
        """Proxy other project requests to Agent Pod."""
        if settings.auth_enabled:
            await require_project_access(project_id, current_user, settings)
        else:
            _require_project_owner(project_id, current_user)
        endpoint = await ensure_pod_ready(project_id, pod_manager, lifecycle_controller)
        return await proxy_http_request(
            project_id, endpoint, path, request, heartbeat_tracker
        )


def create_app(
    pod_manager: Optional[PodManager] = None,
    heartbeat_tracker: Optional[HeartbeatTracker] = None,
    lifecycle_controller: Optional[LifecycleController] = None,
    settings_override: Optional[Settings] = None,
) -> FastAPI:
    """
    Create and configure FastAPI application.

    Factory function for Gateway app. Supports dependency injection for testing.

    Args:
        pod_manager: PodManager instance (None = auto-create from settings)
        heartbeat_tracker: HeartbeatTracker instance (None = auto-create)
        lifecycle_controller: LifecycleController instance (None = auto-create)

    Returns:
        Configured FastAPI application
    """
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Application lifecycle management."""
        # Initialize dependencies
        settings = settings_override if settings_override is not None else Settings()

        if pod_manager is None:
            # Production: create from settings
            logger.info("Starting Gateway in production mode...")
            _pod_manager = _create_pod_manager(settings.deployment_mode, settings)
            _heartbeat_tracker = HeartbeatTracker()
            _lifecycle_controller = LifecycleController(
                pod_manager=_pod_manager,
                heartbeat_tracker=_heartbeat_tracker,
                config=settings.lifecycle,
            )
        else:
            # Test: use injected dependencies
            logger.info("Starting Gateway with injected dependencies...")
            _pod_manager = pod_manager
            _heartbeat_tracker = heartbeat_tracker
            _lifecycle_controller = lifecycle_controller

        # Store in app.state for dependency injection
        app.state.pod_manager = _pod_manager
        app.state.heartbeat_tracker = _heartbeat_tracker
        app.state.lifecycle_controller = _lifecycle_controller
        app.state.settings = settings

        # Start lifecycle controller
        _lifecycle_controller.start()
        logger.info("Gateway started successfully")

        yield

        # Cleanup
        logger.info("Shutting down Gateway...")
        _lifecycle_controller.stop()
        logger.info("Gateway stopped")

    app = FastAPI(title="Atoms Gateway", lifespan=lifespan)

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # TODO: Configure from settings
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register all routes
    _register_routes(app)

    return app


# Dependency injection functions
def get_pod_manager(request: Request) -> PodManager:
    """Get PodManager from app state."""
    return request.app.state.pod_manager


def get_heartbeat_tracker(request: Request) -> HeartbeatTracker:
    """Get HeartbeatTracker from app state."""
    return request.app.state.heartbeat_tracker


def get_lifecycle_controller(request: Request) -> LifecycleController:
    """Get LifecycleController from app state."""
    return request.app.state.lifecycle_controller


def get_settings(request: Request) -> Settings:
    """Get Settings from app state."""
    return request.app.state.settings


# Create default app instance for production use
app = create_app()


def _require_project_owner(project_id: str, current_user: AuthUserPublic) -> None:
    """Verify project ownership."""
    try:
        owner_id = backend_db_store.get_project_owner(project_id=project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="project_not_found")
    if owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="forbidden")


# Helper functions for proxy routing
# Per-project asyncio locks：防止同一 project 并发创建 pod（多 tab / 多请求竞态）。
# 注意：asyncio.Lock 是进程内对象，仅适用于单进程部署（uvicorn workers=1）。
# 若改为多进程模式，需替换为跨进程锁（如 Redis 分布式锁）。
_pod_create_locks: dict[str, asyncio.Lock] = {}


async def ensure_pod_ready(
    project_id: str,
    pod_manager: PodManager,
    lifecycle_controller: LifecycleController,
) -> str:
    """
    Ensure pod is ready and return its endpoint.

    Args:
        project_id: Project identifier
        pod_manager: PodManager instance
        lifecycle_controller: LifecycleController instance

    Returns:
        Pod endpoint URL

    Raises:
        HTTPException: If pod cannot be started
    """
    pod = await pod_manager.get_pod(project_id)

    # Pod already active
    if pod and pod.state == PodState.ACTIVE:
        return pod.endpoint

    # Pod starting, wait for it
    if pod and pod.state == PodState.STARTING:
        ready = await pod_manager.wait_ready(project_id, timeout=120)
        if not ready:
            raise HTTPException(503, "Pod startup timeout")
        pod = await pod_manager.get_pod(project_id)
        return pod.endpoint

    # Pod cooling, cancel and reactivate
    if pod and pod.state == PodState.COOLING:
        await lifecycle_controller.cancel_cooling(project_id)
        pod = await pod_manager.get_pod(project_id)
        return pod.endpoint

    # Pod doesn't exist or has exited, create it（加 per-project lock 防并发竞态）
    if project_id not in _pod_create_locks:
        _pod_create_locks[project_id] = asyncio.Lock()
    async with _pod_create_locks[project_id]:
        # 加锁后二次检查：可能已被其他并发请求创建好了
        pod = await pod_manager.get_pod(project_id)
        if pod and pod.state == PodState.ACTIVE:
            return pod.endpoint
        if pod and pod.state == PodState.STARTING:
            ready = await pod_manager.wait_ready(project_id, timeout=120)
            if not ready:
                raise HTTPException(503, "Pod startup timeout")
            pod = await pod_manager.get_pod(project_id)
            return pod.endpoint

        logger.info(f"Pod for project {project_id} not found or exited, creating new pod")
        try:
            pod = await pod_manager.create_pod(project_id)
        except Exception as e:
            logger.error(f"Failed to create pod for project {project_id}: {e}")
            raise HTTPException(
                status_code=503,
                detail=f"Failed to create pod: {str(e)}"
            )

    logger.info(f"Waiting for pod {project_id} to become ready")
    ready = await pod_manager.wait_ready(project_id, timeout=120)
    if not ready:
        logger.error(f"Pod {project_id} did not become ready within timeout")
        await pod_manager.destroy_pod(project_id)
        raise HTTPException(
            status_code=503,
            detail="Pod did not become ready within 120s"
        )

    pod = await pod_manager.get_pod(project_id)
    if not pod:
        raise HTTPException(
            status_code=503,
            detail="Pod created but could not be retrieved"
        )
    
    logger.info(f"Pod {project_id} is ready at {pod.endpoint}")
    return pod.endpoint


async def proxy_http_request(
    project_id: str,
    endpoint: str,
    path: str,
    request: Request,
    heartbeat_tracker: Optional[HeartbeatTracker] = None,
) -> Response:
    """Proxy HTTP request to pod."""
    # Record activity to prevent idle timeout
    if heartbeat_tracker:
        heartbeat_tracker.record_activity(project_id)

    target_url = f"{endpoint}/api/projects/{project_id}/{path}"
    if request.url.query:
        target_url += f"?{request.url.query}"

    # Prepare headers (no JWT, add user info)
    headers = dict(request.headers)
    # Remove auth and browser-specific headers that must not be forwarded to the internal pod.
    # Cookies may contain non-ASCII values which cause httpx to raise an encoding error.
    headers.pop("authorization", None)
    headers.pop("Authorization", None)
    headers.pop("host", None)
    headers.pop("cookie", None)
    headers.pop("Cookie", None)
    headers.pop("content-length", None)  # Let httpx handle content-length
    # Add internal headers
    headers["X-Project-Id"] = project_id

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
            response = await client.request(
                method=request.method,
                url=target_url,
                headers=headers,
                content=await request.body(),
            )

        return Response(
            content=response.content,
            status_code=response.status_code,
            headers=dict(response.headers),
        )
    except httpx.TimeoutException:
        raise HTTPException(504, "Pod timeout")
    except httpx.ConnectError:
        raise HTTPException(502, "Pod unavailable")
    except Exception as e:
        logger.error(f"Proxy error: {e}")
        raise HTTPException(502, f"Proxy error: {str(e)}")


async def proxy_sse_stream(
    project_id: str,
    endpoint: str,
    path: str,
    request: Request,
    heartbeat_tracker: HeartbeatTracker,
) -> StreamingResponse:
    """
    Proxy SSE stream with heartbeat tracking.

    Args:
        project_id: Project identifier
        endpoint: Pod endpoint URL
        path: Request path
        request: Original request
        heartbeat_tracker: HeartbeatTracker instance

    Returns:
        StreamingResponse with SSE content
    """
    target_url = f"{endpoint}/api/projects/{project_id}/runs/{path}"
    if request.url.query:
        target_url += f"?{request.url.query}"

    # Track SSE connection
    heartbeat_tracker.on_sse_connect(project_id)

    async def stream_with_heartbeat():
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None)) as client:
                # Forward headers, but strip auth and browser-specific headers.
                # Cookies may contain non-ASCII values which cause httpx to raise an encoding error.
                headers = dict(request.headers)
                headers.pop("authorization", None)
                headers.pop("Authorization", None)
                headers.pop("host", None)
                headers.pop("cookie", None)
                headers.pop("Cookie", None)
                headers["X-Project-Id"] = project_id

                async with client.stream("GET", target_url, headers=headers) as response:
                    if response.status_code != 200:
                        logger.error(f"SSE stream failed: {response.status_code}")
                        yield b'data: {"error": "Stream failed"}\n\n'
                        return

                    async for chunk in response.aiter_bytes():
                        yield chunk
        except Exception as e:
            logger.error(f"SSE stream error: {e}")
            yield f'data: {{"error": "{str(e)}"}}\n\n'.encode()
        finally:
            heartbeat_tracker.on_sse_disconnect(project_id)
            logger.info(f"SSE disconnected for project {project_id}")

    return StreamingResponse(
        stream_with_heartbeat(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


