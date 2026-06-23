from __future__ import annotations

import logging
import os
import signal
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path as _LogPath

# uvicorn --log-level only configures uvicorn.* loggers, not the app namespace.
# This ensures app.agentbase.runner INFO logs (▶/✓/✗ tool execution) appear in docker logs.
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:     %(name)s - %(message)s",
)

# ── Persistent log file ────────────────────────────────────────────────────────
# Write logs to a volume that survives container recreation.
# Priority: LOG_DIR env (set by gateway to /app/logs) > ATOMS_DATA_ROOT/logs fallback.
# On host: ${HOST_LOGS}/atoms-next-backend/backend.log  (rotated at 10 MB, keep 5 files)
_log_dir = _LogPath(
    os.environ.get("LOG_DIR")
    or str(_LogPath(os.environ.get("ATOMS_DATA_ROOT", "/app/.atoms_data")) / "logs")
)
try:
    _log_dir.mkdir(parents=True, exist_ok=True)
    _file_handler = RotatingFileHandler(
        str(_log_dir / "backend.log"),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8",
    )
    _file_handler.setLevel(logging.INFO)
    _file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s")
    )
    logging.getLogger().addHandler(_file_handler)
    logging.getLogger(__name__).info("📄 persistent log: %s/backend.log", _log_dir)
except Exception as _log_err:
    logging.getLogger(__name__).warning("⚠️  could not set up file log: %s", _log_err)

# ── SIGTERM handler ────────────────────────────────────────────────────────────
# Docker sends SIGTERM when it wants to stop/kill the container.
# Registered here for early startup coverage; uvicorn will override this with its own
# handler once the server starts. The lifespan handler below re-registers after uvicorn.
# NOTE: Do NOT call logging.shutdown() here — that closes all handlers permanently and
# makes any subsequent crash or SIGTERM invisible in logs. Flush only.
def _on_sigterm(signum: int, frame: object) -> None:
    logging.getLogger(__name__).warning(
        "☠️  SIGTERM received (pid=%d) — container is being stopped/recreated by Docker/gateway. "
        "This is NOT a Python crash. Context snapshot at termination is in backend.log.",
        os.getpid(),
    )
    for h in logging.getLogger().handlers:
        try:
            h.flush()
        except Exception:
            pass
    # Re-raise as default to let uvicorn proceed with graceful shutdown.
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    os.kill(os.getpid(), signal.SIGTERM)

signal.signal(signal.SIGTERM, _on_sigterm)

# ── Unhandled exception hook ────────────────────────────────────────────────
# Python unhandled exceptions bypass logging and go to stderr only.
# This hook writes the full traceback to backend.log before the process dies.
def _on_unhandled_exception(exc_type, exc_value, exc_tb) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return
    logging.getLogger(__name__).critical(
        "💥 Unhandled exception — process will exit",
        exc_info=(exc_type, exc_value, exc_tb),
    )

sys.excepthook = _on_unhandled_exception

from fastapi import FastAPI, File, Header, HTTPException, Query, UploadFile, Body, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse, FileResponse
from pydantic import BaseModel as _BaseModel
import uuid
from pathlib import Path as _Path
import sqlite3
import shutil
from typing import Any
import json
import time
import threading

from .db import db_store
from .db.store import _new_id
from .models import (
    RunCreateRequest,
    RunCreateResponse,
    RunGetResponse,
    RunPatchRequest,
    LLMProfilePublic,
    RunListItem,
    ExecutionLogResponse,
    FileMoveRequest,
    FileDeleteRequest,
    FileMkdirRequest,
    FileCreateRequest,
)
from .settings import settings, public_llm_profiles, get_llm_profiles, get_active_llm_profiles, set_runtime_profiles, LLMProfile as _LLMProfile
from .sse import stream_run_events
from .events import event_bus
from .agentbase.runner import run_chat_turn_async
from .agentbase.control_notice_state import dumps_control_notice_state
from .agentbase.run_queue import QueueItem, run_queue
from .agentbase.plan_confirm import confirm_active_plan, is_plan_confirm_intent
from .workspace.paths import ensure_workspace_layout, prefect_workspace_root
from .workspace.trash import (
    permanently_delete_trash_item,
    restore_trash_item,
    soft_delete_item,
)
from .workspace.jail import SecurityError, resolve_path
from .agentbase.tools.runtime import ToolError, ToolCall, tool_runtime


from contextlib import asynccontextmanager
import asyncio

@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Re-register SIGTERM handler AFTER uvicorn has overridden it.
    # uvicorn calls loop.add_signal_handler(SIGTERM, ...) during server startup,
    # which replaces any signal.signal() handler set at module import time.
    # By hooking here, our handler runs first, then yields to uvicorn's handler.
    _logger = logging.getLogger(__name__)
    loop = asyncio.get_event_loop()

    def _sigterm_log():
        _logger.warning(
            "☠️  SIGTERM received (pid=%d) — pod is being stopped by lifecycle controller or docker.",
            os.getpid(),
        )
        # Flush handlers to ensure the log line is written to disk immediately,
        # but do NOT call logging.shutdown() — that closes all handlers permanently
        # and makes any subsequent SIGTERM or crash invisible in logs.
        for h in logging.getLogger().handlers:
            try:
                h.flush()
            except Exception:
                pass

    loop.add_signal_handler(signal.SIGTERM, _sigterm_log)
    _logger.info("SIGTERM diagnostic handler registered (lifespan)")
    yield


app = FastAPI(title="ATOMS Backend", version="0.1.0", lifespan=_lifespan)

# Phase0：先放开本地联调；后续按 CORS_ORIGINS 收紧
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _verify_project_access(project_id: str, x_project_id: str | None) -> None:
    """Verify request is from Gateway for the correct project.

    In Pod isolation mode, Gateway has already verified ownership.
    We just need to ensure the project_id matches what Gateway validated.
    """
    if settings.project_id:
        # Pod isolation mode: only serve the configured project
        if project_id != settings.project_id:
            raise HTTPException(status_code=403, detail="project_mismatch")
    elif x_project_id:
        # Gateway mode: trust Gateway's validation
        if project_id != x_project_id:
            raise HTTPException(status_code=403, detail="project_mismatch")
    # If neither, allow access (local dev mode)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "app_env": settings.app_env,
        "llm": {
            "profiles_json_set": bool(getattr(settings, "llm_profiles_json", None)),
            "profiles_cloud_set": bool(settings.llm_profiles_json_cloud),
            "profiles_local_set": bool(settings.llm_profiles_json_local),
            "legacy_base_url_set": bool(getattr(settings, "llm_base_url", None)),
            "legacy_model": getattr(settings, "llm_model", None),
            "legacy_dashscope_api_key_set": bool(getattr(settings, "dashscope_api_key", None)),
            "default_profile_id_cloud": settings.llm_default_profile_id_cloud,
            "default_profile_id_local": settings.llm_default_profile_id_local,
            "default_profile_id": getattr(settings, "llm_default_profile_id", None),
            "active_profiles_count": len(get_active_llm_profiles() or {}),
        },
    }


@app.post("/api/projects/{project_id}/runs", response_model=RunCreateResponse)
def create_run(
    project_id: str,
    req: RunCreateRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
    x_owner_id: str | None = Header(default=None, alias="X-Owner-Id"),
):
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        db_store.ensure_project_record_if_missing(
            project_id=project_id,
            owner_id=(x_owner_id.strip() if x_owner_id else "") or "iam",
            display_name="Project",
        )
        r = db_store.create_run(project_id=project_id, name=req.name, dataset_dir=req.dataset_dir)
        return RunCreateResponse(run_id=r.run_id, llm_profile_id=getattr(r, "llm_profile_id", None))
    except KeyError:
        raise HTTPException(status_code=404, detail="project_not_found")


@app.get("/api/projects/{project_id}/runs", response_model=list[RunListItem])
def list_runs(
    project_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
    x_owner_id: str | None = Header(default=None, alias="X-Owner-Id"),
):
    _verify_project_access(project_id, x_project_id)
    ensure_workspace_layout(project_id)
    db_store.ensure_project_record_if_missing(
        project_id=project_id,
        owner_id=(x_owner_id.strip() if x_owner_id else "") or "iam",
        display_name="Project",
    )
    try:
        rows = db_store.list_runs(project_id=project_id, limit=limit)
        return [
            RunListItem(
                run_id=str(r["id"]),
                name=str(r["name"]),
                status=str(r["status"]),
                llm_profile_id=r.get("llm_profile_id"),
                updated_at=str(r["updated_at"]),
            )
            for r in rows
        ]
    except KeyError:
        raise HTTPException(status_code=404, detail="project_not_found")


@app.get("/api/llm/profiles", response_model=list[LLMProfilePublic])
def api_llm_profiles():
    return [LLMProfilePublic.model_validate(x) for x in public_llm_profiles()]


@app.get("/api/projects/{project_id}/runs/{run_id}", response_model=RunGetResponse)
def api_get_run(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    try:
        r = db_store.get_run(project_id=project_id, run_id=run_id)
        return RunGetResponse(
            run_id=str(r["id"]),
            project_id=str(r["project_id"]),
            name=str(r["name"]),
            status=str(r["status"]),
            dataset_dir=r.get("dataset_dir"),
            current_step=r.get("current_step"),
            llm_profile_id=r.get("llm_profile_id"),
            last_event_seq=int(r.get("last_event_seq") or 0),
            created_at=str(r.get("created_at") or "") or None,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="run_not_found")


@app.patch("/api/projects/{project_id}/runs/{run_id}", response_model=RunGetResponse)
def api_patch_run(
    project_id: str,
    run_id: str,
    req: RunPatchRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    # Supports llm_profile_id + name.
    if req.llm_profile_id is not None:
        profiles = get_active_llm_profiles()
        if req.llm_profile_id not in profiles:
            raise HTTPException(status_code=400, detail="invalid_llm_profile_id")
        try:
            db_store.set_run_llm_profile(project_id=project_id, run_id=run_id, llm_profile_id=req.llm_profile_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="run_not_found")
    if req.name is not None:
        try:
            db_store.set_run_name(project_id=project_id, run_id=run_id, name=req.name)
        except KeyError:
            raise HTTPException(status_code=404, detail="run_not_found")
    return api_get_run(project_id=project_id, run_id=run_id, x_project_id=x_project_id)


@app.delete("/api/projects/{project_id}/runs/{run_id}")
def api_delete_run(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    try:
        db_store.delete_run(project_id=project_id, run_id=run_id)
        return {"ok": True}
    except KeyError:
        raise HTTPException(status_code=404, detail="run_not_found")


@app.get("/api/projects/{project_id}/runs/{run_id}/turns")
def api_list_turns(
    project_id: str,
    run_id: str,
    include_superseded: bool = Query(default=False),
    limit: int = Query(default=200, ge=1, le=1000),
    before: str | None = Query(default=None),
    before_id: str | None = Query(default=None),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    try:
        return db_store.list_turns_with_parts(
            project_id=project_id,
            run_id=run_id,
            include_superseded=include_superseded,
            limit=limit,
            before=before,
            before_id=before_id,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="run_not_found")


@app.get("/api/projects/{project_id}/runs/{run_id}/turns/{turn_id}")
def api_get_turn(
    project_id: str,
    run_id: str,
    turn_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    try:
        return db_store.get_turn_with_parts(project_id=project_id, turn_id=turn_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="turn_not_found")



@app.get("/api/projects/{project_id}/runs/{run_id}/stream")
def stream_run(
    project_id: str,
    run_id: str,
    since_seq: int = Query(default=0, ge=0),
    last_event_id: str | None = None,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    # NOTE: Phase0/1/2 store is in-memory and can be wiped by dev reload.
    # For UI perception/browsing, treat the filesystem workspace as the source of truth.
    # If run workspace doesn't exist yet, still allow streaming (it will create outputs).

    _verify_project_access(project_id, x_project_id)

    # Root fix: prefer SSE Last-Event-ID for replay; fall back to query param.
    if last_event_id:
        try:
            since_seq = max(since_seq, int(last_event_id))
        except Exception:
            pass

    return StreamingResponse(
        stream_run_events(project_id=project_id, run_id=run_id, since_seq=since_seq),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/projects/{project_id}/runs/{run_id}/events")
def api_list_events(
    project_id: str,
    run_id: str,
    kind: str | None = Query(default=None),
    since_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=5000, ge=1, le=10000),
    cursor: int | None = Query(default=None),
    direction: str = Query(default="after", pattern="^(before|after)$"),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    if kind:
        return db_store.list_events_by_kind(project_id=project_id, run_id=run_id, kind=kind, since_seq=since_seq, limit=limit)
    return db_store.list_events(
        project_id=project_id, 
        run_id=run_id, 
        since_seq=since_seq, 
        limit=limit,
        cursor=cursor,
        direction=direction,
    )


@app.post("/api/projects/{project_id}/runs/{run_id}/input")
def api_run_input(
    project_id: str,
    run_id: str,
    payload: dict,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    text = ""
    confirm_plan = False
    if isinstance(payload, dict):
        text = str(payload.get("text") or payload.get("goal") or payload.get("message") or "")
        confirm_plan = payload.get("confirm_plan") is True

    if confirm_plan or is_plan_confirm_intent(text):
        confirm_active_plan(project_id=project_id, run_id=run_id)

    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    # Pre-allocate user_turn_id; turn is persisted to DB only when RunQueue dequeues.
    user_turn_id = _new_id("turn")
    queue_position = run_queue.enqueue(
        QueueItem(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            user_turn_id=user_turn_id,
            user_text=text,
            kind="input",
        )
    )
    return {"ok": True, "enqueued": True, "user_turn_id": user_turn_id, "queue_position": queue_position}


# ---------------------------------------------------------------------------
# LangGraph 编排：AutoML 9-Phase 流水线（混合架构）
# 流程控制（顺序/6-7-8 分层循环/Phase 8 异步等待/断点续跑/动态停机）由图保证；
# 每个 phase node 内部仍跑现有 ATOMS agent，复用同一 run 的 SSE 事件契约（前端零改动）。
# ---------------------------------------------------------------------------
@app.post("/api/projects/{project_id}/runs/{run_id}/pipeline/start")
def api_pipeline_start(
    project_id: str,
    run_id: str,
    payload: dict,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    try:
        from .orchestration.service import pipeline_service
    except ModuleNotFoundError as e:
        raise HTTPException(
            status_code=503,
            detail=f"orchestration_dependency_missing:{e.name} — 请在项目根目录运行 make install 或 uv sync 后重启后端",
        ) from e

    task_desc = ""
    state_kwargs: dict = {}
    if isinstance(payload, dict):
        task_desc = str(payload.get("task_desc") or payload.get("text") or payload.get("goal") or "")
        for k in (
            "max_layers", "max_retries_per_layer", "max_total_trials",
            "max_wall_time_s", "job_timeout_s", "auto_confirm",
        ):
            if k in payload and payload[k] is not None:
                state_kwargs[k] = payload[k]

    return pipeline_service.start(
        project_id=project_id, run_id=run_id, task_desc=task_desc, **state_kwargs
    )


@app.post("/api/projects/{project_id}/runs/{run_id}/pipeline/resume")
def api_pipeline_resume(
    project_id: str,
    run_id: str,
    payload: dict,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """外部监控在 Phase 8 job 终态后唤醒图，回填 job 产物。

    payload 形如：{"passed": true, "metrics": {...}, "best_config": {...}}。
    """
    _verify_project_access(project_id, x_project_id)
    from .orchestration.service import pipeline_service

    resume_value = payload if isinstance(payload, dict) else {}
    return pipeline_service.resume(
        project_id=project_id, run_id=run_id, resume_value=resume_value
    )


@app.get("/api/projects/{project_id}/runs/{run_id}/pipeline/state")
def api_pipeline_state(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    from .orchestration.service import pipeline_service

    try:
        return pipeline_service.get_state(project_id=project_id, run_id=run_id)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"pipeline_state_error: {e}")


@app.post("/api/projects/{project_id}/runs/{run_id}/stop")
def api_run_stop(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Request the current generation to stop (DB-first).
    Does not close SSE; runner aborts with Ctrl+C semantics and ends the message with finish_reason=interrupted.
    """
    _verify_project_access(project_id, x_project_id)
    try:
        db_store.request_run_cancel(project_id=project_id, run_id=run_id)
        # Low-latency in-process interrupt (Ctrl+C semantics).
        try:
            from .agentbase.cancel_guard import cancel_guard
            cancel_guard.request_cancel(project_id=project_id, run_id=run_id)
        except Exception:
            pass
        # Durable interrupt fact: write a control turn so resume/replay can detect it.
        try:
            thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
            ctrl_turn_id = _new_id("turn")
            db_store.create_turn(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                role="system",
                kind="control",
                turn_id=ctrl_turn_id,
                status="done",
                finish_reason="stop_requested",
            )
            db_store.create_part(
                project_id=project_id,
                turn_id=ctrl_turn_id,
                part_seq=1,
                type="control_notice",
                content_text="stop_requested_by_user",
                state_json=dumps_control_notice_state(
                    notice_kind="stop_signal",
                    finish_reason="stop_requested",
                ),
            )
        except Exception:
            pass
        # Directly flip status so orphan runs (no live thread) are cleaned up
        # immediately. If a live thread is still running it will also set status
        # when it catches RunCancelledError — setting it twice is harmless.
        try:
            # Keep current_step untouched on user stop.
            # Active plan remains the single source of truth for CheckPlan/resume.
            db_store.set_run_status(project_id=project_id, run_id=run_id, status="interrupted")
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="run_status_changed",
                payload={"status": "interrupted"},
            )
        except Exception:
            pass
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="agent_stop_requested",
                payload={"project_id": project_id, "run_id": run_id},
            )
        except Exception:
            pass
        return {"ok": True}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"internal_error: {str(e)}")


@app.post("/api/projects/{project_id}/runs/{run_id}/retry")
def api_run_retry(
    project_id: str,
    run_id: str,
    payload: dict | None = None,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Turn-level retry:
    - Does NOT create a new user turn.
    - Re-runs anchored at a specified (or latest) user turn.
    - New assistant turn supersedes the old one at the turn layer.
    """
    _verify_project_access(project_id, x_project_id)
    try:
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        anchor_turn_id: str | None = None
        user_text: str = ""

        if isinstance(payload, dict) and payload.get("anchor_user_turn_id"):
            anchor_turn_id = str(payload["anchor_user_turn_id"]).strip() or None

        if anchor_turn_id:
            t = db_store.get_turn(project_id=project_id, turn_id=anchor_turn_id)
            if str(t.get("role")) != "user":
                raise HTTPException(status_code=400, detail="invalid_anchor_user_turn_id")
            parts = db_store.list_parts(project_id=project_id, turn_id=anchor_turn_id)
            text_parts = [p for p in parts if p.get("type") == "text"]
            user_text = str(text_parts[0].get("content_text") or "") if text_parts else ""
        else:
            # Fall back to latest user turn.
            turns = db_store.list_turns(project_id=project_id, run_id=run_id, include_superseded=False)
            user_turns = [t for t in turns if t.get("role") == "user"]
            if not user_turns:
                raise HTTPException(status_code=400, detail="no_user_turn_to_retry")
            latest_user = user_turns[-1]
            anchor_turn_id = str(latest_user["id"])
            parts = db_store.list_parts(project_id=project_id, turn_id=anchor_turn_id)
            text_parts = [p for p in parts if p.get("type") == "text"]
            user_text = str(text_parts[0].get("content_text") or "") if text_parts else ""

        # Find the latest non-superseded assistant turn to supersede.
        old_asst = db_store.get_latest_assistant_turn(project_id=project_id, thread_id=thread_id)
        retry_supersedes_turn_id = str(old_asst["id"]) if old_asst else None

        queue_position = run_queue.enqueue(
            QueueItem(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                user_turn_id=anchor_turn_id,
                user_text=user_text,
                kind="retry",
                retry_supersedes_turn_id=retry_supersedes_turn_id,
            )
        )
        return {
            "ok": True,
            "enqueued": True,
            "anchor_user_turn_id": anchor_turn_id,
            "retry_supersedes_turn_id": retry_supersedes_turn_id,
            "queue_position": queue_position,
        }
    except HTTPException:
        raise
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"internal_error: {str(e)}")


@app.get("/api/projects/{project_id}/runs/{run_id}/queue")
def api_run_queue_list(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    return {"items": run_queue.list_pending(project_id=project_id, run_id=run_id)}


@app.delete("/api/projects/{project_id}/runs/{run_id}/queue/{user_turn_id}")
def api_run_queue_delete(
    project_id: str,
    run_id: str,
    user_turn_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    removed, reason = run_queue.cancel_pending(project_id=project_id, run_id=run_id, user_turn_id=user_turn_id)
    return {"ok": True, "removed": removed, "reason": reason}


# --- HITL approvals (Phase HITL 0.1) ---


def _resume_anchor_is_current(
    *,
    resume_user_turn_id: str,
    user_turns: list[dict],
    pending_items: list[dict],
) -> bool:
    """
    Return True only when resuming the approval-paused task is still the user's
    latest intent (no newer user turn in DB, no queued user input).
    """
    anchor = str(resume_user_turn_id or "").strip()
    if not anchor:
        return False
    if not user_turns:
        return True
    latest_user_id = str(user_turns[-1].get("id") or "")
    if latest_user_id and latest_user_id != anchor:
        return False
    for item in pending_items:
        if str(item.get("kind") or "") != "input":
            continue
        queued_id = str(item.get("user_turn_id") or "")
        if queued_id and queued_id != anchor:
            return False
    return True


@app.post("/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve")
def api_approve_tool_call(
    project_id: str,
    run_id: str,
    approval_id: str,
    payload: dict | None = None,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Approve a pending change (DB-first). Physically applies the stashed content
    to the disk and injects a confirmation message to the chat history.

    演进评估（保持单事实源、不叠并行状态机）: 若 HTTP 延迟主要来自 execute_approval_decision 内重 IO，
    可将「决策落库 + 标记 executed」与「物理执行」拆分为：先快速返回 + SSE part_state_changed /
    tool_call_result 推进 UI；幂等仍依赖现有 approval 行与 already_executed。见前端 tool_approval_decided
    消费与 DB-first refresh。
    """
    _verify_project_access(project_id, x_project_id)
    decided_by = None
    if isinstance(payload, dict) and payload.get("decided_by"):
        decided_by = str(payload.get("decided_by") or "")
    # HITL v4: system decision API (exec + fill tool_result + resume).
    try:
        appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
        if str(appr.get("run_id") or "") != str(run_id):
            raise HTTPException(status_code=404, detail="approval_not_found")

        tool_call_id = str(appr.get("tool_call_id") or "")
        assistant_message_id = appr.get("assistant_message_id")
        tool_name = str(appr.get("tool_name") or "")
        args_dict = appr.get("arguments") or {}
        part_id = str(appr.get("part_id") or "")
        assistant_turn_id_for_resume = str(appr.get("turn_id") or "")

        # 1) Publish tool_call_started (replay backbone)
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_started",
                payload={"tool_call_id": tool_call_id, "tool_name": tool_name, "arguments": args_dict, "message_id": assistant_message_id},
            )
        except Exception:
            pass

        # 2) Execute
        result_obj = tool_runtime.execute_approval_decision(
            project_id=project_id,
            run_id=run_id,
            approval_id=approval_id,
            decision="APPROVED",
            decided_by=decided_by,
        )

        # 3) Publish tool_call_result
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_result",
                payload={"tool_call_id": tool_call_id, "tool_name": tool_name, "result": result_obj, "message_id": assistant_message_id},
            )
        except Exception:
            pass

        # 4) Update part state + canonical SSE (same as runner path). Idempotent approve must not
        #    overwrite a real tool result with {already_executed: true}.
        already_executed = bool(result_obj.get("already_executed"))
        if part_id and not already_executed:
            part_state = {
                "status": "done",
                "tool_name": tool_name,
                "arguments": args_dict,
                "result": result_obj,
                "approval_id": approval_id,
            }
            try:
                db_store.update_part_state(
                    project_id=project_id,
                    part_id=part_id,
                    state_json=json.dumps(part_state, ensure_ascii=False),
                )
                try:
                    event_bus.publish(
                        project_id=project_id,
                        run_id=run_id,
                        kind="part_state_changed",
                        payload={
                            "turn_id": assistant_turn_id_for_resume,
                            "part_id": part_id,
                            "type": "tool_call",
                            "tool_call_id": tool_call_id,
                            "state": part_state,
                        },
                    )
                except Exception:
                    pass
            except Exception:
                pass

        # 5) Notify UI that approval is decided
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_approval_decided",
                payload={
                    "approval_id": approval_id,
                    "status": "executed",
                    "tool_call_id": tool_call_id,
                    "tool_name": tool_name,
                    "message_id": assistant_message_id,
                },
            )
        except Exception:
            pass

        # 6) Resume agent on the SAME assistant turn (skip when idempotent re-approve).
        if already_executed:
            return {"ok": True, "result": result_obj}

        resume_user_turn_id = ""
        if assistant_turn_id_for_resume:
            try:
                resume_turn = db_store.get_turn(project_id=project_id, turn_id=assistant_turn_id_for_resume)
                resume_user_turn_id = str(resume_turn.get("anchor_turn_id") or "")
            except Exception:
                pass

        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        user_turns = [
            t for t in db_store.list_turns(project_id=project_id, run_id=run_id, include_superseded=False)
            if str(t.get("role") or "") == "user"
        ]
        pending_items = run_queue.list_pending(project_id=project_id, run_id=run_id)
        should_resume = (
            bool(assistant_turn_id_for_resume)
            and bool(resume_user_turn_id)
            and _resume_anchor_is_current(
                resume_user_turn_id=resume_user_turn_id,
                user_turns=user_turns,
                pending_items=pending_items,
            )
        )

        if not should_resume:
            try:
                db_store.set_run_status(project_id=project_id, run_id=run_id, status="idle")
                event_bus.publish(
                    project_id=project_id,
                    run_id=run_id,
                    kind="run_status_changed",
                    payload={"status": "idle"},
                )
            except Exception:
                pass
            return {"ok": True, "result": result_obj, "resumed": False}

        # Show running immediately while the resume thread starts (matches runner UX).
        try:
            db_store.set_run_status(project_id=project_id, run_id=run_id, status="running")
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="run_status_changed",
                payload={"status": "running"},
            )
        except Exception:
            pass

        def _bg_resume() -> None:
            try:
                fut = run_queue.schedule_coroutine(
                    run_chat_turn_async(
                        project_id=project_id,
                        run_id=run_id,
                        thread_id=thread_id,
                        user_turn_id=resume_user_turn_id,
                        user_text="",
                        continue_assistant_turn_id=assistant_turn_id_for_resume,
                    )
                )
                fut.result()
            except Exception:
                return
            finally:
                try:
                    current = db_store.get_run(project_id=project_id, run_id=run_id)
                    if str(current.get("status") or "") == "running":
                        db_store.set_run_status(project_id=project_id, run_id=run_id, status="idle")
                        event_bus.publish(
                            project_id=project_id,
                            run_id=run_id,
                            kind="run_status_changed",
                            payload={"status": "idle"},
                        )
                except Exception:
                    pass

        threading.Thread(target=_bg_resume, daemon=True).start()
        return {"ok": True, "result": result_obj, "resumed": True}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/reject")
def api_reject_tool_call(
    project_id: str,
    run_id: str,
    approval_id: str,
    payload: dict | None = None,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    _verify_project_access(project_id, x_project_id)
    decided_by = None
    if isinstance(payload, dict) and payload.get("decided_by"):
        decided_by = str(payload.get("decided_by") or "")
    # HITL v4: reject + fill tool_result (no auto-resume).
    try:
        appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
        if str(appr.get("run_id") or "") != str(run_id):
            raise HTTPException(status_code=404, detail="approval_not_found")

        tool_call_id = str(appr.get("tool_call_id") or "")
        assistant_message_id = appr.get("assistant_message_id")
        tool_name = str(appr.get("tool_name") or "")
        args_dict = appr.get("arguments") or {}
        part_id = str(appr.get("part_id") or "")
        assistant_turn_id_seal = str(appr.get("turn_id") or "")

        result_obj = tool_runtime.execute_approval_decision(
            project_id=project_id,
            run_id=run_id,
            approval_id=approval_id,
            decision="REJECTED",
            decided_by=decided_by,
        )

        # Publish tool_call_result so DB-first execution log can close out any running evidence.
        # (Reject does not execute, but it does finalize the tool call.)
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_result",
                payload={"tool_call_id": tool_call_id, "tool_name": tool_name, "result": result_obj, "message_id": assistant_message_id},
            )
        except Exception:
            pass

        # Update part state + canonical SSE (same contract as approve path)
        if part_id:
            rej_state = {
                "status": "rejected",
                "tool_name": tool_name,
                "arguments": args_dict,
                "result": result_obj,
                "approval_id": approval_id,
            }
            try:
                db_store.update_part_state(
                    project_id=project_id,
                    part_id=part_id,
                    state_json=json.dumps(rej_state, ensure_ascii=False),
                )
                try:
                    event_bus.publish(
                        project_id=project_id,
                        run_id=run_id,
                        kind="part_state_changed",
                        payload={
                            "turn_id": assistant_turn_id_seal,
                            "part_id": part_id,
                            "type": "tool_call",
                            "tool_call_id": tool_call_id,
                            "state": rej_state,
                        },
                    )
                except Exception:
                    pass
            except Exception:
                pass

        if assistant_turn_id_seal:
            try:
                db_store.update_turn_status(
                    project_id=project_id,
                    turn_id=assistant_turn_id_seal,
                    status="done",
                    finish_reason="user_rejected",
                )
                event_bus.publish(
                    project_id=project_id,
                    run_id=run_id,
                    kind="turn_finished",
                    payload={
                        "turn_id": assistant_turn_id_seal,
                        "status": "done",
                        "finish_reason": "user_rejected",
                    },
                )
            except Exception:
                pass

        # Notify UI (both specific rejected and generic decided)
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_approval_rejected",
                payload={"approval_id": approval_id, "tool_call_id": tool_call_id, "tool_name": tool_name, "message_id": assistant_message_id},
            )
        except Exception:
            pass
        try:
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_approval_decided",
                payload={"approval_id": approval_id, "status": "rejected", "tool_call_id": tool_call_id, "tool_name": tool_name, "message_id": assistant_message_id},
            )
        except Exception:
            pass

        # Rejection requires human intervention; transition back to idle so the
        # user can provide new guidance for the next step.
        try:
            db_store.set_run_status(project_id=project_id, run_id=run_id, status="idle")
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="run_status_changed",
                payload={"status": "idle"},
            )
        except Exception:
            pass
        return {"ok": True}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _map_fs_error(e)


@app.get("/api/projects/{project_id}/runs/{run_id}/approvals")
def api_list_approvals(
    project_id: str,
    run_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    List all tool approvals for a given run (DB-first snapshot).
    """
    _verify_project_access(project_id, x_project_id)
    try:
        return db_store.list_tool_approvals(project_id=project_id, run_id=run_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Filesystem APIs (Phase FE 2.1) ---
def _map_fs_error(e: Exception) -> HTTPException:
    if isinstance(e, SecurityError):
        return HTTPException(status_code=403, detail=str(e))
    if isinstance(e, ToolError):
        return HTTPException(status_code=400, detail=str(e))
    return HTTPException(status_code=500, detail="internal_error")


@app.post("/api/projects/{project_id}/files/upload")
async def api_upload_files(
    request: Request,
    project_id: str,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Batch upload into workspace/input/raw.
    Returns: { files: [{ filename, path, size }] }
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
    except Exception:
        raise HTTPException(status_code=404, detail="project_not_found")

    out_items: list[dict[str, Any]] = []

    form = await request.form(max_files=5000, max_fields=5000)
    files = form.getlist("files")
    paths_raw = form.get("paths")

    if not isinstance(paths_raw, str):
        raise HTTPException(status_code=400, detail="missing_paths")

    try:
        path_list = json.loads(paths_raw)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid_paths_json")

    if not isinstance(path_list, list):
        raise HTTPException(status_code=400, detail="invalid_paths_json")

    if len(path_list) != len(files):
        raise HTTPException(status_code=400, detail="paths_length_mismatch")

    for i, f in enumerate(files):
        # Determine effective path/filename
        raw_path = path_list[i] if isinstance(path_list[i], str) else f.filename or "file"

        # Sanitize: prevent path traversal
        # 1. replace backslashes with forward slashes for consistency
        clean_path = raw_path.replace("\\", "/")
        # 2. strip leading slashes
        clean_path = clean_path.lstrip("/")
        
        # 3. check for '..' components
        if ".." in clean_path.split("/"):
             # Fallback to flat filename if traversal detected
             clean_path = _Path(clean_path).name

        rel_path = f"input/raw/{clean_path}"
        try:
            target = resolve_path(project_id=project_id, input_path=rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = await f.read()
            target.write_bytes(data)
            out_items.append({"filename": _Path(clean_path).name, "path": rel_path, "size": len(data)})
        except Exception as e:
            raise _map_fs_error(e)
        finally:
            try:
                await f.close()
            except Exception:
                pass
    return {"files": out_items}


def _tree_node(*, project_id: str, base: _Path, root: _Path, max_nodes: int, out_count: list[int]) -> dict[str, Any]:
    # out_count is a single-item list acting as mutable int
    rel = str(base.relative_to(root)) if base != root else ""
    node = {
        "name": base.name if base != root else "/",
        "path": ("/" + rel) if rel else "/",
        "type": "dir" if base.is_dir() else "file",
    }
    if not base.is_dir():
        return node
    children: list[dict[str, Any]] = []
    try:
        entries = sorted(base.iterdir(), key=lambda p: (not p.is_dir(), p.name))
    except Exception:
        node["children"] = []
        return node
    for p in entries:
        if out_count[0] >= max_nodes:
            break
        if p.name.startswith("."):
            continue
        out_count[0] += 1
        children.append(_tree_node(project_id=project_id, base=p, root=root, max_nodes=max_nodes, out_count=out_count))
    node["children"] = children
    return node


@app.get("/api/projects/{project_id}/files/tree")
def api_files_tree(
    project_id: str,
    path: str = Query(default="/"),
    max_nodes: int = Query(default=800, ge=10, le=5000),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Read-only: returns a directory tree rooted at `path` under workspace.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        root = resolve_path(project_id=project_id, input_path=path)
        if not root.exists():
            raise ToolError("path_not_found")
        # tree root must be a dir
        if root.is_file():
            return _tree_node(project_id=project_id, base=root, root=root, max_nodes=max_nodes, out_count=[0])
        return _tree_node(project_id=project_id, base=root, root=root, max_nodes=max_nodes, out_count=[0])
    except Exception as e:
        raise _map_fs_error(e)


# Raw binary file API max size (Office reports can be large).
_RAW_MAX_BYTES = 50 * 1024 * 1024

# Office (OOXML) media types that mimetypes may not know on all platforms.
_OFFICE_MEDIA_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xlsm": "application/vnd.ms-excel.sheet.macroEnabled.12",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".doc": "application/msword",
    ".xls": "application/vnd.ms-excel",
    ".ppt": "application/vnd.ms-powerpoint",
}


def _guess_media_type(p: _Path) -> str:
    import mimetypes

    suffix = p.suffix.lower()
    if suffix in _OFFICE_MEDIA_TYPES:
        return _OFFICE_MEDIA_TYPES[suffix]
    return mimetypes.guess_type(p.name)[0] or "application/octet-stream"


@app.get("/api/projects/{project_id}/files/raw")
def api_files_raw(
    project_id: str,
    path: str = Query(...),
    disposition: str = Query(default="inline"),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Read-only: stream raw workspace binary bytes for in-browser preview (docx/xlsx/pdf/image)
    or one-click download.
    - disposition=inline (default): for browser-native / JS-rendered preview.
    - disposition=attachment: sets Content-Disposition so the browser saves the file.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        p = resolve_path(project_id=project_id, input_path=path)
        if not p.exists() or not p.is_file():
            raise HTTPException(status_code=404, detail="file_not_found")
        size = p.stat().st_size
        if size > _RAW_MAX_BYTES:
            raise HTTPException(status_code=400, detail="file_too_large")

        media_type = _guess_media_type(p)
        headers: dict[str, str] = {}
        if str(disposition).lower() == "attachment":
            # RFC 5987 filename* for unicode (Chinese) names; ASCII fallback filename.
            from urllib.parse import quote

            ascii_name = p.name.encode("ascii", "ignore").decode("ascii") or "download"
            headers["Content-Disposition"] = (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(p.name)}"
            )
        return Response(content=p.read_bytes(), media_type=media_type, headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        raise _map_fs_error(e)


@app.get("/api/projects/{project_id}/files/content")
def api_files_content(
    project_id: str,
    path: str = Query(...),
    offset: int | None = Query(default=None, ge=1),
    limit: int | None = Query(default=None, ge=1, le=5000),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Read-only: returns file content (UTF-8 text). Supports line slicing via offset/limit.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        p = resolve_path(project_id=project_id, input_path=path)
        from .agentbase.tools.runtime import _read_text_with_meta

        # For API/UI, we allow larger chunks than the default tool truncation
        res = _read_text_with_meta(p, offset=offset, limit=limit, max_chars=1024 * 1024)
        return {
            "path": path,
            "content": res["content"],
            "total_lines": res["total_lines"],
            "total_bytes": res["total_bytes"],
            "is_truncated": res["is_truncated"],
        }
    except Exception as e:
        raise _map_fs_error(e)


@app.put("/api/projects/{project_id}/files/content")
def api_save_file_content(
    project_id: str,
    path: str = Query(...),
    content: str = Body(..., embed=True),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Write: saves file content (UTF-8 text) to the project workspace.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        p = resolve_path(project_id=project_id, input_path=path)
        p.write_text(content, encoding="utf-8")
        return {"path": path, "status": "ok"}
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/move")
def api_move_file(
    project_id: str,
    req: FileMoveRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Move or rename a file/directory.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        src = resolve_path(project_id=project_id, input_path=req.src_path)
        dst = resolve_path(project_id=project_id, input_path=req.dst_path)
        
        if not src.exists():
            raise HTTPException(status_code=404, detail="source_not_found")
        
        # Ensure parent of dst exists
        dst.parent.mkdir(parents=True, exist_ok=True)
        
        shutil.move(str(src), str(dst))
        return {"src": req.src_path, "dst": req.dst_path, "status": "ok"}
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/delete")
def api_delete_file(
    project_id: str,
    req: FileDeleteRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Soft delete: move to archive/trash.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        return soft_delete_item(project_id=project_id, input_path=req.path)
    except HTTPException:
        raise
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/archive/restore")
def api_restore_archive_file(
    project_id: str,
    req: FileDeleteRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """从回收站还原到删除前路径（无元数据时还原到 /archive/restored/）。"""
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        return restore_trash_item(project_id=project_id, input_path=req.path)
    except HTTPException:
        raise
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/archive/permanent_delete")
def api_permanently_delete_archive_file(
    project_id: str,
    req: FileDeleteRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """从回收站物理删除文件/目录。"""
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        return permanently_delete_trash_item(project_id=project_id, input_path=req.path)
    except HTTPException:
        raise
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/mkdir")
def api_mkdir(
    project_id: str,
    req: FileMkdirRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Create a directory.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        p = resolve_path(project_id=project_id, input_path=req.path)
        p.mkdir(parents=True, exist_ok=True)
        return {"path": req.path, "status": "ok"}
    except Exception as e:
        raise _map_fs_error(e)


@app.post("/api/projects/{project_id}/files/create")
def api_create_file(
    project_id: str,
    req: FileCreateRequest,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Create an empty UTF-8 text file.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        ensure_workspace_layout(project_id)
        p = resolve_path(project_id=project_id, input_path=req.path)

        # Ensure parent exists
        p.parent.mkdir(parents=True, exist_ok=True)

        if p.exists():
            if p.is_dir():
                raise ToolError("path_is_directory")
            return {"path": req.path, "status": "exists"}

        p.write_text("", encoding="utf-8")
        return {"path": req.path, "status": "ok"}
    except Exception as e:
        raise _map_fs_error(e)


def _resolve_under_root(root: _Path, input_path: str) -> _Path:
    rel = (input_path or "").strip().lstrip("/")
    if not rel:
        return root
    target = (root / rel).resolve()
    root_resolved = root.resolve()
    if not str(target).startswith(str(root_resolved)):
        raise ToolError("path_traversal")
    return target


@app.get("/api/projects/{project_id}/prefect-files/tree")
def api_prefect_files_tree(
    project_id: str,
    path: str = Query(default="/"),
    max_nodes: int = Query(default=800, ge=10, le=5000),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """OUTPUTS 树。prefect_workspace 不存在时返回空目录节点（非 404）。"""
    try:
        _verify_project_access(project_id, x_project_id)
        root = prefect_workspace_root(project_id)
        if not root.exists():
            return {"name": "/", "path": "/", "type": "dir", "children": []}
        target = _resolve_under_root(root, path)
        if not target.exists():
            raise ToolError("path_not_found")
        return _tree_node(
            project_id=project_id, base=target, root=root, max_nodes=max_nodes, out_count=[0],
        )
    except Exception as e:
        raise _map_fs_error(e)


@app.get("/api/projects/{project_id}/prefect-files/content")
def api_prefect_files_content(
    project_id: str,
    path: str = Query(...),
    offset: int | None = Query(default=None, ge=1),
    limit: int | None = Query(default=None, ge=1, le=5000),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """OUTPUTS 文本预览（行切片同 /files/content）。"""
    try:
        _verify_project_access(project_id, x_project_id)
        root = prefect_workspace_root(project_id)
        if not root.exists():
            raise ToolError("path_not_found")
        p = _resolve_under_root(root, path)
        from .agentbase.tools.runtime import _read_text_with_meta

        res = _read_text_with_meta(p, offset=offset, limit=limit, max_chars=1024 * 1024)
        return {
            "path": path,
            "content": res["content"],
            "total_lines": res["total_lines"],
            "total_bytes": res["total_bytes"],
            "is_truncated": res["is_truncated"],
        }
    except Exception as e:
        raise _map_fs_error(e)


@app.get("/api/projects/{project_id}/prefect-files/download")
def api_prefect_files_download(
    project_id: str,
    path: str = Query(...),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """OUTPUTS 单文件下载。"""
    import urllib.parse as _urlparse

    try:
        _verify_project_access(project_id, x_project_id)
        root = prefect_workspace_root(project_id)
        if not root.exists():
            raise HTTPException(status_code=404, detail="path_not_found")
        p = _resolve_under_root(root, path)
        if not p.exists():
            raise HTTPException(status_code=404, detail="path_not_found")
        if p.is_dir():
            raise HTTPException(status_code=400, detail="directory_download_not_supported")
        name = p.name
        ascii_fallback = name.encode("ascii", errors="replace").decode("ascii").replace("?", "_")
        encoded = _urlparse.quote(name, safe="")
        cd = f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"
        return FileResponse(
            p,
            media_type="application/octet-stream",
            headers={"Content-Disposition": cd},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise _map_fs_error(e)


@app.get("/api/projects/{project_id}/files/download")
def api_files_download(
    project_id: str,
    path: str = Query(...),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """工作区文件下载（attachment；与 files/raw?disposition=attachment 同语义）。"""
    return api_files_raw(
        project_id=project_id,
        path=path,
        disposition="attachment",
        x_project_id=x_project_id,
    )


# --- Execution Log APIs (DB-first: derived from events table) ---
@app.get("/api/projects/{project_id}/runs/{run_id}/execution_log", response_model=ExecutionLogResponse)
def api_get_execution_log(
    project_id: str,
    run_id: str,
    since_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=5000, ge=1, le=20000),
    include_output: bool = Query(default=True),
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Derive a tool execution log from the events table.
    This is the simplest DB-first source of truth for Action Island / CrystalTrace.
    """
    try:
        _verify_project_access(project_id, x_project_id)
        # Ensure run exists (otherwise list_events would silently return []).
        _ = db_store.get_run(project_id=project_id, run_id=run_id)

        events = db_store.list_events(project_id=project_id, run_id=run_id, since_seq=since_seq, limit=limit)

        # Aggregate by tool_call_id
        by_tc: dict[str, dict[str, Any]] = {}
        order: list[str] = []

        for ev in events:
            kind = str(ev.get("kind") or "")
            seq = int(ev.get("seq") or 0)
            payload = ev.get("payload") or {}
            if not isinstance(payload, dict):
                payload = {}

            if kind not in (
                "tool_call_started",
                "tool_call_args_delta",
                "tool_call_output",
                "tool_call_result",
                "tool_call_failed",
            ):
                continue

            tc_id = str(payload.get("tool_call_id") or "")
            if not tc_id:
                continue

            item = by_tc.get(tc_id)
            if item is None:
                item = {
                    "tool_call_id": tc_id,
                    "tool_name": None,
                    "status": None,
                    "arguments": None,
                    "args_text": "" if include_output else None,
                    "output": "" if include_output else None,
                    "log": "" if include_output else None,
                    "stderr": "" if include_output else None,
                    "progress": None,
                    "start_seq": None,
                    "end_seq": None,
                }
                by_tc[tc_id] = item
                order.append(tc_id)

            if kind == "tool_call_started":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                if "arguments" in payload:
                    item["arguments"] = payload.get("arguments")
                item["status"] = "running"
                item["start_seq"] = item["start_seq"] or seq

            elif kind == "tool_call_args_delta":
                # LLM-side streaming arguments: best-effort enrich tool_name/arguments early.
                # This is important for DB-first recovery of "what tool is being prepared" before actual execution.
                if not item.get("tool_name"):
                    item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                delta = payload.get("delta")
                if isinstance(delta, str) and delta:
                    cur = item.get("args_text") or ""
                    cur = cur + delta
                    # Cap to last 32KB to avoid bloating response payloads
                    item["args_text"] = ("...(truncated)...\n" + cur[-32768:]) if len(cur) > 32768 else cur

            elif kind == "tool_call_output":
                # Support unified streaming protocol with channels
                channel = payload.get("channel")
                # Backward compatibility: if no channel, treat as "log" (old "type": "stdout" events)
                if channel is None:
                    # Legacy: check for "type" field
                    old_type = payload.get("type")
                    if old_type == "stdout":
                        channel = "log"
                    else:
                        channel = "log"  # default
                
                if include_output:
                    if channel == "log":
                        chunk = payload.get("chunk")
                        if isinstance(chunk, str) and chunk:
                            item["log"] = (item.get("log") or "") + chunk
                    elif channel == "stderr":
                        chunk = payload.get("chunk")
                        if isinstance(chunk, str) and chunk:
                            item["stderr"] = (item.get("stderr") or "") + chunk
                    elif channel == "progress":
                        # Save latest progress snapshot
                        progress_data = payload.get("progress")
                        if isinstance(progress_data, dict):
                            item["progress"] = progress_data
                
                # Backward compatibility: compute output as log + stderr
                log_text = item.get("log") or ""
                stderr_text = item.get("stderr") or ""
                if log_text or stderr_text:
                    if stderr_text:
                        item["output"] = log_text + ("\n" + stderr_text if log_text else stderr_text)
                    else:
                        item["output"] = log_text

            elif kind == "tool_call_result":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                if "arguments" in payload and item.get("arguments") is None:
                    item["arguments"] = payload.get("arguments")
                res = payload.get("result")
                status = "finished"
                if isinstance(res, dict):
                    if res.get("ok") is False:
                        # ApprovalRequired is treated as a special in-progress UI state.
                        if str(res.get("error_type") or "") == "ApprovalRequired":
                            status = "approval_required"
                        else:
                            status = "error"
                item["status"] = status
                item["end_seq"] = seq

            elif kind == "tool_call_failed":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                item["status"] = "error"
                item["end_seq"] = seq

        # Finalize: ensure output compatibility field is set for all items
        for item in by_tc.values():
            if include_output:
                log_text = item.get("log") or ""
                stderr_text = item.get("stderr") or ""
                if item.get("output") is None:
                    if stderr_text:
                        item["output"] = log_text + ("\n" + stderr_text if log_text else stderr_text)
                    else:
                        item["output"] = log_text
                # Convert progress dict to ProgressInfo if present
                if item.get("progress") is not None and isinstance(item["progress"], dict):
                    # Keep as dict for now; Pydantic will validate
                    pass
        
        items = [by_tc[tc_id] for tc_id in order]
        
        # Calculate pagination info
        has_more = len(events) >= limit
        next_seq = events[-1]["seq"] if events else since_seq

        return ExecutionLogResponse(
            project_id=project_id,
            run_id=run_id,
            since_seq=since_seq,
            limit=limit,
            include_output=include_output,
            items=items,
            next_seq=next_seq,
            has_more=has_more,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"internal_error: {str(e)}")


# --- Tool Stream API (for testing and future long-running tasks) ---
@app.post("/api/projects/{project_id}/runs/{run_id}/tool_stream")
def api_tool_stream(
    project_id: str,
    run_id: str,
    payload: dict,
    x_project_id: str | None = Header(default=None, alias="X-Project-Id"),
):
    """
    Emit tool stream events (for testing and future background tasks).

    Body: {
        "tool_call_id": str (required),
        "tool_name": str (optional, auto-emit tool_call_started if first occurrence),
        "channel": "log" | "stderr" | "progress" (required),
        "chunk": str (required for log/stderr),
        "progress": dict (required for progress channel)
    }

    This endpoint allows deterministic testing of stream channels and serves
    as a foundation for future long-running tasks (data import, schema parsing, batch processing).
    """
    from .events import emit_tool_stream

    _verify_project_access(project_id, x_project_id)
    
    tool_call_id = str(payload.get("tool_call_id") or "")
    if not tool_call_id:
        raise HTTPException(status_code=400, detail="tool_call_id_required")
    
    channel = str(payload.get("channel") or "")
    if channel not in ("log", "stderr", "progress"):
        raise HTTPException(status_code=400, detail=f"invalid_channel:{channel}")
    
    # Ensure run exists
    try:
        _ = db_store.get_run(project_id=project_id, run_id=run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="run_not_found")
    
    # Auto-emit tool_call_started if this is the first stream event for this tool_call_id
    # (Check by querying recent events - best effort, not perfect but good enough for testing)
    try:
        recent_events = db_store.list_events(project_id=project_id, run_id=run_id, since_seq=0, limit=100)
        has_started = any(
            ev.get("kind") == "tool_call_started"
            and (ev.get("payload") or {}).get("tool_call_id") == tool_call_id
            for ev in recent_events
        )
        if not has_started:
            tool_name = str(payload.get("tool_name") or "Tool")
            event_bus.publish(
                project_id=project_id,
                run_id=run_id,
                kind="tool_call_started",
                payload={
                    "tool_call_id": tool_call_id,
                    "tool_name": tool_name,
                    "arguments": payload.get("arguments"),
                },
            )
    except Exception:
        # Best effort: if check fails, proceed anyway
        pass
    
    # Emit the stream event
    try:
        if channel == "progress":
            progress_data = payload.get("progress")
            if not isinstance(progress_data, dict):
                raise HTTPException(status_code=400, detail="progress_dict_required")
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=tool_call_id,
                channel=channel,
                progress=progress_data,
                chunk=payload.get("chunk"),  # optional for progress
            )
        else:
            chunk = str(payload.get("chunk") or "")
            if not chunk:
                raise HTTPException(status_code=400, detail=f"chunk_required_for_channel:{channel}")
            emit_tool_stream(
                project_id=project_id,
                run_id=run_id,
                tool_call_id=tool_call_id,
                channel=channel,
                chunk=chunk,
            )
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"emit_failed: {str(e)}")


@app.post("/api/admin/recover_orphan_runs")
def api_recover_orphan_runs():
    """
    Mark all orphan runs (status='running' with no live agent thread) as
    'interrupted'.  Called automatically on startup; also callable manually.
    """
    try:
        recovered = db_store.mark_orphan_runs_interrupted()
        logging.getLogger(__name__).info(
            "🔧 orphan run recovery: %d run(s) marked interrupted", recovered
        )
        return {"ok": True, "recovered": recovered}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"recovery_failed: {str(e)}")


# Startup crash recovery: flip any runs left in 'running' state from a
# previous process (crash / SIGKILL / container restart) to 'interrupted'.
try:
    _orphan_count = db_store.mark_orphan_runs_interrupted()
    if _orphan_count:
        logging.getLogger(__name__).info(
            "🔧 startup: marked %d orphan run(s) as interrupted", _orphan_count
        )
except Exception:
    pass


# -- Dev 模式：注册鉴权垫片 + 项目 CRUD（仅本地开发，Pod 内不加载）--
if settings.app_env == "dev" and not settings.project_id:
    from .dev_shim import dev_router
    app.include_router(dev_router)


# -- 模型配置 CRUD（桌面模式 + 开发模式均可用）--
# 写入 ATOMS_DATA_ROOT/.env 的 LLM_PROFILES_JSON，同时更新内存立即生效。


class _ProfileIn(_BaseModel):
    label: str
    base_url: str
    model: str
    api_key: str               # 新建时必填；编辑时留空表示"保留旧值"
    temperature: float = 0.2


class _ProfileOut(_BaseModel):
    id: str
    label: str
    base_url: str
    model: str
    api_key_set: bool
    temperature: float


def _profiles_to_json_and_persist(profiles: list[_LLMProfile]) -> None:
    """Update runtime cache and persist to ATOMS_DATA_ROOT/.env."""
    set_runtime_profiles(profiles)
    data_root = _Path(settings.atoms_data_root)
    data_root.mkdir(parents=True, exist_ok=True)
    env_path = data_root / ".env"
    new_json = json.dumps([p.model_dump() for p in profiles], ensure_ascii=False)
    existing: list[str] = []
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            key = line.split("=", 1)[0].strip().upper()
            if key != "LLM_PROFILES_JSON":
                existing.append(line)
    existing.append(f"LLM_PROFILES_JSON={new_json}")
    env_path.write_text("\n".join(existing) + "\n", encoding="utf-8")


@app.get("/api/settings/profiles", response_model=list[_ProfileOut])
def _list_settings_profiles():
    profiles = list(get_llm_profiles().values())
    return [
        _ProfileOut(
            id=p.id,
            label=p.label or p.model,
            base_url=p.base_url,
            model=p.model,
            api_key_set=bool(p.api_key),
            temperature=p.temperature,
        )
        for p in profiles
    ]


def _slugify(s: str) -> str:
    import re
    return re.sub(r"[^a-z0-9_-]", "-", s.lower().strip())[:32] or "model"


@app.post("/api/settings/profiles", response_model=_ProfileOut)
def _add_settings_profile(body: _ProfileIn):
    profiles = list(get_llm_profiles().values())
    base_id = _slugify(body.label or body.model)
    uid = base_id
    existing_ids = {p.id for p in profiles}
    counter = 2
    while uid in existing_ids:
        uid = f"{base_id}-{counter}"
        counter += 1
    new_profile = _LLMProfile(
        id=uid,
        label=body.label,
        base_url=body.base_url,
        model=body.model,
        api_key=body.api_key,
        temperature=body.temperature,
    )
    profiles.append(new_profile)
    _profiles_to_json_and_persist(profiles)
    return _ProfileOut(id=uid, label=body.label, base_url=body.base_url,
                       model=body.model, api_key_set=True, temperature=body.temperature)


@app.put("/api/settings/profiles/{profile_id}", response_model=_ProfileOut)
def _update_settings_profile(profile_id: str, body: _ProfileIn):
    profiles = list(get_llm_profiles().values())
    idx = next((i for i, p in enumerate(profiles) if p.id == profile_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="profile_not_found")
    old = profiles[idx]
    updated = _LLMProfile(
        id=profile_id,
        label=body.label,
        base_url=body.base_url,
        model=body.model,
        api_key=body.api_key if body.api_key else old.api_key,
        temperature=body.temperature,
    )
    profiles[idx] = updated
    _profiles_to_json_and_persist(profiles)
    return _ProfileOut(id=profile_id, label=body.label, base_url=body.base_url,
                       model=body.model, api_key_set=bool(updated.api_key),
                       temperature=body.temperature)


@app.delete("/api/settings/profiles/{profile_id}")
def _delete_settings_profile(profile_id: str):
    profiles = list(get_llm_profiles().values())
    filtered = [p for p in profiles if p.id != profile_id]
    if len(filtered) == len(profiles):
        raise HTTPException(status_code=404, detail="profile_not_found")
    _profiles_to_json_and_persist(filtered)
    return {"ok": True}


# -- DashScope 工具密钥：一个 SK 同时启用 WebSearch / GenerateImage / AnalyzeImage --
# 模型/Base URL 写死为 DashScope 推荐默认值，用户只需填一个 key。
_DASHSCOPE_DEFAULTS = {
    # ⚠️ WebSearch 走 dashscope 原生 SDK（Generation.call），base 必须是原生 api/v1。
    # 误用 compatible-mode/v1（OpenAI 兼容端点）会 404 → search_failed:Unknown。
    "SEARCH_BASE_URL": "https://dashscope.aliyuncs.com/api/v1",
    "SEARCH_MODEL": "deepseek-v4-flash",
    # 识图走 OpenAI 兼容协议 → compatible-mode/v1 正确
    "VISION_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "VISION_MODEL": "qwen3.7-plus",
    # 生图走原生 api/v1
    "IMAGE_GEN_BASE_URL": "https://dashscope.aliyuncs.com/api/v1",
    "IMAGE_GEN_MODEL": "wan2.7-image",
}


def _upsert_env(updates: dict[str, str]) -> None:
    """Insert/replace given keys in ATOMS_DATA_ROOT/.env, preserving other lines."""
    data_root = _Path(settings.atoms_data_root)
    data_root.mkdir(parents=True, exist_ok=True)
    env_path = data_root / ".env"
    keys = {k.upper() for k in updates}
    kept: list[str] = []
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            k = line.split("=", 1)[0].strip().upper()
            if k not in keys:
                kept.append(line)
    for k, v in updates.items():
        kept.append(f"{k}={v}")
    env_path.write_text("\n".join(kept) + "\n", encoding="utf-8")


class _DashScopeIn(_BaseModel):
    api_key: str


@app.get("/api/settings/dashscope")
def _get_dashscope_settings():
    """Report whether the DashScope tool key is configured (key itself masked)."""
    return {"configured": bool(settings.search_api_key or settings.image_gen_api_key)}


@app.post("/api/settings/dashscope")
def _set_dashscope_settings(body: _DashScopeIn):
    key = body.api_key.strip()
    if not key:
        raise HTTPException(status_code=400, detail="api_key_required")
    # 1) 持久化到 .env（key + 推荐默认模型/base_url）
    updates = dict(_DASHSCOPE_DEFAULTS)
    updates["SEARCH_API_KEY"] = key
    updates["VISION_API_KEY"] = key
    updates["IMAGE_GEN_API_KEY"] = key
    _upsert_env(updates)
    # 2) 热更新内存中的 settings，无需重启即生效（WebSearch 等工具在调用时读 settings.*）
    settings.search_api_key = key
    settings.search_base_url = _DASHSCOPE_DEFAULTS["SEARCH_BASE_URL"]
    settings.search_model = _DASHSCOPE_DEFAULTS["SEARCH_MODEL"]
    settings.vision_api_key = key
    settings.vision_base_url = _DASHSCOPE_DEFAULTS["VISION_BASE_URL"]
    settings.vision_model = _DASHSCOPE_DEFAULTS["VISION_MODEL"]
    settings.image_gen_api_key = key
    settings.image_gen_base_url = _DASHSCOPE_DEFAULTS["IMAGE_GEN_BASE_URL"]
    settings.image_gen_model = _DASHSCOPE_DEFAULTS["IMAGE_GEN_MODEL"]
    return {"ok": True}


# -- 桌面打包：同源托管前端构建产物（仅当 ATOMS_FRONTEND_DIST 指向 dist 目录时启用）--
# 必须注册在所有 /api 路由与 dev_shim 之后，作为最末的 catch-all：真实文件直接服务，
# 其余路径回退 index.html（SPA 路由）。未设该 env 时完全不改变开发模式的 API-only 行为。
_FRONTEND_DIST = os.environ.get("ATOMS_FRONTEND_DIST")
if _FRONTEND_DIST and _Path(_FRONTEND_DIST).is_dir():
    _DIST_ROOT = _Path(_FRONTEND_DIST).resolve()

    @app.get("/{full_path:path}")
    def _serve_spa(full_path: str):
        # /api/* 一律交还 API（理论上已被前面的路由匹配；这里兜底返回 404 JSON 而非 index.html）
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="not_found")
        if full_path:
            candidate = (_DIST_ROOT / full_path).resolve()
            try:
                candidate.relative_to(_DIST_ROOT)  # jail：禁止越出 dist
            except ValueError:
                candidate = _DIST_ROOT / "index.html"
            if candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(_DIST_ROOT / "index.html"))

    logging.getLogger(__name__).info("🖥️  serving frontend from %s", _DIST_ROOT)
