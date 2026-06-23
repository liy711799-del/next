"""
Tests for deterministic plan confirmation intent and input auto-confirm.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.agentbase.plan_confirm import confirm_active_plan, is_plan_confirm_intent
from app.db.store import db_store
from app.main import app
from app.workspace.paths import ensure_workspace_layout


def _new_project_and_run() -> tuple[str, str]:
    project_id = db_store.create_project(
        owner_id="user_test",
        name=f"test_plan_confirm_{int(time.time())}",
    ).project_id
    created = db_store.create_run(project_id=project_id, name="test_run", dataset_dir=None)
    ensure_workspace_layout(project_id)
    return project_id, created.run_id


def _seed_unconfirmed_plan(project_id: str, run_id: str) -> dict:
    plan_data = {
        "plan_id": "plan_confirm_1",
        "title": "Test Plan",
        "status": "active",
        "confirmed_at": None,
        "steps": [{"step_id": "s1", "title": "Step 1", "status": "pending"}],
        "current_step_index": 0,
    }
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan_data, ensure_ascii=False),
    )
    return plan_data


@pytest.mark.parametrize(
    "text,expected",
    [
        ("确认", True),
        ("执行", True),
        ("开始执行", True),
        ("go", True),
        ("  确认  ", True),
        ("不要执行", False),
        ("先别开始", False),
        ("请修改第二步", False),
        ("", False),
    ],
)
def test_is_plan_confirm_intent(text: str, expected: bool) -> None:
    assert is_plan_confirm_intent(text) is expected


def test_confirm_active_plan_sets_confirmed_at() -> None:
    project_id, run_id = _new_project_and_run()
    _seed_unconfirmed_plan(project_id, run_id)

    assert confirm_active_plan(project_id=project_id, run_id=run_id) is True

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan = json.loads(run_rec["current_step"])
    assert plan.get("confirmed_at")


def test_confirm_active_plan_noop_when_already_confirmed() -> None:
    project_id, run_id = _new_project_and_run()
    plan = _seed_unconfirmed_plan(project_id, run_id)
    first_ts = "2026-01-01T00:00:00Z"
    plan["confirmed_at"] = first_ts
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan, ensure_ascii=False),
    )

    assert confirm_active_plan(project_id=project_id, run_id=run_id) is False

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan2 = json.loads(run_rec["current_step"])
    assert plan2.get("confirmed_at") == first_ts


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_api_run_input_auto_confirms_on_execute_text(client: TestClient) -> None:
    project_id, run_id = _new_project_and_run()
    _seed_unconfirmed_plan(project_id, run_id)

    resp = client.post(
        f"/api/projects/{project_id}/runs/{run_id}/input",
        json={"text": "执行"},
        headers={"X-Project-Id": project_id},
    )
    assert resp.status_code == 200
    assert resp.json().get("ok") is True

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan = json.loads(run_rec["current_step"])
    assert plan.get("confirmed_at")


def test_api_run_input_confirm_plan_flag(client: TestClient) -> None:
    project_id, run_id = _new_project_and_run()
    _seed_unconfirmed_plan(project_id, run_id)

    resp = client.post(
        f"/api/projects/{project_id}/runs/{run_id}/input",
        json={"text": "开始执行", "confirm_plan": True},
        headers={"X-Project-Id": project_id},
    )
    assert resp.status_code == 200

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan = json.loads(run_rec["current_step"])
    assert plan.get("confirmed_at")
