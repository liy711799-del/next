"""
Integration tests for Bash tool (HITL + streaming).

These tests:
- create a project + run via real HTTP
- create a Bash tool approval via DB (no mocks; same SQLite as backend)
- approve it via real HTTP
- assert execution_log aggregates tool_call_started/output/result events
"""

from __future__ import annotations

import time

import pytest
import requests

from app.db.store import db_store
from app.workspace.paths import ensure_workspace_layout, workspace_root
from tests.auth_helpers import get_auth_headers


BASE_URL = "http://localhost:8000"
TEST_TIMEOUT = 30.0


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
                return
        except requests.exceptions.RequestException:
            pass
        time.sleep(0.5)
    return


@pytest.fixture(scope="module")
def auth_headers():
    return get_auth_headers(BASE_URL)


@pytest.fixture(scope="module")
def test_project_and_run(auth_headers):
    resp = _request_with_retry(
        lambda: requests.post(
            f"{BASE_URL}/api/projects",
            json={"name": f"test_bash_tool_{int(time.time())}"},
            headers=auth_headers,
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

    resp = _request_with_retry(
        lambda: requests.post(
            f"{BASE_URL}/api/projects/{project_id}/runs",
            json={"name": "test_run"},
            headers=auth_headers,
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]
    yield project_id, run_id


def _poll_execution_log_for_tool(project_id: str, run_id: str, tool_call_id: str, auth_headers: dict[str, str], *, timeout_s: float = 10.0):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        resp = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                headers=auth_headers,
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


class TestBashTool:
    def test_bash_approval_exec_and_streaming(self, test_project_and_run, auth_headers):
        project_id, run_id = test_project_and_run

        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        tool_call_id = f"tc_bash_{int(time.time())}"
        approval_id = f"appr_test_{int(time.time())}"

        # Propose (DB-first): stash a bash command that prints something.
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="Bash",
            arguments={"command": 'python -c "print(\'hello_bash\')"'},  # should use repo .venv python via PATH injection
            preview={"tool_name": "Bash", "command_preview": "python -c ...", "cwd": "/", "network": "allowed_with_approval"},
        )

        # Approve via API (HITL v4).
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                headers=auth_headers,
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        # Verify execution log eventually contains this tool call and has streamed output.
        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, auth_headers, timeout_s=15.0)
        assert item.get("tool_name") == "Bash"
        assert item.get("status") in ("finished", "error")
        # output/log should include our print
        out = (item.get("log") or item.get("output") or "") + "\n" + (item.get("stderr") or "")
        assert "hello_bash" in out

    def test_bash_reads_file_with_workspace_relative_path(self, test_project_and_run, auth_headers):
        """
        Bash runs with cwd=workspace root; commands must use workspace-relative paths (e.g. input/...), not /input/... on the host FS.
        """
        project_id, run_id = test_project_and_run

        # Ensure workspace layout exists and seed a file under workspace/input/
        ensure_workspace_layout(project_id)
        p = workspace_root(project_id) / "input" / "virtual_root_test.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("VROOT_OK", encoding="utf-8")

        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        tool_call_id = f"tc_bash_vroot_{int(time.time())}"
        approval_id = f"appr_vroot_{int(time.time())}"

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="Bash",
            arguments={"command": 'python -c "print(open(\'input/virtual_root_test.txt\', \'r\', encoding=\'utf-8\').read())"'},
            preview={"tool_name": "Bash", "command_preview": "python -c ...", "cwd": "/", "network": "allowed_with_approval"},
        )

        # Approve via API (HITL v4).
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                headers=auth_headers,
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        # Verify execution log eventually contains this tool call and has our file content.
        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, auth_headers, timeout_s=15.0)
        assert item.get("tool_name") == "Bash"
        out = (item.get("log") or item.get("output") or "") + "\n" + (item.get("stderr") or "")
        assert "VROOT_OK" in out

    def test_bash_streams_output_before_process_exit(self, test_project_and_run, auth_headers):
        """
        Verify that output is streamed in real-time even if the process is still running.
        PTY should prevent buffering.
        """
        project_id, run_id = test_project_and_run

        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        tool_call_id = f"tc_bash_stream_{int(time.time())}"
        approval_id = f"appr_stream_{int(time.time())}"

        # Command that prints 'START', waits 3s, then prints 'END'.
        # We want to see 'START' in the logs while it's still sleeping.
        cmd = 'python -c "import time; print(\'START\', flush=True); time.sleep(3); print(\'END\', flush=True)"'

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="Bash",
            arguments={"command": cmd},
            preview={"tool_name": "Bash", "command_preview": "python -c ...", "cwd": "/", "network": "allowed_with_approval"},
        )

        # Approve
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                json={},
                headers=auth_headers,
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Poll for 'START'
        t0 = time.time()
        found_start = False
        while time.time() - t0 < 5.0:
            resp = requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/execution_log",
                headers=auth_headers,
            )
            items = resp.json().get("items") or []
            it = next((x for x in items if x["tool_call_id"] == tool_call_id), None)
            if it:
                out = it.get("log") or ""
                if "START" in out:
                    found_start = True
                    break
            time.sleep(0.5)
        
        assert found_start, "Should have found 'START' in logs before timeout"

        # Eventually it should finish and have 'END'
        item = _poll_execution_log_for_tool(project_id, run_id, tool_call_id, auth_headers, timeout_s=10.0)
        assert "END" in (item.get("log") or "")
        assert item.get("status") == "finished"
