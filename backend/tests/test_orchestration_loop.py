"""阶段一 POC：验证 LangGraph 编排的核心价值（无需 LLM / LaunchPad）。

用 mock agent_runner + mock launchpad 注入 OrchestrationContext，验证三件事：
1. 6-7-8 分层循环由图保证，且**循环次数运行时决定**（continue_policy 控制）。
2. Phase 8 的 interrupt 挂起 + 外部 Command(resume) 唤醒。
3. checkpointer 断点续跑（用同一 saver 重建图后能从挂起点继续）。

运行：
    pytest backend/tests/test_orchestration_loop.py -q
或直接：
    python backend/tests/test_orchestration_loop.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

from backend.app.orchestration.context import AgentRunResult, OrchestrationContext  # noqa: E402
from backend.app.orchestration.graph import build_pipeline_graph  # noqa: E402
from backend.app.orchestration.state import new_pipeline_state  # noqa: E402


# ---------------- mocks ----------------
class MockAgent:
    """记录每个 phase 被调用了多少次。"""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    async def __call__(self, *, project_id, run_id, thread_id, phase, skill, instruction, state, auto_confirm):
        self.calls.append((phase, int(state.get("current_layer") or 0)))
        return AgentRunResult(ok=True, summary=f"{phase} done")


class MockLaunchpad:
    def __init__(self) -> None:
        self.submits: list[int] = []

    async def submit(self, *, project_id, run_id, state):
        layer = int(state.get("current_layer") or 1)
        self.submits.append(layer)
        return {"job_id": f"job-L{layer}-{len(self.submits)}", "status": "SUBMITTED"}

    async def poll(self, *, job_id):
        return {"status": "COMPLETED"}

    def is_terminal(self, status):
        return str(status).upper() in {"COMPLETED", "FAILED", "CANCELLED"}

    async def collect(self, *, project_id, run_id, job_id, state):
        return {"job_id": job_id, "status": "COMPLETED", "succeeded": True}


def _make_ctx(stop_at_layer: int, agent: MockAgent, lp: MockLaunchpad) -> OrchestrationContext:
    def continue_policy(*, state):
        # 运行时决定循环几次：跑到 stop_at_layer 就停。
        return int(state.get("current_layer") or 1) < stop_at_layer

    return OrchestrationContext(
        agent_runner=agent, launchpad=lp, continue_policy=continue_policy, emit=None
    )


def _init_state():
    return dict(
        new_pipeline_state(
            project_id="p1", run_id="r1", thread_id="r1",
            task_desc="POC", started_at=0.0, max_layers=10, max_total_trials=100,
        )
    )


async def _drive_to_completion(graph, config, *, passed=True, best=None):
    """运行图，遇到 phase8_await 的 interrupt 就 resume，直到终态。"""
    from langgraph.types import Command

    res = await graph.ainvoke(_init_state(), config)
    rounds = 0
    while res.get("__interrupt__"):
        rounds += 1
        assert rounds < 50, "resume 次数异常，可能死循环"
        payload = {"passed": passed}
        if best is not None:
            payload["metrics"] = {"best_config": best}
        res = await graph.ainvoke(Command(resume=payload), config)
    return res


# ---------------- 测试用例 ----------------
async def _scenario_dynamic_loop(stop_at_layer: int):
    from langgraph.checkpoint.memory import InMemorySaver

    agent = MockAgent()
    lp = MockLaunchpad()
    ctx = _make_ctx(stop_at_layer, agent, lp)
    graph = build_pipeline_graph(ctx, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "r1"}, "recursion_limit": 300}

    res = await _drive_to_completion(graph, config, passed=True, best={"lr": 0.1})

    assert res.get("status") == "completed", res.get("status")
    # phase6 应被调用 stop_at_layer 次（每层一次）
    p6 = [c for c in agent.calls if c[0] == "phase6_train"]
    assert len(p6) == stop_at_layer, f"phase6 调用次数={len(p6)} 期望={stop_at_layer}"
    # 提交的 job 数 == 层数
    assert len(lp.submits) == stop_at_layer, f"submit 次数={len(lp.submits)}"
    # 决策历史里 next_layer 次数 == stop_at_layer-1，最后一次是 deliver
    hist = res.get("layer_history") or []
    decisions = [h["decision"] for h in hist]
    assert decisions.count("next_layer") == stop_at_layer - 1, decisions
    assert decisions[-1] == "deliver", decisions
    return agent, lp, res


async def _scenario_retry_then_terminate():
    """本层一直不过门槛 → 重试 2 次后 terminate。"""
    from langgraph.checkpoint.memory import InMemorySaver

    agent = MockAgent()
    lp = MockLaunchpad()
    ctx = _make_ctx(99, agent, lp)
    graph = build_pipeline_graph(ctx, checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "r1"}, "recursion_limit": 300}

    res = await _drive_to_completion(graph, config, passed=False)
    assert res.get("status") == "terminated", res.get("status")
    hist = res.get("layer_history") or []
    decisions = [h["decision"] for h in hist]
    # retry, retry, terminate
    assert decisions.count("retry") == 2, decisions
    assert decisions[-1] == "terminate", decisions
    return res


async def _scenario_checkpoint_resume():
    """断点续跑：第一次跑到 phase8_await 挂起；用同一 saver 重建图后继续到完成。"""
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    tmp.close()
    config = {"configurable": {"thread_id": "r1"}, "recursion_limit": 300}

    agent1 = MockAgent()
    lp1 = MockLaunchpad()
    async with AsyncSqliteSaver.from_conn_string(tmp.name) as saver:
        graph1 = build_pipeline_graph(_make_ctx(2, agent1, lp1), checkpointer=saver)
        res1 = await graph1.ainvoke(_init_state(), config)
        # 第一次应停在 await（interrupt）
        assert res1.get("__interrupt__"), "首跑应在 phase8_await 挂起"
        snap = await graph1.aget_state(config)
        assert "phase8_await" in (snap.next or ()), snap.next

    # 模拟进程重启：新 saver(同文件) + 新图对象，从 checkpoint 续跑。
    from langgraph.types import Command

    agent2 = MockAgent()
    lp2 = MockLaunchpad()
    async with AsyncSqliteSaver.from_conn_string(tmp.name) as saver2:
        graph2 = build_pipeline_graph(_make_ctx(2, agent2, lp2), checkpointer=saver2)
        res = await graph2.ainvoke(Command(resume={"passed": True}), config)
        while res.get("__interrupt__"):
            res = await graph2.ainvoke(Command(resume={"passed": True}), config)
        assert res.get("status") == "completed", res.get("status")
        # 续跑后 agent2 不应重跑 phase1（已在 checkpoint 之前完成）
        phases2 = {c[0] for c in agent2.calls}
        assert "phase1_data" not in phases2, f"续跑重复执行了已完成 phase: {phases2}"

    os.unlink(tmp.name)
    return res


def test_dynamic_loop_count():
    # 循环次数运行时决定：分别验证 1 层、3 层。
    asyncio.run(_scenario_dynamic_loop(1))
    asyncio.run(_scenario_dynamic_loop(3))


def test_retry_then_terminate():
    asyncio.run(_scenario_retry_then_terminate())


def test_checkpoint_resume():
    asyncio.run(_scenario_checkpoint_resume())


if __name__ == "__main__":
    test_dynamic_loop_count()
    print("[ok] dynamic loop count (1 & 3 layers)")
    test_retry_then_terminate()
    print("[ok] retry then terminate")
    test_checkpoint_resume()
    print("[ok] checkpoint resume")
    print("ALL POC SCENARIOS PASSED")
