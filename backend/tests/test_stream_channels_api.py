"""
Backend API tests for unified streaming channels (log/stderr/progress).

Goal: deterministic tests with real HTTP requests (no mocks).
Tests verify that the tool_stream API correctly emits events and that
execution_log aggregates them properly into separate channels.
"""

import time

import pytest
import requests

from tests.auth_helpers import get_auth_headers

BASE_URL = "http://localhost:8000"
TEST_TIMEOUT = 30.0
_SESSION = requests.Session()


def _apply_auth_headers() -> None:
    headers = get_auth_headers(BASE_URL)
    _SESSION.headers.update(headers)
    requests.get = _SESSION.get
    requests.post = _SESSION.post


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.35):
    last = None
    for _i in range(max(1, tries)):
        try:
            return fn()
        except requests.exceptions.RequestException as e:  # pragma: no cover
            last = e
            time.sleep(sleep_s)
    if last:
        raise last
    raise RuntimeError("request_failed")


@pytest.fixture(scope="module", autouse=True)
def ensure_backend_up():
    """Dev backend can be hot-reloading; wait until /health is responsive."""
    def _ping():
        return requests.get(f"{BASE_URL}/health", timeout=5.0)

    for _ in range(40):
        try:
            r = _ping()
            if r.status_code == 200:
                _apply_auth_headers()
                return
        except requests.exceptions.RequestException:
            pass
        time.sleep(0.5)
    return


@pytest.fixture(scope="module")
def test_project_and_run():
    # Create project
    resp = _request_with_retry(
        lambda: requests.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"test_stream_channels_{int(time.time())}"},
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

    # Create run
    resp = _request_with_retry(
        lambda: requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs",
            json={"name": "test_run"},
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]

    yield project_id, run_id


class TestToolStreamAPI:
    def test_tool_stream_log_channel(self, test_project_and_run):
        """Test emitting log channel events."""
        project_id, run_id = test_project_and_run
        tool_call_id = f"tc_test_log_{int(time.time())}"

        # Emit log chunks
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "tool_name": "TestTool",
                    "channel": "log",
                    "chunk": "Line 1\nLine 2\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json()["ok"] is True

        resp2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "log",
                    "chunk": "Line 3\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp2.status_code == 200

        # Verify execution_log aggregates log correctly
        time.sleep(0.5)  # Allow DB write to propagate
        resp3 = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp3.status_code == 200
        data = resp3.json()
        items = [item for item in data["items"] if item["tool_call_id"] == tool_call_id]
        assert len(items) == 1
        item = items[0]
        assert item["tool_name"] == "TestTool"
        assert item["log"] == "Line 1\nLine 2\nLine 3\n"
        assert item.get("stderr") is None or item["stderr"] == ""
        assert item["output"] == "Line 1\nLine 2\nLine 3\n"  # Backward compatibility

    def test_tool_stream_stderr_channel(self, test_project_and_run):
        """Test emitting stderr channel events."""
        project_id, run_id = test_project_and_run
        tool_call_id = f"tc_test_stderr_{int(time.time())}"

        # Emit stderr chunks
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "tool_name": "TestTool",
                    "channel": "stderr",
                    "chunk": "ERROR: Something went wrong\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        resp2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "stderr",
                    "chunk": "ERROR: More details\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp2.status_code == 200

        # Verify execution_log aggregates stderr correctly
        time.sleep(0.5)
        resp3 = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp3.status_code == 200
        data = resp3.json()
        items = [item for item in data["items"] if item["tool_call_id"] == tool_call_id]
        assert len(items) == 1
        item = items[0]
        assert item["stderr"] == "ERROR: Something went wrong\nERROR: More details\n"
        assert item.get("log") is None or item["log"] == ""
        assert item["output"] == "\nERROR: Something went wrong\nERROR: More details\n"  # log + stderr

    def test_tool_stream_progress_channel(self, test_project_and_run):
        """Test emitting progress channel events."""
        project_id, run_id = test_project_and_run
        tool_call_id = f"tc_test_progress_{int(time.time())}"

        # Emit progress updates
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "tool_name": "TestTool",
                    "channel": "progress",
                    "progress": {"percent": 25, "current": 25, "total": 100, "unit": "lines", "label": "Processing"},
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        resp2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "progress",
                    "progress": {"percent": 50, "current": 50, "total": 100, "unit": "lines"},
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp2.status_code == 200

        # Verify execution_log saves latest progress snapshot
        time.sleep(0.5)
        resp3 = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp3.status_code == 200
        data = resp3.json()
        items = [item for item in data["items"] if item["tool_call_id"] == tool_call_id]
        assert len(items) == 1
        item = items[0]
        assert item["progress"] is not None
        assert item["progress"]["percent"] == 50  # Latest snapshot
        assert item["progress"]["current"] == 50
        assert item["progress"]["total"] == 100

    def test_tool_stream_mixed_channels(self, test_project_and_run):
        """Test mixing log, stderr, and progress channels for same tool_call_id."""
        project_id, run_id = test_project_and_run
        tool_call_id = f"tc_test_mixed_{int(time.time())}"

        # Emit mixed channels
        _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "tool_name": "TestTool",
                    "channel": "log",
                    "chunk": "Processing started\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )

        _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "progress",
                    "progress": {"percent": 30, "current": 30, "total": 100},
                },
                timeout=TEST_TIMEOUT,
            )
        )

        _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "stderr",
                    "chunk": "WARNING: Minor issue\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )

        _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
                json={
                    "tool_call_id": tool_call_id,
                    "channel": "log",
                    "chunk": "Processing continued\n",
                },
                timeout=TEST_TIMEOUT,
            )
        )

        # Verify all channels aggregated correctly
        time.sleep(0.5)
        resp = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        data = resp.json()
        items = [item for item in data["items"] if item["tool_call_id"] == tool_call_id]
        assert len(items) == 1
        item = items[0]
        assert item["log"] == "Processing started\nProcessing continued\n"
        assert item["stderr"] == "WARNING: Minor issue\n"
        assert item["progress"]["percent"] == 30
        # Backward compatibility: output = log + stderr
        assert "Processing started" in item["output"]
        assert "Processing continued" in item["output"]
        assert "WARNING: Minor issue" in item["output"]

    def test_tool_stream_validation(self, test_project_and_run):
        """Test API validation for invalid requests."""
        project_id, run_id = test_project_and_run

        # Missing tool_call_id
        resp = requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
            json={"channel": "log", "chunk": "test"},
            timeout=TEST_TIMEOUT,
        )
        assert resp.status_code == 400

        # Invalid channel
        resp = requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
            json={"tool_call_id": "tc_test", "channel": "invalid", "chunk": "test"},
            timeout=TEST_TIMEOUT,
        )
        assert resp.status_code == 400

        # Missing chunk for log channel
        resp = requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
            json={"tool_call_id": "tc_test", "channel": "log"},
            timeout=TEST_TIMEOUT,
        )
        assert resp.status_code == 400

        # Missing progress for progress channel
        resp = requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/tool_stream",
            json={"tool_call_id": "tc_test", "channel": "progress"},
            timeout=TEST_TIMEOUT,
        )
        assert resp.status_code == 400
