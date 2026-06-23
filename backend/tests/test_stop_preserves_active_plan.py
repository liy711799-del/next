import json
import time

from fastapi.testclient import TestClient

from app.db.store import db_store
from app.main import app


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.2):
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


def test_stop_keeps_current_step_plan_snapshot():
    client = TestClient(app)

    create_proj = _request_with_retry(
        lambda: client.post("/api/projects", json={"name": f"test_stop_preserve_plan_{int(time.time())}"})
    )
    assert create_proj.status_code == 200
    project_id = create_proj.json()["project_id"]

    create_run = _request_with_retry(
        lambda: client.post(f"/api/projects/{project_id}/runs", json={"name": "stop_preserve_plan"})
    )
    assert create_run.status_code == 200
    run_id = create_run.json()["run_id"]

    plan_data = {
        "plan_id": "plan_test_stop_keep",
        "title": "Interrupt should not delete plan",
        "status": "active",
        "current_step_index": 0,
        "steps": [
            {"step_id": "step_1", "title": "Do work", "status": "running"},
            {"step_id": "step_2", "title": "Verify", "status": "pending"},
        ],
    }
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan_data, ensure_ascii=False),
        status="running",
    )

    stop_resp = _request_with_retry(lambda: client.post(f"/api/projects/{project_id}/runs/{run_id}/stop"))
    assert stop_resp.status_code == 200
    assert stop_resp.json().get("ok") is True

    run_after_stop = db_store.get_run(project_id=project_id, run_id=run_id)
    assert run_after_stop["status"] == "interrupted"
    assert isinstance(run_after_stop.get("current_step"), str)
    persisted_plan = json.loads(run_after_stop["current_step"])
    assert persisted_plan.get("plan_id") == plan_data["plan_id"]
    assert persisted_plan.get("status") == "active"
