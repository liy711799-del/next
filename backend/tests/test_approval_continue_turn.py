"""
Integration: approval resume must continue the same assistant turn (not spawn a new one).
"""

from __future__ import annotations

import json
import time
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.db.store import db_store
from app.main import app


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.1):
    last = None
    for _ in range(max(1, tries)):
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
    resp = _request_with_retry(
        lambda: client.post("/api/projects", json={"name": f"test_approval_continue_{int(time.time())}"})
    )
    assert resp.status_code == 200
    project_id = resp.json()["project_id"]

    resp = _request_with_retry(
        lambda: client.post(f"/api/projects/{project_id}/runs", json={"name": "test_run"})
    )
    assert resp.status_code == 200
    run_id = resp.json()["run_id"]
    yield project_id, run_id


def _link_approval_turn_part(
    *,
    project_id: str,
    approval_id: str,
    turn_id: str,
    part_id: str,
) -> None:
    con = db_store._connect(project_id)
    try:
        con.execute(
            "UPDATE tool_approvals SET turn_id=?, part_id=? WHERE id=?",
            (turn_id, part_id, approval_id),
        )
        con.commit()
    finally:
        con.close()


class TestApprovalContinueTurn:
    def test_approve_passes_continue_assistant_turn_id(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        ts = int(time.time())

        user_turn_id = f"turn_user_{ts}"
        assistant_turn_id = f"turn_asst_{ts}"
        tool_call_id = f"tc_bash_{ts}"
        approval_id = f"appr_bash_{ts}"
        part_id = f"part_tc_{ts}"

        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="user",
            kind="user_input",
            turn_id=user_turn_id,
            status="done",
        )
        db_store.create_part(
            project_id=project_id,
            turn_id=user_turn_id,
            part_seq=1,
            type="text",
            content_text="分析数据",
        )

        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="assistant",
            kind="assistant_response",
            turn_id=assistant_turn_id,
            anchor_turn_id=user_turn_id,
            status="awaiting_approval",
            finish_reason="approval_required",
        )
        state = {
            "status": "approval_required",
            "tool_name": "Bash",
            "arguments": {"command": "echo hello"},
            "approval_id": approval_id,
        }
        db_store.create_part(
            project_id=project_id,
            turn_id=assistant_turn_id,
            part_seq=1,
            type="tool_call",
            part_id=part_id,
            tool_call_id=tool_call_id,
            state_json=json.dumps(state, ensure_ascii=False),
        )

        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=assistant_turn_id,
            tool_call_id=tool_call_id,
            tool_name="Bash",
            arguments={"command": "echo hello"},
            preview={"tool_name": "Bash", "command": "echo hello"},
        )
        _link_approval_turn_part(
            project_id=project_id,
            approval_id=approval_id,
            turn_id=assistant_turn_id,
            part_id=part_id,
        )

        assistant_before = [
            t for t in db_store.list_turns(project_id=project_id, run_id=run_id)
            if str(t.get("role") or "") == "assistant"
        ]

        with patch("app.main.run_chat_turn_async", new_callable=AsyncMock) as mock_resume:
            resp = _request_with_retry(
                lambda: client.post(
                    f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                    json={},
                )
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body.get("ok") is True
            assert body.get("resumed") is True

            mock_resume.assert_called_once()
            kwargs = mock_resume.call_args.kwargs
            assert kwargs["continue_assistant_turn_id"] == assistant_turn_id
            assert kwargs["user_turn_id"] == user_turn_id

        assistant_after = [
            t for t in db_store.list_turns(project_id=project_id, run_id=run_id)
            if str(t.get("role") or "") == "assistant"
        ]
        assert len(assistant_after) == len(assistant_before)

        turn = db_store.get_turn(project_id=project_id, turn_id=assistant_turn_id)
        assert str(turn.get("finish_reason") or "") != "approval_completed"

    def test_approve_idempotent_skips_resume(self, client, test_project_and_run):
        project_id, run_id = test_project_and_run
        thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
        ts = int(time.time()) + 1

        user_turn_id = f"turn_user_idem_{ts}"
        assistant_turn_id = f"turn_asst_idem_{ts}"
        tool_call_id = f"tc_idem_{ts}"
        approval_id = f"appr_idem_{ts}"
        part_id = f"part_idem_{ts}"
        rel_path = f"solutions/idempotent_resume_{ts}.txt"

        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="user",
            kind="user_input",
            turn_id=user_turn_id,
            status="done",
        )
        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="assistant",
            kind="assistant_response",
            turn_id=assistant_turn_id,
            anchor_turn_id=user_turn_id,
            status="awaiting_approval",
        )
        db_store.create_part(
            project_id=project_id,
            turn_id=assistant_turn_id,
            part_seq=1,
            type="tool_call",
            part_id=part_id,
            tool_call_id=tool_call_id,
            state_json=json.dumps(
                {"status": "approval_required", "tool_name": "WriteFile", "arguments": {"path": rel_path, "content": "x"}},
                ensure_ascii=False,
            ),
        )
        db_store.create_tool_approval_request(
            project_id=project_id,
            approval_id=approval_id,
            run_id=run_id,
            thread_id=thread_id,
            assistant_message_id=assistant_turn_id,
            tool_call_id=tool_call_id,
            tool_name="WriteFile",
            arguments={"path": rel_path, "content": "x"},
            preview={"tool_name": "WriteFile", "path": rel_path},
        )
        _link_approval_turn_part(
            project_id=project_id,
            approval_id=approval_id,
            turn_id=assistant_turn_id,
            part_id=part_id,
        )

        with patch("app.main.run_chat_turn_async", new_callable=AsyncMock) as mock_resume:
            r1 = _request_with_retry(
                lambda: client.post(
                    f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                    json={},
                )
            )
            assert r1.status_code == 200
            assert mock_resume.call_count == 1

            r2 = _request_with_retry(
                lambda: client.post(
                    f"/api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve",
                    json={},
                )
            )
            assert r2.status_code == 200
            assert r2.json().get("resumed") is not True
            assert mock_resume.call_count == 1
