"""
Backend API tests for Execution Log (DB-first).

Goal: deterministic tests with in-process HTTP (FastAPI TestClient, no external server).
No mocks; uses the same sqlite-backed db_store as the backend.
"""

import time

import pytest

from app.db.store import db_store
from app.main import app
from fastapi.testclient import TestClient


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.35):
    last = None
    for _i in range(max(1, tries)):
        try:
            return fn()
        except Exception as e:  # pragma: no cover
            last = e
            time.sleep(sleep_s)
    if last:
        raise last
    raise RuntimeError("request_failed")


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def test_project_and_run(client):
    # Create project
    resp = _request_with_retry(
        lambda: client.post("/api/projects", json={"name": f"test_execution_log_{int(time.time())}"})
    )
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

    # Create run
    resp = _request_with_retry(
        lambda: client.post(f"/api/projects/{project_id}/runs", json={"name": "test_run"})
    )
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]

    yield project_id, run_id


class TestExecutionLogAPI:
    def test_execution_log_empty_for_new_run(self, client, test_project_and_run):
        """New run should have empty execution log (no tool calls yet)."""
        project_id, run_id = test_project_and_run

        resp = _request_with_retry(
            lambda: client.get(f"/api/projects/{project_id}/runs/{run_id}/execution_log")
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == project_id
        assert data["run_id"] == run_id
        assert data["since_seq"] == 0
        assert data["include_output"] is True
        assert isinstance(data["items"], list)
        assert data["items"] == []

    def test_execution_log_run_not_found(self, client, test_project_and_run):
        """Non-existent run should return 404 run_not_found."""
        project_id, _run_id = test_project_and_run
        fake_run_id = "run_does_not_exist"

        resp = _request_with_retry(
            lambda: client.get(f"/api/projects/{project_id}/runs/{fake_run_id}/execution_log")
        )
        assert resp.status_code == 404
        # Some environments wrap the error string with quotes (e.g. "'run_not_found'").
        assert "run_not_found" in str(resp.json().get("detail"))

    def test_execution_log_includes_args_delta_preview(self, client, test_project_and_run):
        """
        DB-first: tool_call_args_delta should be visible in execution_log so UI can recover
        "what tool is being prepared" before tool_call_started arrives.
        """
        project_id, run_id = test_project_and_run

        tool_call_id = f"tc_args_delta_{int(time.time())}"
        delta = '{"path":"products/reports/example.md","content":"Hello'

        # Append args-delta event directly into DB (no mocks; same SQLite as backend).
        db_store.append_event(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_args_delta",
            payload={"tool_call_id": tool_call_id, "tool_name": "WriteFile", "delta": delta},
        )

        resp = _request_with_retry(
            lambda: client.get(f"/api/projects/{project_id}/runs/{run_id}/execution_log")
        )
        assert resp.status_code == 200
        items = resp.json().get("items") or []

        found = None
        for it in items:
            if str(it.get("tool_call_id") or "") == tool_call_id:
                found = it
                break

        assert found is not None
        assert found.get("tool_name") == "WriteFile"
        assert isinstance(found.get("args_text"), str)
        assert delta in found.get("args_text")

    def test_execution_log_multiple_tool_calls_closed(self, client, test_project_and_run):
        """同一步多个 tool_call 都应可见且闭合状态正确。"""
        project_id, run_id = test_project_and_run
        tc1 = f"tc_multi_1_{int(time.time())}"
        tc2 = f"tc_multi_2_{int(time.time())}"

        db_store.append_event(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_started",
            payload={"tool_call_id": tc1, "tool_name": "ReadFile", "arguments": {"path": "a.txt"}},
        )
        db_store.append_event(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_result",
            payload={"tool_call_id": tc1, "tool_name": "ReadFile", "result": {"ok": True, "content": "a"}},
        )
        db_store.append_event(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_started",
            payload={"tool_call_id": tc2, "tool_name": "Bash", "arguments": {"command": "echo hi"}},
        )
        db_store.append_event(
            project_id=project_id,
            run_id=run_id,
            kind="tool_call_result",
            payload={"tool_call_id": tc2, "tool_name": "Bash", "result": {"ok": False, "error_type": "ToolError"}},
        )

        resp = _request_with_retry(
            lambda: client.get(f"/api/projects/{project_id}/runs/{run_id}/execution_log")
        )
        assert resp.status_code == 200
        items = {str(i.get("tool_call_id")): i for i in (resp.json().get("items") or [])}
        assert tc1 in items and tc2 in items
        assert items[tc1].get("status") == "finished"
        assert items[tc2].get("status") == "error"

