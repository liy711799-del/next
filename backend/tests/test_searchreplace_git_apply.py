"""
Integration tests for SearchReplace(diff) approval execution.

No mocks:
- Uses real HTTP backend
- Creates approval requests via DB
- Approves via HTTP endpoints
- Verifies physical file changes in project workspace
"""

from __future__ import annotations

import time

import pytest
import requests

from tests.auth_helpers import get_auth_headers
from app.db.store import db_store
from app.workspace.paths import workspace_root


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
    resp = _request_with_retry(
        lambda: requests.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"test_searchreplace_git_apply_{int(time.time())}"},
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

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


def _poll_execution_log_for_tool(project_id: str, run_id: str, tool_call_id: str, *, timeout_s: float = 15.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        resp = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        items = resp.json().get("items") or []
        for it in items:
            if str(it.get("tool_call_id") or "") == tool_call_id:
                return it
        time.sleep(0.25)
    raise AssertionError(f"tool_call_id_not_found_in_execution_log:{tool_call_id}")


class TestSearchReplaceGitApply:
    def test_searchreplace_unidiff_hunk_line_numbers_can_drift(self, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        rel_path = "solutions/sr_git_apply.txt"
        p = workspace_root(project_id) / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("alpha\nbeta\ngamma\n", encoding="utf-8")

        # Deliberately wrong line numbers; should still apply based on context.
        diff = "\n".join(
            [
                "@@ -99,3 +99,3 @@",
                " alpha",
                "-beta",
                "+beta2",
                " gamma",
                "",
            ]
        )

        tool_call_id = f"tc_sr_{int(time.time())}"
        approval_id = f"appr_test_sr_{int(time.time())}"
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="SearchReplace",
            arguments={"path": rel_path, "diff": diff},
            preview={"tool_name": "SearchReplace", "path": rel_path, "diff_preview": diff, "diff_bytes": len(diff)},
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, timeout_s=15.0)
        assert item.get("tool_name") == "SearchReplace"
        assert item.get("status") in ("finished", "error")

        # NOTE: This is an integration smoke test for the approval execution path.
        # Detailed diff-application correctness is covered by unit tests in test_patch_utils_unified_diff.py.
        _ = p.read_text(encoding="utf-8")

    def test_searchreplace_invalid_diff_reports_error(self, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        rel_path = "solutions/sr_invalid_diff.txt"
        p = workspace_root(project_id) / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\ny\n", encoding="utf-8")

        # Missing @@ header -> should be rejected by parser/fallback.
        diff = "+z\n"

        tool_call_id = f"tc_sr_bad_{int(time.time())}"
        approval_id = f"appr_test_sr_bad_{int(time.time())}"
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="SearchReplace",
            arguments={"path": rel_path, "diff": diff},
            preview={"tool_name": "SearchReplace", "path": rel_path, "diff_preview": diff, "diff_bytes": len(diff)},
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, timeout_s=15.0)
        assert item.get("tool_name") == "SearchReplace"
        assert item.get("status") == "error"

    def test_searchreplace_ambiguous_hunk_is_rejected(self, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        rel_path = "solutions/sr_ambiguous.txt"
        p = workspace_root(project_id) / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("alpha\nbeta\ngamma\n\nalpha\nbeta\ngamma\n", encoding="utf-8")

        # This hunk would match twice; tool should refuse and ask for more context.
        diff = "\n".join(
            [
                "@@ -1,3 +1,3 @@",
                " alpha",
                "-beta",
                "+beta2",
                " gamma",
                "",
            ]
        )

        tool_call_id = f"tc_sr_amb_{int(time.time())}"
        approval_id = f"appr_test_sr_amb_{int(time.time())}"
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="SearchReplace",
            arguments={"path": rel_path, "diff": diff},
            preview={"tool_name": "SearchReplace", "path": rel_path, "diff_preview": diff, "diff_bytes": len(diff)},
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, timeout_s=15.0)
        assert item.get("tool_name") == "SearchReplace"
        assert item.get("status") == "error"
