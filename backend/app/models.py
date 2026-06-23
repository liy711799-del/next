from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)


class ProjectCreateResponse(BaseModel):
    project_id: str


class ProjectListItem(BaseModel):
    project_id: str
    name: str
    created_at: str


class AuthLoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class AuthUserPublic(BaseModel):
    id: str
    username: str
    is_admin: bool = False
    is_active: bool = True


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


class ProjectPatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1)


class RunCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    dataset_dir: str | None = Field(default=None, description="Phase0占位：仅记录，不解析")


class RunCreateResponse(BaseModel):
    run_id: str
    llm_profile_id: str | None = None


class RunGetResponse(BaseModel):
    run_id: str
    project_id: str
    name: str
    status: str
    dataset_dir: str | None = None
    current_step: str | None = None
    llm_profile_id: str | None = None
    last_event_seq: int | None = None
    created_at: str | None = None


class RunPatchRequest(BaseModel):
    llm_profile_id: str | None = None
    name: str | None = Field(default=None, min_length=1)


class RunListItem(BaseModel):
    run_id: str
    name: str
    status: str
    llm_profile_id: str | None = None
    updated_at: str


class MessagePublic(BaseModel):
    id: str
    role: str
    type: str
    content_text: str | None = None
    content_ref: str | None = None
    token_count: int | None = None
    importance: str
    created_at: str


class LLMProfilePublic(BaseModel):
    id: str
    label: str
    base_url: str
    model: str
    temperature: float
    max_tokens: int | None = None


class TimelineEvent(BaseModel):
    type: Literal["token", "timeline_event", "run_status"] = "timeline_event"
    ts: datetime = Field(default_factory=datetime.utcnow)
    data: dict = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Execution Log (DB-first: derived from events table; tool execution replay)
# ---------------------------------------------------------------------------

class ProgressInfo(BaseModel):
    """Progress information for tool execution."""
    percent: float | None = None  # 0-100
    current: int | None = None
    total: int | None = None
    unit: str | None = None  # e.g., "lines", "files", "bytes"
    label: str | None = None  # e.g., "Processing files..."


class ExecutionLogItem(BaseModel):
    tool_call_id: str
    tool_name: str | None = None
    status: str | None = None  # running | finished | error | approval_required (UI-friendly)
    arguments: Any | None = None
    args_text: str | None = None  # Best-effort streaming args preview (from tool_call_args_delta)
    output: str | None = None  # Backward compatibility: concatenated log + stderr
    log: str | None = None  # Standard output channel
    stderr: str | None = None  # Error output channel
    progress: ProgressInfo | None = None  # Latest progress snapshot
    start_seq: int | None = None
    end_seq: int | None = None


class ExecutionLogResponse(BaseModel):
    project_id: str
    run_id: str
    since_seq: int
    limit: int
    include_output: bool
    items: list[ExecutionLogItem] = Field(default_factory=list)
    next_seq: int | None = None
    has_more: bool = False


# ---------------------------------------------------------------------------
# File Management
# ---------------------------------------------------------------------------

class FileMoveRequest(BaseModel):
    src_path: str
    dst_path: str


class FileDeleteRequest(BaseModel):
    path: str


class FileMkdirRequest(BaseModel):
    path: str


# Create an empty file (UTF-8 text). If the file exists, server may no-op.
class FileCreateRequest(BaseModel):
    path: str

