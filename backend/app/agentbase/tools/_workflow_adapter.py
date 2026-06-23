"""backend in-process adapter for agent_tools.core.LaunchpadClient（async-only）。

职责：
- 从 backend settings 构造 LaunchpadClient（不读 env）
- 提交 job + 短重试拿 prefect_flow_run_id → 拼 prefect_url → 立即返回
- 推一条「已提交 + URL」event 给前端
"""
from __future__ import annotations

import logging
import time

from agent_tools.core import LaunchpadClient

from ...events import event_bus
from ...settings import settings

_log = logging.getLogger(__name__)

_FAST_RETURN_RETRY_MAX = 3
_FAST_RETURN_RETRY_INTERVAL_S = 2.0


def _publish_workflow_job_finished_if_terminal(**kwargs) -> None:
    """Optional audit hook — no-op when audit module not present."""
    try:
        from ...audit.publish import publish_workflow_job_finished_if_terminal
    except ImportError:
        return
    publish_workflow_job_finished_if_terminal(**kwargs)


def _make_client() -> LaunchpadClient:
    return LaunchpadClient(
        base_url=getattr(settings, "launchpad_base_url", "http://localhost:8001"),
        service_token=getattr(settings, "launchpad_service_token", None),
    )


def _make_prefect_url(flow_run_id: str) -> str:
    base = (getattr(settings, "prefect_ui_base_url", None) or "http://localhost:4200").rstrip("/")
    return f"{base}/runs/flow-run/{flow_run_id}"


def submit_and_get_url(
    *,
    zip_bytes: bytes,
    inputs: dict,
    project_id: str,
    run_id: str,
    tool_call_id: str | None = None,
) -> dict:
    """提交 job 到 LaunchPad，短重试拿 prefect_url，**立即返回**。"""
    with _make_client() as c:
        submitted = c.submit_job(zip_bytes=zip_bytes, inputs=inputs, project_id=project_id)
        job_id = submitted["job_id"]

        enriched = dict(submitted)
        status_info: dict = {}
        for attempt in range(_FAST_RETURN_RETRY_MAX):
            try:
                status_info = c.get_job(job_id)
            except Exception as exc:  # noqa: BLE001
                _log.debug("post-submit get_job failed (non-fatal): %s", exc)
                status_info = {}
            if status_info.get("prefect_flow_run_id"):
                break
            if attempt < _FAST_RETURN_RETRY_MAX - 1:
                time.sleep(_FAST_RETURN_RETRY_INTERVAL_S)

        flow_run_id = status_info.get("prefect_flow_run_id")
        if flow_run_id:
            enriched["prefect_url"] = _make_prefect_url(flow_run_id)
        if status_info.get("status"):
            enriched["status"] = status_info["status"]

        url_part = enriched.get("prefect_url") or "(pending)"
        chunk = f"[job:{job_id}] 已提交，监控: {url_part}\n"
        if tool_call_id:
            payload = {"tool_call_id": tool_call_id, "channel": "log", "chunk": chunk}
        else:
            payload = {"channel": "log", "chunk": chunk}
        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_output",
            payload=payload,
        )
        return enriched


def get_job_status(
    job_id: str,
    *,
    project_id: str | None = None,
    run_id: str | None = None,
    tool_call_id: str | None = None,
) -> dict:
    with _make_client() as c:
        job = c.get_job(job_id)
    out = dict(job)
    out["job_id"] = job_id
    flow_run_id = job.get("prefect_flow_run_id")
    if flow_run_id:
        out["prefect_url"] = _make_prefect_url(flow_run_id)
    if project_id and run_id:
        _publish_workflow_job_finished_if_terminal(
            project_id=project_id,
            run_id=run_id,
            job=out,
            tool_call_id=tool_call_id,
        )
    return out


def list_recent_jobs(
    *,
    project_id: str,
    workflow_name: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    with _make_client() as c:
        data = c.list_recent_jobs(
            project_id=project_id,
            workflow_name=workflow_name,
            limit=limit,
            offset=offset,
        )
    for item in data.get("items", []):
        flow_run_id = item.get("prefect_run_id") or item.get("prefect_flow_run_id")
        if flow_run_id:
            item["prefect_url"] = _make_prefect_url(flow_run_id)
    return data


def cancel_job(job_id: str) -> dict:
    with _make_client() as c:
        return c.cancel_job(job_id)
