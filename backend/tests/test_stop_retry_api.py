"""
Backend API tests for Stop + Retry (Gemini-style).

Constraints:
- Use real HTTP requests (no mocks), consistent with other backend API tests.
- These tests are best-effort because Stop depends on timing vs LLM streaming.
"""

import time

import pytest
import requests

try:
    from tests.auth_helpers import get_auth_headers
except Exception:  # pragma: no cover
    def get_auth_headers(_base_url: str) -> dict:
        return {}

BASE_URL = "http://localhost:8000"
TEST_TIMEOUT = 30.0
_SESSION = requests.Session()


def _apply_auth_headers() -> None:
    headers = get_auth_headers(BASE_URL)
    _SESSION.headers.update(headers)
    requests.get = _SESSION.get
    requests.post = _SESSION.post
    requests.delete = _SESSION.delete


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
            json={"name": f"test_stop_retry_{int(time.time())}"},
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


def _list_messages(project_id: str, run_id: str, limit: int = 500) -> list[dict]:
    resp = _request_with_retry(
        lambda: requests.get(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/messages",
            params={"limit": limit},
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    return data


def _wait_until(pred, *, timeout_s: float = 30.0, interval_s: float = 0.2):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if pred():
            return True
        time.sleep(interval_s)
    return False


class TestStopAndRetryAPI:
    def test_retry_replaces_last_assistant(self, test_project_and_run):
        project_id, run_id = test_project_and_run

        # 1) Send a user input to create an assistant reply
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": "请用一句话总结：我们为什么要做DB-first？"},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        # 2) Retry (Gemini-style): no new user message should be created
        before = _list_messages(project_id, run_id)
        user_count_before = sum(1 for m in before if m.get("role") == "user" and m.get("type") == "text")
        asst_count_before = sum(1 for m in before if m.get("role") == "assistant" and m.get("type") == "text")
        assert user_count_before >= 1
        if asst_count_before < 1:
            ok = _wait_until(
                lambda: sum(
                    1
                    for m in _list_messages(project_id, run_id)
                    if m.get("role") == "assistant" and m.get("type") == "text"
                )
                >= 1,
                timeout_s=TEST_TIMEOUT,
            )
            assert ok is True

        resp2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/retry",
                json={},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp2.status_code == 200
        assert resp2.json().get("ok") is True

        # Retry is queued/async now; wait until supersede compaction is visible.
        ok = _wait_until(
            lambda: sum(
                1 for m in _list_messages(project_id, run_id) if m.get("role") == "assistant" and m.get("type") == "text"
            )
            == 1,
            timeout_s=TEST_TIMEOUT,
        )
        assert ok is True

        after = _list_messages(project_id, run_id)
        user_count_after = sum(1 for m in after if m.get("role") == "user" and m.get("type") == "text")
        asst_count_after = sum(1 for m in after if m.get("role") == "assistant" and m.get("type") == "text")
        assert user_count_after == user_count_before
        # Only the latest assistant text should remain visible after replacement.
        assert asst_count_after == 1

    def test_stop_best_effort_interrupts(self, test_project_and_run):
        project_id, run_id = test_project_and_run

        r_input = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={
                    "text": (
                        "请写一段很长的、结构化的说明文（至少1500字），主题：工业数据治理的端到端流程。"
                        "要求分5节，每节至少3段，并给出一个列表总结。"
                    )
                },
                timeout=TEST_TIMEOUT,
            )
        )
        assert r_input.status_code == 200
        assert r_input.json().get("ok") is True

        # Request stop while generation is likely ongoing.
        time.sleep(0.25)
        r_stop = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/stop",
                timeout=TEST_TIMEOUT,
            )
        )
        assert r_stop.status_code == 200
        assert r_stop.json().get("ok") is True

        # Ensure messages endpoint still works after stop.
        msgs = _list_messages(project_id, run_id)
        assert isinstance(msgs, list)
        assert any(
            m.get("role") == "system" and m.get("type") == "system_interrupt"
            for m in msgs
        ), "stop 后应写入 durable system_interrupt 事实"

        # Send a new input immediately: queue should continue to accept turns after stop.
        resp2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": "请回复：ok"},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp2.status_code == 200
        assert resp2.json().get("ok") is True

    def test_queue_list_and_delete_pending(self, test_project_and_run):
        project_id, run_id = test_project_and_run

        r1 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": "queue_test_1"},
                timeout=TEST_TIMEOUT,
            )
        )
        r2 = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": "queue_test_2"},
                timeout=TEST_TIMEOUT,
            )
        )
        assert r1.status_code == 200 and r2.status_code == 200
        msg2 = str(r2.json().get("message_id") or "")
        assert msg2

        q = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/queue",
                timeout=TEST_TIMEOUT,
            )
        )
        assert q.status_code == 200
        items = q.json().get("items") or []
        assert isinstance(items, list)

        d = _request_with_retry(
            lambda: requests.delete(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/queue/{msg2}",
                timeout=TEST_TIMEOUT,
            )
        )
        assert d.status_code == 200
        assert d.json().get("ok") is True

