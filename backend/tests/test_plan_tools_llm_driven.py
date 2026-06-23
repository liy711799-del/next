"""
Backend API tests for Plan tools (CreatePlan/UpdatePlan/FinishPlan) via LLM-driven flow.

Goal: verify that LLM can call Plan tools and that Plan JSON is correctly stored in runs.current_step.
Tests use real HTTP requests and rely on LLM following instructions (best-effort with retries).
"""

import json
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
LLM_RESPONSE_TIMEOUT = 60.0  # Allow more time for LLM to respond


def _request_with_retry(fn, *, tries: int = 4, sleep_s: float = 0.35):
    last = None
    for _i in range(max(1, tries)):
        try:
            return fn()
        except requests.exceptions.RequestException as e:
            last = e
            time.sleep(sleep_s)
    if last:
        raise last
    raise RuntimeError("request_failed")


def _poll_run_current_step(project_id: str, run_id: str, timeout_s: float = LLM_RESPONSE_TIMEOUT) -> dict | None:
    """Poll GET /runs/{run_id} until current_step is non-null or timeout."""
    start = time.time()
    while time.time() - start < timeout_s:
        resp = _request_with_retry(
            lambda: requests.get(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}",
                timeout=TEST_TIMEOUT,
            )
        )
        if resp.status_code == 200:
            data = resp.json()
            current_step = data.get("current_step")
            if current_step:
                try:
                    return json.loads(current_step)
                except Exception:
                    pass
        time.sleep(1.0)
    return None


def _get_run(project_id: str, run_id: str) -> dict:
    resp = _request_with_retry(
        lambda: requests.get(
            f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}",
            timeout=TEST_TIMEOUT,
        )
    )
    assert resp.status_code == 200
    return resp.json()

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


def _tool_traces(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        if m.get("role") != "assistant" or m.get("type") != "tool_trace":
            continue
        raw = (m.get("content_text") or "").strip()
        if not raw:
            continue
        try:
            out.append(json.loads(raw))
        except Exception:
            continue
    return out


def _poll_run_current_step_cleared(project_id: str, run_id: str, timeout_s: float = LLM_RESPONSE_TIMEOUT) -> bool:
    """Poll until current_step becomes null/empty (FinishPlan should clear active plan)."""
    start = time.time()
    while time.time() - start < timeout_s:
        data = _get_run(project_id, run_id)
        cur = data.get("current_step")
        if not cur:
            return True
        time.sleep(1.0)
    return False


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
            json={"name": f"test_plan_tools_{int(time.time())}"},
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


class TestPlanToolsLLMDriven:
    def test_check_plan_tool(self, test_project_and_run):
        """CreatePlan -> CheckPlan should return full plan payload (via tool_result messages)."""
        project_id, run_id = test_project_and_run

        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'CheckPlan测试计划'，"
            "步骤列表：[{'title': 'S1'}, {'title': 'S2'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None

        check_text = "请调用 CheckPlan 工具读取当前计划完整状态。只调用 CheckPlan，不要输出其他内容。"
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": check_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        msgs = _list_messages(project_id, run_id, limit=500)
        found = False
        for m in msgs:
            if m.get("role") != "tool" or m.get("type") != "tool_result":
                continue
            raw = (m.get("content_text") or "").strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except Exception:
                continue
            if isinstance(obj, dict) and obj.get("tool_name") == "CheckPlan":
                plan_obj = obj.get("plan")
                assert isinstance(plan_obj, dict)
                assert plan_obj.get("plan_id") == plan_data.get("plan_id")
                assert isinstance(plan_obj.get("steps"), list) and len(plan_obj.get("steps")) >= 2
                found = True
                break
        assert found, "Should have a CheckPlan tool_result in message history"

    def test_create_plan(self, test_project_and_run):
        """Test CreatePlan: LLM creates a plan and it's stored in runs.current_step."""
        project_id, run_id = test_project_and_run

        # Send input that strongly encourages CreatePlan
        input_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'测试计划'，"
            "步骤列表：["
            "{'title': '步骤1', 'done_criteria': '看到 OK', 'artifacts': ['a.txt', 'b.json']}, "
            "{'title': '步骤2', 'description': 'desc2'}, "
            "{'title': '步骤3'}"
            "]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": input_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Poll for plan creation (LLM may take time)
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None, "Plan should be created and stored in current_step"

        # Assert plan structure
        assert "plan_id" in plan_data
        assert plan_data["plan_id"].startswith("plan_")
        assert plan_data.get("title") == "测试计划"
        assert plan_data.get("status") == "active"
        assert "created_at" in plan_data
        assert "confirmed_at" in plan_data
        assert plan_data.get("confirmed_at") is None
        assert plan_data.get("finished_at") is None
        assert plan_data.get("summary") is None
        assert "steps" in plan_data
        assert isinstance(plan_data["steps"], list)
        assert len(plan_data["steps"]) == 3
        assert plan_data.get("current_step_index") == 0

        # Assert step structure
        for step in plan_data["steps"]:
            assert "step_id" in step
            assert step["step_id"].startswith("step_")
            assert "title" in step
            assert step.get("status") == "pending"
        
        # Step1 should carry extended fields
        s1 = plan_data["steps"][0]
        assert s1.get("title") == "步骤1"
        assert s1.get("done_criteria") == "看到 OK"
        assert s1.get("artifacts") == ["a.txt", "b.json"]

    def test_update_plan(self, test_project_and_run):
        """Test UpdatePlan: LLM updates a step status."""
        project_id, run_id = test_project_and_run

        # First create a plan
        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'更新测试计划'，"
            "步骤列表：[{'title': '步骤A'}, {'title': '步骤B'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Wait for plan creation
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        plan_id = plan_data["plan_id"]
        step_id = plan_data["steps"][0]["step_id"]

        # Update the first step to "done"
        update_text = (
            f"请调用 UpdatePlan 工具更新计划。"
            f"plan_id: '{plan_id}'，"
            f"step_id: '{step_id}'，"
            f"status: 'done'，"
            f"current_step_index: 1。"
            f"只调用 UpdatePlan，不要输出其他内容。"
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": update_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Poll for plan update
        updated_plan = _poll_run_current_step(project_id, run_id)
        assert updated_plan is not None
        assert updated_plan.get("plan_id") == plan_id
        # confirmed_at should exist (may be None if not confirmed)
        assert "confirmed_at" in updated_plan

        # Assert step was updated
        updated_step = next((s for s in updated_plan["steps"] if s["step_id"] == step_id), None)
        assert updated_step is not None
        assert updated_step.get("status") == "done"
        assert updated_plan.get("current_step_index") == 1
    
    def test_update_plan_extended_fields(self, test_project_and_run):
        """Test UpdatePlan: LLM updates done_criteria/artifacts on a step."""
        project_id, run_id = test_project_and_run

        # Create a plan
        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'字段更新计划'，"
            "步骤列表：[{'title': '步骤A'}, {'title': '步骤B'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        step_id = plan_data["steps"][0]["step_id"]

        # Update extended fields on step 0
        update_text = (
            "请调用 UpdatePlan 工具更新计划。"
            f"step_id: '{step_id}'，"
            "done_criteria: '能通过 pytest'，"
            "artifacts: ['report.md']。"
            "只调用 UpdatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": update_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        updated_plan = _poll_run_current_step(project_id, run_id)
        assert updated_plan is not None
        updated_step = next((s for s in updated_plan["steps"] if s["step_id"] == step_id), None)
        assert updated_step is not None
        assert updated_step.get("done_criteria") == "能通过 pytest"
        assert updated_step.get("artifacts") == ["report.md"]

    def test_confirm_execute_flag(self, test_project_and_run):
        """CreatePlan -> UpdatePlan(confirm=true) should set confirmed_at ISO timestamp."""
        project_id, run_id = test_project_and_run

        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'确认执行测试计划'，"
            "步骤列表：[{'title': 'S1'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        assert plan_data.get("confirmed_at") is None

        confirm_text = (
            "请调用 UpdatePlan 工具确认开始执行：confirm=true。"
            "只调用 UpdatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": confirm_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        updated = _poll_run_current_step(project_id, run_id)
        assert updated is not None
        confirmed_at = updated.get("confirmed_at")
        assert isinstance(confirmed_at, str) and confirmed_at.endswith("Z")

    def test_finish_plan(self, test_project_and_run):
        """Test FinishPlan: LLM finishes a plan."""
        project_id, run_id = test_project_and_run

        # First create a plan
        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'完成测试计划'，"
            "步骤列表：[{'title': '步骤X'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Wait for plan creation
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        plan_id = plan_data["plan_id"]

        # Finish the plan
        finish_text = (
            f"请调用 FinishPlan 工具完成计划。"
            f"plan_id: '{plan_id}'，"
            f"summary: '测试完成总结'。"
            f"只调用 FinishPlan，不要输出其他内容。"
        )

        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": finish_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # FinishPlan should clear active plan from run.current_step
        assert _poll_run_current_step_cleared(project_id, run_id), "FinishPlan should clear run.current_step"

    def test_plan_persistence_single_active_plan(self, test_project_and_run):
        """
        CreatePlan once, then next turn should UpdatePlan (not create a new plan),
        and plan_id must stay stable across turns until FinishPlan clears it.
        """
        project_id, run_id = test_project_and_run

        # Create a plan
        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'持久化测试计划'，"
            "步骤列表：[{'title': 'S1'}, {'title': 'S2'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        plan_id = plan_data["plan_id"]
        step0_id = plan_data["steps"][0]["step_id"]

        # Next turn: update step0 to done (must use step_id for deterministic targeting)
        update_text = (
            "请调用 UpdatePlan 工具推进计划："
            f"step_id: '{step0_id}'，status: 'done'，current_step_index: 1。"
            "只调用 UpdatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": update_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        updated = _poll_run_current_step(project_id, run_id)
        assert updated is not None
        assert updated.get("plan_id") == plan_id
        assert isinstance(updated.get("steps"), list) and len(updated["steps"]) >= 2
        assert updated["steps"][0].get("status") == "done"
        assert updated.get("current_step_index") == 1

        # Finish should clear
        finish_text = (
            "请调用 FinishPlan 完成当前计划，summary='ok'。只调用 FinishPlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": finish_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        assert _poll_run_current_step_cleared(project_id, run_id)

    def test_update_plan_advance(self, test_project_and_run):
        """UpdatePlan(advance=true) should atomically mark current step done and move to next running."""
        project_id, run_id = test_project_and_run

        create_text = (
            "请调用 CreatePlan 工具创建一个计划。"
            "计划标题：'Advance测试计划'，"
            "步骤列表：[{'title': 'A'}, {'title': 'B'}, {'title': 'C'}]。"
            "只调用 CreatePlan，不要输出其他内容。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": create_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        assert plan_data.get("current_step_index") == 0

        adv_text = "请调用 UpdatePlan 工具原子推进：advance=true。只调用 UpdatePlan，不要输出其他内容。"
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": adv_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        updated = _poll_run_current_step(project_id, run_id)
        assert updated is not None
        assert isinstance(updated.get("steps"), list) and len(updated["steps"]) >= 3
        assert updated["steps"][0].get("status") == "done"
        assert updated.get("current_step_index") == 1
        assert updated["steps"][1].get("status") == "running"

    def test_create_plan_soft_gating_stops_same_turn_tools(self, test_project_and_run):
        """
        If the model emits CreatePlan + another tool call in the same turn,
        runner should stop right after CreatePlan when confirmed_at is null.
        """
        project_id, run_id = test_project_and_run

        input_text = (
            "请在同一条回复里依次调用两个工具："
            "1) CreatePlan（标题'Gating计划'，步骤：[{'title':'S1'}]）；"
            "2) ListDir(path='/')。"
            "不要输出任何解释文字，只发工具调用。"
        )
        resp = _request_with_retry(
            lambda: requests.post(
                f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}/input",
                json={"text": input_text},
                timeout=TEST_TIMEOUT,
            )
        )
        assert resp.status_code == 200

        # Plan should exist
        plan_data = _poll_run_current_step(project_id, run_id)
        assert plan_data is not None
        assert plan_data.get("confirmed_at") is None

        # Tool traces should NOT include ListDir (blocked by soft gating).
        msgs = _list_messages(project_id, run_id, limit=800)
        traces = _tool_traces(msgs)
        saw_create = any(t.get("tool_name") == "CreatePlan" for t in traces)
        saw_listdir = any(t.get("tool_name") == "ListDir" for t in traces)
        assert saw_create, "Should have attempted CreatePlan"
        assert not saw_listdir, "ListDir should not run in the same turn after CreatePlan (soft gating)"
