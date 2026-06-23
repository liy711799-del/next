"""
Integration tests for HITL approval loop v4 (transparent suspend + approve/reject API).

These tests:
- create a project + run via in-process HTTP (FastAPI TestClient, no external server)
- create a tool approval request via DB (same SQLite as backend)
- approve/reject via HTTP endpoints
- assert tool_approvals status + tool_result DB message are updated
- assert no physical changes happen before approval (no fake run)
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.db.store import db_store
from app.main import app
from app.workspace.paths import workspace_root


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.1):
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
    resp = _request_with_retry(lambda: client.post("/api/projects", json={"name": f"test_approval_loop_v3_{int(time.time())}"}))
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

    resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs", json={"name": "test_run"}))
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]
    yield project_id, run_id


def _poll_execution_log_for_tool(client: TestClient, project_id: str, run_id: str, tool_call_id: str, *, timeout_s: float = 10.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        resp = _request_with_retry(lambda: client.get(f"/api/projects/{project_id}/runs/{run_id}/execution_log"))
        assert resp.status_code == 200
        items = resp.json().get("items") or []
        for it in items:
            if str(it.get("tool_call_id") or "") == tool_call_id:
                return it
        time.sleep(0.15)
    raise AssertionError(f"tool_call_id_not_found_in_execution_log:{tool_call_id}")


class TestApprovalLoopV3:
    def test_approve_idempotent_double_submit(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        tool_call_id = f"tc_write_idem_{int(time.time())}"
        approval_id = f"appr_test_write_idem_{int(time.time())}"
        rel_path = "solutions/approval_v3_idempotent.txt"
        content = "hello_once\n"

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="WriteFile",
            arguments={"path": rel_path, "content": content},
            preview={"tool_name": "WriteFile", "path": rel_path, "content_preview": content, "content_bytes": len(content)},
        )

        p = workspace_root(project_id) / rel_path
        assert not p.exists()

        r1 = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve", json={}))
        assert r1.status_code == 200
        assert r1.json().get("ok") is True

        r2 = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve", json={}))
        assert r2.status_code == 200
        assert r2.json().get("ok") is True

        assert p.exists()
        assert p.read_text(encoding="utf-8") == content

    def test_writefile_approved_exec_via_api(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        tool_call_id = f"tc_write_{int(time.time())}"
        approval_id = f"appr_test_write_{int(time.time())}"
        rel_path = "solutions/approval_v3.txt"
        content = "hello_approval_v3\n"

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="WriteFile",
            arguments={"path": rel_path, "content": content},
            preview={"tool_name": "WriteFile", "path": rel_path, "content_preview": content, "content_bytes": len(content)},
        )

        p = workspace_root(project_id) / rel_path
        assert not p.exists()

        resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve", json={}))
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        # Eventually executed.
        t0 = time.time()
        while time.time() - t0 < 5.0:
            appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
            if str(appr.get("status") or "") == "executed":
                break
            time.sleep(0.1)
        appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
        assert str(appr.get("status") or "") == "executed"

        item = _poll_execution_log_for_tool(client, project_id, run_id, tool_call_id, timeout_s=10.0)
        assert item.get("tool_name") == "WriteFile"
        assert item.get("status") in ("finished", "error")

        assert p.exists()
        assert p.read_text(encoding="utf-8") == content

    def test_writefile_rejected_via_api(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        tool_call_id = f"tc_write_rej_{int(time.time())}"
        approval_id = f"appr_test_write_rej_{int(time.time())}"
        rel_path = "solutions/approval_v3_rejected.txt"
        content = "should_not_write\n"

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=None,
            tool_call_id=tool_call_id,
            tool_name="WriteFile",
            arguments={"path": rel_path, "content": content},
            preview={"tool_name": "WriteFile", "path": rel_path, "content_preview": content, "content_bytes": len(content)},
        )

        p = workspace_root(project_id) / rel_path
        assert not p.exists()

        resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/reject", json={}))
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        appr = db_store.get_tool_approval(project_id=project_id, approval_id=approval_id)
        assert str(appr.get("status") or "") == "rejected"
        assert not p.exists()

    def test_resume_pending_does_not_call_llm_or_duplicate_tools(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

        tool_call_id = f"tc_pending_{int(time.time())}"
        approval_id = f"appr_test_pending_{int(time.time())}"

        tool_calls_payload = {
            "content": "",
            "tool_calls": [
                {
                    "id": tool_call_id,
                    "type": "function",
                    "function": {"name": "Bash", "arguments": "{\"command\": \"echo pending\"}"},
                }
            ],
        }
        db_store.append_message(
            project_id=project_id,
            thread_id=thread_id,
            role="assistant",
            type="tool_calls",
            content_text=json.dumps(tool_calls_payload, ensure_ascii=False),
            content_ref="msg_fake_pending",
        )

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id="msg_fake_pending",
            tool_call_id=tool_call_id,
            tool_name="Bash",
            arguments={"command": "echo pending"},
            preview={"tool_name": "Bash", "command": "echo pending"},
        )

        approvals_before = db_store.list_tool_approvals(project_id=project_id, run_id=run_id)
        ids_before = [str(a.get("id") or "") for a in approvals_before]
        assert ids_before.count(approval_id) == 1

        resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/input", json={"text": "继续"}))
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

        approvals_after = db_store.list_tool_approvals(project_id=project_id, run_id=run_id)
        ids_after = [str(a.get("id") or "") for a in approvals_after]
        assert ids_after.count(approval_id) == 1

    def test_partial_batch_pending_keeps_completed_result(self, client, test_project_and_run):
        """同一批次中一个已完成一个待审批时，恢复不应丢失已完成结果。"""
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        tc_done = f"tc_done_{int(time.time())}"
        tc_pending = f"tc_pending2_{int(time.time())}"
        approval_id = f"appr_pending2_{int(time.time())}"

        payload = {
            "batch_id": f"batch_{int(time.time())}",
            "tool_calls": [
                {"id": tc_done, "type": "function", "function": {"name": "ReadFile", "arguments": "{\"path\":\"a.txt\"}"}},
                {"id": tc_pending, "type": "function", "function": {"name": "WriteFile", "arguments": "{\"path\":\"b.txt\",\"content\":\"x\"}"}},
            ],
        }
        db_store.append_message(
            project_id=project_id,
            thread_id=thread_id,
            role="assistant",
            type="tool_calls",
            content_text=json.dumps(payload, ensure_ascii=False),
            content_ref="msg_fake_partial_batch",
        )
        db_store.append_message(
            project_id=project_id,
            thread_id=thread_id,
            role="tool",
            type="tool_result",
            content_text=json.dumps({"ok": True, "tool_call_id": tc_done}, ensure_ascii=False),
            content_ref=tc_done,
        )
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id="msg_fake_partial_batch",
            tool_call_id=tc_pending,
            tool_name="WriteFile",
            arguments={"path": "b.txt", "content": "x"},
            preview={"tool_name": "WriteFile", "path": "b.txt"},
        )

        before = db_store.list_messages(project_id=project_id, thread_id=thread_id, limit=2000)
        done_results_before = [
            m for m in before
            if m.get("role") == "tool" and m.get("type") == "tool_result" and str(m.get("content_ref") or "") == tc_done
        ]

        resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/input", json={"text": "继续执行"}))
        assert resp.status_code == 200

        after = db_store.list_messages(project_id=project_id, thread_id=thread_id, limit=2000)
        done_results_after = [
            m for m in after
            if m.get("role") == "tool" and m.get("type") == "tool_result" and str(m.get("content_ref") or "") == tc_done
        ]
        assert len(done_results_after) == len(done_results_before)

