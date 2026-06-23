"""
TDD - TC-AN-POLL-001 ~ 007
测试 poll_job() 独立轮询函数。

设计来源：agent-workflow.md §4.1 Job 状态轮询规范
模块：app.agentbase.launchpad_client（函数 poll_job）

poll_job(job_id, *, project_id, run_id, timeout_seconds=1800):
  - 轮询 GET /api/v1/jobs/{job_id} 直到终态（COMPLETED/FAILED/CANCELLED）或超时
  - 指数退避：初始 3s，乘以 1.5，上限 30s
  - elapsed >= timeout_seconds 时抛出 TimeoutError（含 job_id）
  - HTTP 404 立即抛出 httpx.HTTPStatusError，不重试
  - task 状态变化推送到 event_bus（channel="log"）

测试运行：conda activate atoms && pytest backend/tests/test_poll_job.py -v
"""
from __future__ import annotations

from unittest.mock import call, patch

import httpx
import pytest

from app.agentbase.launchpad_client import poll_job


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _job(status: str, tasks: list | None = None) -> dict:
    return {
        "job_id": "j-test",
        "status": status,
        "tasks": tasks or [],
        "outputs": None,
        "error": None,
    }


def _http_error(status_code: int) -> httpx.HTTPStatusError:
    """构造指定状态码的 httpx.HTTPStatusError。"""
    req = httpx.Request("GET", f"http://fake/api/v1/jobs/j-test")
    resp = httpx.Response(status_code, request=req)
    return httpx.HTTPStatusError("error", request=req, response=resp)


# ---------------------------------------------------------------------------
# TC-AN-POLL-001：首次返回 COMPLETED → 立即返回，不 sleep
# ---------------------------------------------------------------------------


class TestPollJobCompletedImmediately:
    def test_completed_on_first_call_no_sleep(self):
        """
        TC-AN-POLL-001: poll_job 第一次轮询即得到 COMPLETED 时，
        应立即返回结果，不调用 time.sleep。
        """
        completed = _job("COMPLETED", tasks=[{"name": "extract", "status": "COMPLETED"}])

        with patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=completed) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            result = poll_job("j-test", project_id="proj-test", run_id="run-001")

        assert result["status"] == "COMPLETED"
        mock_get.assert_called_once_with("j-test")
        mock_time.sleep.assert_not_called()


# ---------------------------------------------------------------------------
# TC-AN-POLL-002：RUNNING × N → COMPLETED，轮询正确次数后返回
# ---------------------------------------------------------------------------


class TestPollJobRunningThenCompleted:
    def test_multiple_polls_until_completed(self):
        """
        TC-AN-POLL-002: RUNNING×2 → COMPLETED，_launchpad_get_job 调用 3 次，
        sleep 调用 2 次。
        """
        responses = [
            _job("RUNNING"),
            _job("RUNNING"),
            _job("COMPLETED", tasks=[{"name": "main", "status": "COMPLETED"}]),
        ]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=responses) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            result = poll_job("j-test", project_id="proj-test", run_id="run-002")

        assert result["status"] == "COMPLETED"
        assert mock_get.call_count == 3
        # RUNNING×2 → sleep 2 次
        assert mock_time.sleep.call_count == 2


# ---------------------------------------------------------------------------
# TC-AN-POLL-003：FAILED → 立即返回，不继续轮询
# ---------------------------------------------------------------------------


class TestPollJobFailed:
    def test_failed_status_returned_with_error(self):
        """
        TC-AN-POLL-003: GET 直接返回 FAILED 时，应立即返回结果，
        错误信息保留在返回 dict 中。
        """
        failed = {
            "job_id": "j-test",
            "status": "FAILED",
            "tasks": [{"name": "extract", "status": "FAILED", "error": "KeyError: 'HEAT_NO'"}],
            "error": "KeyError: 'HEAT_NO'",
        }

        with patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=failed) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            result = poll_job("j-test", project_id="proj-test", run_id="run-003")

        assert result["status"] == "FAILED"
        assert result["tasks"][0]["error"] == "KeyError: 'HEAT_NO'"
        mock_get.assert_called_once_with("j-test")
        mock_time.sleep.assert_not_called()


# ---------------------------------------------------------------------------
# TC-AN-POLL-004：超过 timeout_seconds → 抛出 TimeoutError（含 job_id）
# ---------------------------------------------------------------------------


class TestPollJobTimeout:
    def test_raises_timeout_error_with_job_id(self):
        """
        TC-AN-POLL-004: 累计 sleep 超过 timeout_seconds 时，
        抛出 TimeoutError，异常信息包含 job_id。
        """
        # 初始 interval=3, timeout=5 → 第一次 sleep(3) elapsed=3 < 5，
        # 第二次 sleep(4.5) elapsed=7.5 >= 5 → 退出循环 → TimeoutError
        always_running = _job("RUNNING")

        with patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=always_running), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time"):
            with pytest.raises(TimeoutError) as exc_info:
                poll_job("j-timeout", project_id="proj-test", run_id="run-004", timeout_seconds=5)

        assert "j-timeout" in str(exc_info.value)


# ---------------------------------------------------------------------------
# TC-AN-POLL-005：HTTP 404 → 立即抛出，不重试
# ---------------------------------------------------------------------------


class TestPollJobHttp404:
    def test_404_raises_immediately_no_retry(self):
        """
        TC-AN-POLL-005: LaunchPad 返回 HTTP 404（job 不存在）时，
        应立即抛出 httpx.HTTPStatusError，不重试（_launchpad_get_job 只调用 1 次）。
        """
        with patch(
            "app.agentbase.launchpad_client._launchpad_get_job",
            side_effect=_http_error(404),
        ) as mock_get, \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            with pytest.raises(httpx.HTTPStatusError) as exc_info:
                poll_job("j-test", project_id="proj-test", run_id="run-005")

        assert exc_info.value.response.status_code == 404
        mock_get.assert_called_once()
        mock_time.sleep.assert_not_called()


# ---------------------------------------------------------------------------
# TC-AN-POLL-006：指数退避 — sleep 间隔从 3s 开始，每次 ×1.5，不超过 30s
# ---------------------------------------------------------------------------


class TestPollJobExponentialBackoff:
    def test_sleep_intervals_follow_exponential_backoff(self):
        """
        TC-AN-POLL-006: RUNNING×3 → COMPLETED，sleep 间隔依次为 3.0、4.5、6.75 秒。
        验证指数退避逻辑（interval × 1.5，上限 30s）。
        """
        responses = [
            _job("RUNNING"),
            _job("RUNNING"),
            _job("RUNNING"),
            _job("COMPLETED"),
        ]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=responses), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            poll_job("j-test", project_id="proj-test", run_id="run-006")

        sleep_args = [c.args[0] for c in mock_time.sleep.call_args_list]
        assert len(sleep_args) == 3, f"期望 3 次 sleep，实际 {len(sleep_args)}"
        assert sleep_args[0] == pytest.approx(3.0)
        assert sleep_args[1] == pytest.approx(4.5)
        assert sleep_args[2] == pytest.approx(6.75)

    def test_sleep_interval_capped_at_30s(self):
        """
        TC-AN-POLL-006b: sleep 间隔不超过 30s 上限。
        初始 3s，×1.5^N 次后应饱和在 30s。
        """
        # 需要足够多的 RUNNING 响应让 interval 超过 30
        # 3 × 1.5^n >= 30 → n >= log(10)/log(1.5) ≈ 5.68 → 6 次 RUNNING 后达到上限
        running_responses = [_job("RUNNING")] * 8 + [_job("COMPLETED")]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=running_responses), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time") as mock_time:
            poll_job("j-test", project_id="proj-test", run_id="run-006b")

        sleep_args = [c.args[0] for c in mock_time.sleep.call_args_list]
        # 上限为 30，不应超过
        for s in sleep_args:
            assert s <= 30.0, f"sleep 间隔 {s} 超过上限 30s"
        # 最后几次应饱和在 30s
        assert sleep_args[-1] == pytest.approx(30.0)


# ---------------------------------------------------------------------------
# TC-AN-POLL-007：task 状态变化推送到 event_bus（channel="log"）
# ---------------------------------------------------------------------------


class TestPollJobEventBusPublish:
    def test_task_status_change_published_to_event_bus(self):
        """
        TC-AN-POLL-007: task 状态从 RUNNING → COMPLETED 变化时，
        event_bus.publish 应被调用，channel="log"，文本包含 task 名称和状态。
        重复状态（未变化）不再推送。
        """
        task_running = [{"name": "extract", "status": "RUNNING"}]
        task_done = [{"name": "extract", "status": "COMPLETED"}]

        responses = [
            {"job_id": "j-test", "status": "RUNNING", "tasks": task_running},
            {"job_id": "j-test", "status": "COMPLETED", "tasks": task_done},
        ]

        with patch("app.agentbase.launchpad_client._launchpad_get_job", side_effect=responses), \
             patch("app.agentbase.launchpad_client.event_bus") as mock_bus, \
             patch("app.agentbase.launchpad_client.time"):
            poll_job("j-test", project_id="proj-test", run_id="run-007")

        calls = mock_bus.publish.call_args_list
        # RUNNING 变化 + COMPLETED 变化 = 2 次推送
        assert len(calls) == 2

        texts = [c.kwargs["payload"]["text"] for c in calls]
        assert any("extract" in t and "RUNNING" in t for t in texts), "RUNNING 推送缺失"
        assert any("extract" in t and "COMPLETED" in t for t in texts), "COMPLETED 推送缺失"
        # channel="log"
        for c in calls:
            assert c.kwargs["payload"]["channel"] == "log"
