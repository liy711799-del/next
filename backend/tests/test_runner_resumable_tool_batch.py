"""Regression tests for resuming a partially approved mutable tool batch."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


def _tool_part(*, batch_id: str, call_index: int, status: str) -> dict[str, object]:
    return {
        "id": f"part-{batch_id}-{call_index}",
        "type": "tool_call",
        "batch_id": batch_id,
        "call_index": call_index,
        "tool_call_id": f"call-{batch_id}-{call_index}",
        "state_json": json.dumps(
            {
                "status": status,
                "tool_name": "WriteFile",
                "arguments": {"path": f"configs/{call_index}.json", "content": "{}"},
                **({"result": {"ok": True}} if status == "done" else {}),
            }
        ),
    }


def test_find_incomplete_tool_batch_returns_remaining_calls_in_order() -> None:
    from app.agentbase.runner import _find_incomplete_tool_batch

    parts = [
        _tool_part(batch_id="completed", call_index=0, status="done"),
        _tool_part(batch_id="completed", call_index=1, status="done"),
        _tool_part(batch_id="configs", call_index=0, status="done"),
        _tool_part(batch_id="configs", call_index=1, status="queued"),
        _tool_part(batch_id="configs", call_index=2, status="queued"),
    ]

    batch_id, remaining = _find_incomplete_tool_batch(parts)

    assert batch_id == "configs"
    assert [part["tool_call_id"] for part in remaining] == [
        "call-configs-1",
        "call-configs-2",
    ]


def test_find_incomplete_tool_batch_keeps_pending_approval_blocked() -> None:
    from app.agentbase.runner import _find_incomplete_tool_batch

    parts = [
        _tool_part(batch_id="configs", call_index=0, status="done"),
        _tool_part(batch_id="configs", call_index=1, status="approval_required"),
        _tool_part(batch_id="configs", call_index=2, status="queued"),
    ]

    batch_id, remaining = _find_incomplete_tool_batch(parts)

    assert batch_id == "configs"
    assert remaining == []


def test_continuation_executes_remaining_batch_before_next_llm_request(monkeypatch) -> None:
    from app.agentbase import runner
    from app.db.store import db_store
    from app.main import app

    client = TestClient(app)
    suffix = f"resume_batch_{time.time_ns()}"
    project_response = client.post("/api/projects", json={"name": suffix})
    assert project_response.status_code == 200
    project_id = project_response.json()["project_id"]

    run_response = client.post(f"/api/projects/{project_id}/runs", json={"name": suffix})
    assert run_response.status_code == 200
    run_id = run_response.json()["run_id"]
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

    user_turn_id = f"turn_user_{suffix}"
    assistant_turn_id = f"turn_assistant_{suffix}"
    batch_id = f"batch_{suffix}"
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
        content_text="生成实验配置",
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

    tool_call_ids: list[str] = []
    for index in range(5):
        tool_call_id = f"call_{suffix}_{index}"
        tool_call_ids.append(tool_call_id)
        status = "done" if index == 0 else "queued"
        state: dict[str, Any] = {
            "status": status,
            "tool_name": "WriteFile",
            "arguments": {"path": f"configs/{index}.json", "content": "{}"},
            "step_id": "step_0",
            "batch_id": batch_id,
        }
        if status == "done":
            state["result"] = {"ok": True, "path": "/configs/0.json"}
        db_store.create_part(
            project_id=project_id,
            turn_id=assistant_turn_id,
            part_seq=index + 1,
            type="tool_call",
            step_id="step_0",
            batch_id=batch_id,
            tool_call_id=tool_call_id,
            call_index=index,
            state_json=json.dumps(state, ensure_ascii=False),
        )

    call_order: list[str] = []

    async def fake_execute_async(*, call, **_kwargs):
        call_order.append(f"tool:{call.tool_call_id}")
        return {"ok": True, "path": f"/{call.arguments['path']}"}

    class FakeLLM:
        async def chat_stream_async(self, *, final_response, **_kwargs):
            call_order.append("llm")
            final_response.update({"content": "completed", "thinking": "", "tool_calls": []})
            if False:  # pragma: no cover - makes this an async generator
                yield ""

    monkeypatch.setattr(runner.tool_runtime, "execute_async", fake_execute_async)
    monkeypatch.setattr(runner, "get_llm_profile", lambda _profile_id: object())

    asyncio.run(
        runner.run_chat_turn_async(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            user_turn_id=user_turn_id,
            user_text="",
            continue_assistant_turn_id=assistant_turn_id,
            llm_factory=lambda _profile: FakeLLM(),
        )
    )

    assert call_order == [
        f"tool:{tool_call_ids[1]}",
        f"tool:{tool_call_ids[2]}",
        f"tool:{tool_call_ids[3]}",
        f"tool:{tool_call_ids[4]}",
        "llm",
    ]
    parts = db_store.list_parts(project_id=project_id, turn_id=assistant_turn_id)
    states = [json.loads(part["state_json"] or "{}") for part in parts if part["type"] == "tool_call"]
    assert [state["status"] for state in states] == ["done"] * 5


def test_continuation_drains_all_stale_batches_before_next_llm_request(monkeypatch) -> None:
    from app.agentbase import runner
    from app.db.store import db_store
    from app.main import app

    client = TestClient(app)
    suffix = f"resume_stale_batches_{time.time_ns()}"
    project_response = client.post("/api/projects", json={"name": suffix})
    assert project_response.status_code == 200
    project_id = project_response.json()["project_id"]
    run_response = client.post(f"/api/projects/{project_id}/runs", json={"name": suffix})
    assert run_response.status_code == 200
    run_id = run_response.json()["run_id"]
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

    user_turn_id = f"turn_user_{suffix}"
    assistant_turn_id = f"turn_assistant_{suffix}"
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
        content_text="恢复所有配置写入",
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

    expected_tool_calls: list[str] = []
    part_seq = 1
    for batch_index in range(2):
        batch_id = f"batch_{suffix}_{batch_index}"
        for call_index in range(5):
            tool_call_id = f"call_{suffix}_{batch_index}_{call_index}"
            status = "done" if call_index == 0 else "queued"
            state: dict[str, Any] = {
                "status": status,
                "tool_name": "WriteFile",
                "arguments": {
                    "path": f"configs/{batch_index}-{call_index}.json",
                    "content": "{}",
                },
                "step_id": f"step_{batch_index}",
                "batch_id": batch_id,
            }
            if status == "done":
                state["result"] = {"ok": True}
            else:
                expected_tool_calls.append(f"tool:{tool_call_id}")
            db_store.create_part(
                project_id=project_id,
                turn_id=assistant_turn_id,
                part_seq=part_seq,
                type="tool_call",
                step_id=f"step_{batch_index}",
                batch_id=batch_id,
                tool_call_id=tool_call_id,
                call_index=call_index,
                state_json=json.dumps(state, ensure_ascii=False),
            )
            part_seq += 1

    call_order: list[str] = []

    async def fake_execute_async(*, call, **_kwargs):
        call_order.append(f"tool:{call.tool_call_id}")
        return {"ok": True}

    class FakeLLM:
        async def chat_stream_async(self, *, final_response, **_kwargs):
            call_order.append("llm")
            final_response.update({"content": "completed", "thinking": "", "tool_calls": []})
            if False:  # pragma: no cover - makes this an async generator
                yield ""

    monkeypatch.setattr(runner.tool_runtime, "execute_async", fake_execute_async)
    monkeypatch.setattr(runner, "get_llm_profile", lambda _profile_id: object())

    asyncio.run(
        runner.run_chat_turn_async(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            user_turn_id=user_turn_id,
            user_text="",
            continue_assistant_turn_id=assistant_turn_id,
            llm_factory=lambda _profile: FakeLLM(),
        )
    )

    assert call_order[: len(expected_tool_calls)] == expected_tool_calls
    assert call_order[len(expected_tool_calls) :]
    assert set(call_order[len(expected_tool_calls) :]) == {"llm"}
    parts = db_store.list_parts(project_id=project_id, turn_id=assistant_turn_id)
    states = [json.loads(part["state_json"] or "{}") for part in parts if part["type"] == "tool_call"]
    assert [state["status"] for state in states] == ["done"] * 10


def test_new_mutable_batch_marks_only_started_call_as_running(monkeypatch) -> None:
    from app.agentbase import runner
    from app.agentbase.tools.runtime import ApprovalSuspended
    from app.db.store import db_store
    from app.main import app

    client = TestClient(app)
    suffix = f"queued_batch_{time.time_ns()}"
    project_response = client.post("/api/projects", json={"name": suffix})
    assert project_response.status_code == 200
    project_id = project_response.json()["project_id"]
    run_response = client.post(f"/api/projects/{project_id}/runs", json={"name": suffix})
    assert run_response.status_code == 200
    run_id = run_response.json()["run_id"]
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)

    user_turn_id = f"turn_user_{suffix}"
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
        content_text="生成五个配置文件",
    )

    async def fake_execute_async(*, call, **_kwargs):
        raise ApprovalSuspended(
            approval_id=f"appr_{suffix}",
            tool_call_id=call.tool_call_id,
            tool_name=call.name,
            preview={"path": call.arguments["path"]},
        )

    class FakeLLM:
        async def chat_stream_async(self, *, final_response, **_kwargs):
            final_response.update({
                "content": "",
                "thinking": "",
                "tool_calls": [
                    {
                        "id": f"call_{suffix}_{index}",
                        "type": "function",
                        "name": "WriteFile",
                        "arguments": {"path": f"configs/{index}.json", "content": "{}"},
                    }
                    for index in range(5)
                ],
            })
            if False:  # pragma: no cover - makes this an async generator
                yield ""

    monkeypatch.setattr(runner.tool_runtime, "execute_async", fake_execute_async)
    monkeypatch.setattr(runner, "get_llm_profile", lambda _profile_id: object())

    asyncio.run(
        runner.run_chat_turn_async(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            user_turn_id=user_turn_id,
            user_text="",
            llm_factory=lambda _profile: FakeLLM(),
        )
    )

    assistant_turn = db_store.get_latest_assistant_turn(project_id=project_id, thread_id=thread_id)
    parts = db_store.list_parts(project_id=project_id, turn_id=assistant_turn["id"])
    states = [json.loads(part["state_json"] or "{}") for part in parts if part["type"] == "tool_call"]
    assert [state["status"] for state in states] == [
        "approval_required",
        "queued",
        "queued",
        "queued",
        "queued",
    ]
