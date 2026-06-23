"""
LaunchpadClient — Atoms-next 侧 LaunchPad HTTP 客户端。

职责（职责单一原则）：
- 封装所有对 LaunchPad 的 HTTP 调用，调用方无需关心 URL 拼接、认证头、错误处理。
- 提供 Jobs REST 接口：submit_job / get_job
- 提供轮询辅助：poll_job / handle_job（同步等待 Job 终态，推送状态变化到 event_bus）

配置（通过环境变量）：
  LAUNCHPAD_BASE_URL          LaunchPad 服务根 URL，如 http://localhost:8001
  LAUNCHPAD_SERVICE_TOKEN     服务间 token，作为 Bearer 认证（可选）
"""
from __future__ import annotations

import json
import logging
import time
from typing import Optional

import httpx

_log = logging.getLogger(__name__)

from ..events import event_bus
from ..settings import settings

# ---------------------------------------------------------------------------
# 认证头构建
# ---------------------------------------------------------------------------

_DEFAULT_WAIT_MS = 5000


def _auth_headers() -> dict[str, str]:
    """构造请求认证头，优先使用服务间 token。"""
    token = getattr(settings, "launchpad_service_token", None)
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}


# ---------------------------------------------------------------------------
# LaunchpadClient
# ---------------------------------------------------------------------------


class LaunchpadClient:
    """
    同步 HTTP 客户端，封装所有对 LaunchPad 的调用。

    使用 httpx.Client（同步模式），与 Atoms-next runner.py 的 threading 架构一致。
    """

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        service_token: Optional[str] = None,
    ) -> None:
        """
        Args:
            base_url: LaunchPad 根 URL。未传则从 settings.launchpad_base_url 读取。
            service_token: 服务间 token。未传则从 settings 读取。
        """
        resolved_url = base_url or getattr(settings, "launchpad_base_url", "http://localhost:8001")
        resolved_token = service_token or getattr(settings, "launchpad_service_token", None)

        auth_header = {"Authorization": f"Bearer {resolved_token}"} if resolved_token else {}
        self._client = httpx.Client(
            base_url=resolved_url,
            headers={**auth_header},
            timeout=60.0,
        )

    # ------------------------------------------------------------------
    # REST 接口
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Job 接口（POST /api/v1/jobs，GET /api/v1/jobs/{id}）
    # ------------------------------------------------------------------

    def submit_job(self, *, zip_bytes: bytes, inputs: dict, project_id: str) -> dict:
        """
        POST /api/v1/jobs — 提交 Workflow Package zip，创建 Job。

        Args:
            zip_bytes:  zip 包字节（含 workflow.yaml + scripts/）。
            inputs:     运行时 inputs（runtime_inputs），透传给 workflow 首个 task。
            project_id: atoms-next 项目 ID，用于解析 workspace:// 路径。

        Returns:
            {"job_id": str, "status": "PENDING", ...}

        Raises:
            httpx.HTTPStatusError: 4xx/5xx。
        """
        resp = self._client.post(
            "/api/v1/jobs",
            files={"package": ("package.zip", zip_bytes, "application/zip")},
            data={"inputs": json.dumps(inputs), "project_id": project_id},
        )
        _log.warning(
            "submit_job → %s %s | req Content-Type=%s | resp %s body=%s",
            resp.request.method,
            resp.request.url,
            resp.request.headers.get("content-type"),
            resp.status_code,
            resp.text[:500],
        )
        resp.raise_for_status()
        return resp.json()["data"]

    def get_job(self, job_id: str) -> dict:
        """
        GET /api/v1/jobs/{job_id} — 查询 Job 状态。

        Args:
            job_id: Job ID（由 submit_job 返回）。

        Returns:
            {"job_id", "status", "project_id", "tasks", "error", ...}

        Raises:
            httpx.HTTPStatusError: 4xx/5xx。
        """
        resp = self._client.get(f"/api/v1/jobs/{job_id}")
        resp.raise_for_status()
        return resp.json()["data"]


# ---------------------------------------------------------------------------
# Job 轮询辅助（独立模块函数，方便测试 patch）
# ---------------------------------------------------------------------------

_JOB_TERMINAL_STATUSES = frozenset({"COMPLETED", "FAILED", "CANCELLED"})


def _launchpad_get_job(job_id: str) -> dict:
    """
    向 LaunchPad REST 接口查询 Job 状态。

    独立为模块级函数，方便测试中 patch。
    """
    client = LaunchpadClient()
    return client.get_job(job_id)


_JOB_POLL_INITIAL_INTERVAL_S = 3.0
_JOB_POLL_BACKOFF_FACTOR = 1.5
_JOB_POLL_MAX_INTERVAL_S = 30.0


def poll_job(
    job_id: str,
    *,
    project_id: str,
    run_id: str,
    timeout_seconds: int = 1800,
) -> dict:
    """
    轮询 GET /api/v1/jobs/{job_id} 直到终态（COMPLETED/FAILED/CANCELLED）或超时。

    指数退避：初始间隔 3s，每次乘以 1.5，上限 30s。
    elapsed 为累计 sleep 时长；超过 timeout_seconds 时抛出 TimeoutError。

    HTTP 404 立即透传 httpx.HTTPStatusError，不重试（job 不存在属于确定性错误）。
    task 状态变化通过 event_bus 推送给 LLM（channel="log"）。

    Args:
        job_id:          Job ID（由 submit_job 返回）。
        project_id:      当前项目 ID，用于 event_bus 推送。
        run_id:          当前 runner run ID，用于 event_bus 推送。
        timeout_seconds: 最大轮询总时长（秒），默认 1800（30 分钟）。

    Returns:
        终态 Job 状态 dict。

    Raises:
        TimeoutError:          elapsed >= timeout_seconds 时抛出，含 job_id。
        httpx.HTTPStatusError: HTTP 404 等确定性错误立即抛出，不重试。
    """
    interval = _JOB_POLL_INITIAL_INTERVAL_S
    elapsed = 0.0
    task_statuses: dict[str, str] = {}

    while elapsed < timeout_seconds:
        resp = _launchpad_get_job(job_id)  # HTTP 404 等错误直接向上传播

        # 推送 task 状态变化到 event_bus
        for task in resp.get("tasks") or []:
            task_name = task.get("name", "")
            new_status = task.get("status", "")
            if task_statuses.get(task_name) != new_status:
                task_statuses[task_name] = new_status
                event_bus.publish(
                    project_id=project_id,
                    run_id=run_id,
                    kind="tool_call_output",
                    payload={"channel": "log", "text": f"[job:{job_id}] task '{task_name}' → {new_status}"},
                )

        if resp.get("status") in _JOB_TERMINAL_STATUSES:
            return resp

        time.sleep(interval)
        elapsed += interval
        interval = min(interval * _JOB_POLL_BACKOFF_FACTOR, _JOB_POLL_MAX_INTERVAL_S)

    raise TimeoutError(f"Job {job_id} timed out after {timeout_seconds}s")


def handle_job(tool_result: dict, *, project_id: str, run_id: str) -> dict:
    """
    处理 submit_job 返回的 Job，同步轮询直到终态。

    若 tool_result 已为终态（COMPLETED/FAILED/CANCELLED），直接透传。
    否则委托 poll_job 进行轮询（使用默认超时 1800s）。

    Args:
        tool_result: submit_job 返回值，含 job_id / status。
        project_id:  当前项目 ID，用于 event_bus 推送。
        run_id:      当前 runner run ID，用于 event_bus 推送。

    Returns:
        最终 Job 状态 dict（status 为终态）。
    """
    if tool_result.get("status") in _JOB_TERMINAL_STATUSES:
        return tool_result

    return poll_job(tool_result["job_id"], project_id=project_id, run_id=run_id)
