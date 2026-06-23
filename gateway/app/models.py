"""Data models - gateway API contracts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AuthLoginRequest(BaseModel):
    """对齐 IAM POST /api/v1/auth/login：tenantId 必填；account 与 username 二选一。"""

    model_config = ConfigDict(populate_by_name=True)

    tenant_id: str = Field(..., min_length=1, alias="tenantId")
    account: str | None = None
    username: str | None = None
    password: str = Field(..., min_length=1)


class AuthUserPublic(BaseModel):
    id: str
    username: str
    is_admin: bool = False
    is_active: bool = True
    tenant_id: str | None = None
    account_id: str | None = None
    account_role: str | None = None
    proj_role: str | None = None
    raw_token: str | None = None


class AuthLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUserPublic


class AdminCreateUserRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    is_admin: bool = False
    is_active: bool = True


class AdminUpdateUserRequest(BaseModel):
    is_admin: bool | None = None
    is_active: bool | None = None


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)


class ProjectCreateResponse(BaseModel):
    project_id: str


class ProjectListItem(BaseModel):
    project_id: str
    name: str
    created_at: str


class ProjectPatchRequest(BaseModel):
    name: str | None = None


class ProjectDetailResponse(BaseModel):
    project_id: str
    name: str
    created_at: str | None = None
    updated_at: str | None = None


class LLMProfilePublic(BaseModel):
    id: str
    label: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int | None = None
    protocol: Literal["openai", "anthropic"] = "openai"


class AddProjectMemberRequest(BaseModel):
    member_id: str = Field(..., min_length=1)


class AddFeishuLinkRequest(BaseModel):
    url: str = Field(..., min_length=1)


class FeishuLinkPreviewResponse(BaseModel):
    url: str
    title: str


class FeishuLinkResponse(BaseModel):
    link_id: str
    url: str
    title: str
    sync_status: str
    estimated_files: int = 0
    estimated_seconds: int = 0
    timeout_seconds: int = 0
    added_at: str | None = None
    file_items: list["FeishuFileItem"] = Field(default_factory=list)


class FeishuFileItem(BaseModel):
    token: str
    name: str
    type: str = "file"
    status: str = "pending"


class FeishuLinkStatusItem(BaseModel):
    link_id: str
    url: str
    title: str
    sync_status: str
    estimated_files: int = 0
    estimated_seconds: int = 0
    timeout_seconds: int = 0
    files_count: int = 0
    last_synced_at: str | None = None
    last_error: str | None = None
    sync_started_at: str | None = None
    file_items: list[FeishuFileItem] = Field(default_factory=list)


class FeishuSyncStatusResponse(BaseModel):
    global_sync_status: str
    links: list[FeishuLinkStatusItem]


class FeishuSyncRequest(BaseModel):
    link_id: str | None = None
    force: bool = False


class FeishuSyncFailedLink(BaseModel):
    link_id: str
    error: str


class FeishuSyncResultResponse(BaseModel):
    triggered: list[str]
    has_diff: bool
    changed_files: list[str]
    new_files: list[str] = []
    updated_files: list[str] = []
    failed_links: list[FeishuSyncFailedLink] = []
