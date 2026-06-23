"""
TDD - TC-V3-JOB-001 ~ 011
测试 LaunchpadClient 新增的 V3 Job 接口及轮询辅助函数。

设计来源：LaunchPad V3 §6 API（POST /api/v1/jobs，GET /api/v1/jobs/{id}）
模块：app.agentbase.launchpad_client

V3 接口（新增，不替换已有 MCP 接口）：
  submit_job(zip_bytes, inputs)   → POST /api/v1/jobs（multipart）→ {job_id, status}
  get_job(job_id)                 → GET  /api/v1/jobs/{id}        → job status dict
  handle_job(tool_result, run_id) → 轮询 _launchpad_get_job，推送 task 状态到 event_bus

terminal states: COMPLETED / FAILED / CANCELLED
"""
from __future__ import annotations

import io
import json
import zipfile
from unittest.mock import call, patch

import httpx
import pytest

from app.agentbase.launchpad_client import LaunchpadClient, handle_job


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _make_client(handler) -> LaunchpadClient:
    """构造使用 MockTransport 的 LaunchpadClient，绕开真实 HTTP。"""
    client = LaunchpadClient(base_url="http://fake-launchpad")
    client._client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://fake-launchpad",
    )
    return client


def _make_zip() -> bytes:
    """构造最小合法 zip（含 workflow.yaml 和 scripts/main.py）。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("workflow.yaml", "name: t\nversion: v1\ntasks:\n  - name: main\n    script: main.py\n")
        zf.writestr("scripts/main.py", "def run(i, o): return {}\n")
    return buf.getvalue()


def _job_data(status: str, tasks: list | None = None, outputs: dict | None = None) -> dict:
    """构造 LaunchPad Job 业务数据（StandardResponse.data 层）。"""
    return {
        "job_id": "job-001",
        "status": status,
        "project_id": "proj-test",
        "tasks": tasks or [],
        "outputs": outputs,
        "error": None,
    }


def _job_resp(status: str, tasks: list | None = None, outputs: dict | None = None) -> dict:
    """构造完整 StandardResponse 包装（LaunchPad 实际返回格式）。"""
    code = 202 if status == "PENDING" else 200
    return {
        "code": code,
        "message": "查询成功" if code == 200 else "Workflow Package Job 已受理，正在执行中",
        "data": _job_data(status, tasks, outputs),
        "traceId": "trace-test",
        "timestamp": 1742000000000,
    }


# ---------------------------------------------------------------------------
# TC-V3-JOB-001 ~ 003：submit_job — POST /api/v1/jobs multipart
# ---------------------------------------------------------------------------


class TestSubmitJob:
    def test_posts_to_correct_endpoint(self):
        """TC-V3-JOB-001: submit_job 应 POST 到 /api/v1/jobs。"""
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["method"] = request.method
            return httpx.Response(202, json=_job_resp("PENDING"))

        client = _make_client(handler)
        client.submit_job(zip_bytes=_make_zip(), inputs={}, project_id="proj-test")

        assert captured["method"] == "POST"
        assert captured["path"] == "/api/v1/jobs"

    def test_sends_multipart_with_package_and_inputs(self):
        """TC-V3-JOB-002: multipart 请求必须包含 package（zip 字节）和 inputs（JSON 字符串）字段。"""
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["content_type"] = request.headers.get("content-type", "")
            captured["body"] = request.content
            return httpx.Response(202, json=_job_resp("PENDING"))

        zip_bytes = _make_zip()
        client = _make_client(handler)
        client.submit_job(zip_bytes=zip_bytes, inputs={"key": "val"}, project_id="proj-test")

        assert "multipart/form-data" in captured["content_type"]
        assert zip_bytes[:4] in captured["body"], "zip PK 头应出现在请求 body 中"
        assert b'"key"' in captured["body"] or b"key" in captured["body"]

    def test_returns_job_id_and_status(self):
        """TC-V3-JOB-003: submit_job 返回的是 StandardResponse.data，含 job_id 和 status 字段。"""
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(202, json={
                "code": 202,
                "message": "Workflow Package Job 已受理，正在执行中",
                "data": {
                    "job_id": "job-003",
                    "status": "PENDING",
                    "project_id": "proj-test",
                    "output_base_dir": "/app/data/projects/proj-test/prefect_workspace/job-003/",
                },
                "traceId": "trace-test",
                "timestamp": 1742000000000,
            })

        client = _make_client(handler)
        result = client.submit_job(zip_bytes=_make_zip(), inputs={}, project_id="proj-test")

        assert result["job_id"] == "job-003"
        assert result["status"] == "PENDING"
        assert result["project_id"] == "proj-test"


# ---------------------------------------------------------------------------
# TC-V3-JOB-004 ~ 005：get_job — GET /api/v1/jobs/{id}
# ---------------------------------------------------------------------------


class TestGetJob:
    def test_gets_correct_endpoint_with_job_id(self):
        """TC-V3-JOB-004: get_job(job_id) 应 GET /api/v1/jobs/{job_id}。"""
        captured = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["path"] = request.url.path
            captured["method"] = request.method
            return httpx.Response(200, json=_job_resp("RUNNING"))

        client = _make_client(handler)
        client.get_job("job-abc-123")

        assert captured["method"] == "GET"
        assert captured["path"] == "/api/v1/jobs/job-abc-123"

    def test_returns_job_status_dict(self):
        """TC-V3-JOB-005: get_job 返回 StandardResponse.data，含 status 字段（StandardResponse 已解包）。"""
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=_job_resp("COMPLETED", outputs={"n": 1}))

        client = _make_client(handler)
        result = client.get_job("job-done")

        assert result["status"] == "COMPLETED"
        assert result["outputs"] == {"n": 1}


# ---------------------------------------------------------------------------
# TC-V3-JOB-006 ~ 011：handle_job — 轮询直到终态
# ---------------------------------------------------------------------------


class TestHandleJobTerminal:
    def test_pending_triggers_polling(self):
        """TC-V3-JOB-006: tool_result.status=PENDING 应触发轮询。"""
        tool_result = {"job_id": "j-006", "status": "PENDING"}
        # _launchpad_get_job 返回的是已解包的 flat 数据（get_job 内部已 unwrap StandardResponse）
        final = _job_data("COMPLETED", outputs={"x": 1})

        with patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=final) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time"):
            result = handle_job(tool_result, project_id="proj-test", run_id="run-006")

        assert result["status"] == "COMPLETED"
        mock_get.assert_called_once_with("j-006")

    def test_completed_result_returned_without_polling(self):
        """TC-V3-JOB-007: tool_result 已是 COMPLETED 终态时，不触发任何轮询。"""
        # tool_result 来自 submit_job 返回值，已是 flat data（submit_job 内部 unwrap）
        tool_result = _job_data("COMPLETED", outputs={"ok": True})
        tool_result["job_id"] = "j-007"

        with patch("app.agentbase.launchpad_client._launchpad_get_job") as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"):
            result = handle_job(tool_result, project_id="proj-test", run_id="run-007")

        assert result["status"] == "COMPLETED"
        mock_get.assert_not_called()

    def test_failed_result_returned_without_polling(self):
        """TC-V3-JOB-008: tool_result 已是 FAILED 终态时，不触发任何轮询。"""
        tool_result = {"job_id": "j-008", "status": "FAILED", "error": "script crashed"}

        with patch("app.agentbase.launchpad_client._launchpad_get_job") as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"):
            result = handle_job(tool_result, project_id="proj-test", run_id="run-008")

        assert result["status"] == "FAILED"
        mock_get.assert_not_called()


class TestHandleJobPolling:
    def test_running_then_completed_after_two_polls(self):
        """TC-V3-JOB-009: RUNNING×2 → COMPLETED，轮询 2 次后返回结果。"""
        tool_result = {"job_id": "j-009", "status": "RUNNING"}
        tasks_running = [{"name": "main", "status": "RUNNING"}]
        tasks_done = [{"name": "main", "status": "COMPLETED"}]

        # _launchpad_get_job 返回 flat 数据，不是 StandardResponse
        responses = [
            _job_data("RUNNING", tasks=tasks_running),
            _job_data("COMPLETED", tasks=tasks_done, outputs={"count": 5}),
        ]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=responses) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus") as mock_bus, \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            result = handle_job(tool_result, project_id="proj-test", run_id="run-009")

        assert result["status"] == "COMPLETED"
        assert result["outputs"] == {"count": 5}
        assert mock_get.call_count == 2
        # RUNNING 后 sleep 一次，COMPLETED 后不再 sleep
        assert mock_time.sleep.call_count == 1

    def test_task_status_change_published_to_event_bus(self):
        """TC-V3-JOB-010: task 状态变化应推送到 event_bus（channel=log），变化后才推送。"""
        tool_result = {"job_id": "j-010", "status": "RUNNING"}
        tasks_running = [{"name": "main", "status": "RUNNING"}]
        tasks_done = [{"name": "main", "status": "COMPLETED"}]

        responses = [
            _job_data("RUNNING", tasks=tasks_running),
            _job_data("COMPLETED", tasks=tasks_done, outputs={}),
        ]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=responses), \
             patch("app.agentbase.launchpad_client.event_bus") as mock_bus, \
             patch("app.agentbase.launchpad_client.time"):
            handle_job(tool_result, project_id="proj-test", run_id="run-010")

        # 两次状态变化应各推送一次（RUNNING 和 COMPLETED）
        publish_calls = mock_bus.publish.call_args_list
        texts = [c.kwargs["payload"]["text"] for c in publish_calls]
        assert any("main" in t and "RUNNING" in t for t in texts), "RUNNING 事件未推送"
        assert any("main" in t and "COMPLETED" in t for t in texts), "COMPLETED 事件未推送"

    def test_cancelled_is_terminal_status(self):
        """TC-V3-JOB-011: CANCELLED 为终态，不继续轮询。"""
        tool_result = {"job_id": "j-011", "status": "RUNNING"}
        cancelled = {"job_id": "j-011", "status": "CANCELLED", "tasks": [], "outputs": None}

        with patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=cancelled), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            result = handle_job(tool_result, project_id="proj-test", run_id="run-011")

        assert result["status"] == "CANCELLED"
        mock_time.sleep.assert_not_called()
