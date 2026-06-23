"""
Tests for FinishPlan wrap-up summary fallbacks (plan_wrapup + runner integration).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.plan_wrapup import (  # noqa: E402
    aggregate_plan_artifacts,
    append_archive_footer,
    build_fallback_summary_text,
    build_plan_wrapup_instruction,
    build_wrapup_control_notice_text,
)
from app.agentbase.runner import run_chat_turn  # noqa: E402
from app.agentbase.tools.runtime import ToolCall, ToolRuntime  # noqa: E402
from app.context.assembler import AssembledContext  # noqa: E402
from app.db.store import db_store  # noqa: E402
from app.workspace.paths import ensure_workspace_layout  # noqa: E402


# ---------------------------------------------------------------------------
# plan_wrapup pure functions
# ---------------------------------------------------------------------------


def test_aggregate_plan_artifacts_dedupes_across_steps() -> None:
    plan = {
        "steps": [
            {"artifacts": ["lab/a.csv", "lab/b.csv"]},
            {"artifacts": ["lab/a.csv", "products/out.md"]},
        ],
    }
    assert aggregate_plan_artifacts(plan) == ["lab/a.csv", "lab/b.csv", "products/out.md"]


def test_build_fallback_summary_text_prefers_summary_and_artifacts() -> None:
    text = build_fallback_summary_text(
        title="训练计划",
        summary="模型已收敛。",
        artifacts=["lab/metrics.json"],
    )
    assert "## 计划已完成：训练计划" in text
    assert "模型已收敛。" in text
    assert "### 交付物" in text
    assert "@lab/metrics.json" in text


def test_build_fallback_summary_text_empty_inputs_still_visible() -> None:
    text = build_fallback_summary_text(title="", summary="", artifacts=[])
    assert "计划已完成" in text
    assert text.strip()


def test_build_plan_wrapup_instruction_includes_context() -> None:
    instr = build_plan_wrapup_instruction(
        title="T",
        summary="S",
        artifacts=["a/b"],
    )
    assert "FinishPlan" in instr
    assert "计划标题：T" in instr
    assert "模型提交的 summary：S" in instr
    assert "a/b" in instr


def test_build_wrapup_control_notice_text_lists_artifacts() -> None:
    short = build_wrapup_control_notice_text(artifacts=["x/y"])
    assert "@x/y" in short
    many = build_wrapup_control_notice_text(artifacts=[f"p{i}" for i in range(10)])
    assert "等共 10 项" in many


def test_append_archive_footer_adds_clickable_mention() -> None:
    text = append_archive_footer("总结完毕。", "products/guides/plan_abc123.md")
    assert "执行完的计划已归档至" in text
    assert "@products/guides/plan_abc123.md" in text


def test_append_archive_footer_dedupes() -> None:
    original = "见 @products/guides/plan_abc123.md"
    assert append_archive_footer(original, "products/guides/plan_abc123.md") == original


def test_build_fallback_summary_includes_archive_footer() -> None:
    text = build_fallback_summary_text(
        title="训练计划",
        summary="模型已收敛。",
        artifacts=["lab/metrics.json"],
        archived_path="products/guides/plan_xyz.md",
    )
    assert "@products/guides/plan_xyz.md" in text
    assert "执行完的计划已归档至" in text


# ---------------------------------------------------------------------------
# FinishPlan runtime: artifacts + summary in tool result
# ---------------------------------------------------------------------------


def _new_project_and_run() -> tuple[str, str]:
    project_id = db_store.create_project(
        owner_id="user_test",
        name=f"test_plan_wrapup_{int(time.time())}",
    ).project_id
    created = db_store.create_run(project_id=project_id, name="test_run", dataset_dir=None)
    ensure_workspace_layout(project_id)
    return project_id, created.run_id


def test_finish_plan_result_includes_artifacts_and_summary() -> None:
    project_id, run_id = _new_project_and_run()
    plan_data = {
        "plan_id": "plan_1",
        "title": "Demo",
        "steps": [
            {"title": "S1", "artifacts": ["lab/out.csv"]},
            {"title": "S2", "artifacts": ["products/report.md", "lab/out.csv"]},
        ],
    }
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan_data, ensure_ascii=False),
    )

    rt = ToolRuntime()
    call = ToolCall(
        tool_call_id=f"tc_{int(time.time())}",
        name="FinishPlan",
        arguments={"summary": "all good"},
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=call,
        assistant_message_id="asst_1",
    )
    assert result.get("ok") is True
    assert result.get("summary") == "all good"
    assert result.get("artifacts") == ["lab/out.csv", "products/report.md"]


# ---------------------------------------------------------------------------
# Runner: FinishPlan → wrapup fallback (mocked LLM)
# ---------------------------------------------------------------------------


def _finish_plan_tool_call() -> dict[str, Any]:
    return {
        "id": "tc_finish",
        "type": "function",
        "name": "FinishPlan",
        "arguments": {"summary": "wrap summary"},
    }


def _finish_plan_tool_result() -> dict[str, Any]:
    return {
        "ok": True,
        "plan_id": "plan_1",
        "title": "训练计划",
        "summary": "wrap summary",
        "artifacts": ["lab/metrics.json", "products/model.pt"],
        "archived_path": "products/guides/plan_1.md",
        "message": "Plan finished.",
    }


def _llm_stream_finish_then_wrapup(
    *,
    wrapup_mode: str,
    wrapup_chunks: list[str] | None = None,
):
    """
    First chat_stream_async (tools present): FinishPlan tool call.
    Second (tools=None): wrapup behavior — empty | error | chunks.
    """
    call_n = {"n": 0}

    async def _side_effect(*args, **kwargs):
        idx = call_n["n"]
        call_n["n"] += 1
        fr = kwargs.get("final_response")
        tools = kwargs.get("tools")

        if tools is not None:
            if fr is not None:
                fr.clear()
                fr.update({
                    "tool_calls": [_finish_plan_tool_call()],
                    "content": "",
                    "thinking": "",
                })
            yield ""
            return

        if wrapup_mode == "error":
            raise RuntimeError("wrapup llm failed")

        if wrapup_mode == "chunks":
            for ch in wrapup_chunks or []:
                yield ch
        else:
            yield ""

        if fr is not None:
            fr.clear()
            fr.update({"content": "", "thinking": ""})

    return _side_effect


@pytest.fixture()
def wrapup_runner_mocks():
    fake_profile = MagicMock()
    fake_profile.model_dump.return_value = {}

    assembled = AssembledContext(
        messages=[{"role": "user", "content": "finish plan"}],
        context_manifest={},
    )

    mock_llm = MagicMock()
    created_parts: list[dict[str, Any]] = []

    def _record_create_part(**kwargs):
        created_parts.append(dict(kwargs))
        return f"part_{len(created_parts)}"

    published_events: list[tuple[str, dict]] = []

    def _record_publish(*_args, kind: str, payload: dict, **_kwargs):
        published_events.append((kind, payload))

    with (
        patch("app.agentbase.runner.db_store") as mock_db,
        patch("app.agentbase.runner.event_bus") as mock_bus,
        patch("app.agentbase.runner.assemble_context", return_value=assembled),
        patch("app.agentbase.runner.get_llm_profile", return_value=fake_profile),
        patch("app.agentbase.runner.LLMClient", return_value=mock_llm),
        patch("app.agentbase.runner.publish_llm_interaction"),
        patch("app.agentbase.runner.tool_runtime") as mock_rt,
        patch("app.agentbase.runner.maybe_schedule_naming"),
        patch("app.agentbase.runner.cancel_guard"),
        patch("app.agentbase.runner.settings") as mock_settings,
    ):
        mock_settings.llm_provider = "local"
        mock_settings.agent_parallel_tool_calls = False
        mock_settings.agent_max_parallel_tools = 4
        mock_settings.compact_trigger_tokens = 999_999
        mock_settings.compact_max_per_turn = 0
        mock_settings.compact_target_tokens = 1000
        mock_settings.compact_keep_max_tokens = 500

        mock_db.list_messages.return_value = []
        mock_db.get_run.return_value = {
            "run_id": "run-wrapup",
            "llm_profile_id": "test_profile",
            "current_step": None,
        }
        mock_db.get_run_cancel_requested.return_value = False
        mock_db.is_run_cancel_requested.return_value = False
        mock_db.get_latest_assistant_turn.return_value = None
        mock_db.list_parts.return_value = []
        mock_db.create_part.side_effect = _record_create_part
        mock_bus.publish.side_effect = _record_publish

        mock_rt.execute.return_value = _finish_plan_tool_result()

        async def _exec_async(**kwargs):
            return _finish_plan_tool_result()

        mock_rt.execute_async.side_effect = _exec_async

        yield {
            "mock_llm": mock_llm,
            "mock_db": mock_db,
            "mock_rt": mock_rt,
            "created_parts": created_parts,
            "published_events": published_events,
        }


def _run_finish_plan_turn(mocks: dict, wrapup_mode: str, wrapup_chunks: list[str] | None = None) -> None:
    mocks["mock_llm"].chat_stream_async.side_effect = _llm_stream_finish_then_wrapup(
        wrapup_mode=wrapup_mode,
        wrapup_chunks=wrapup_chunks,
    )
    run_chat_turn(
        project_id="proj-wrapup",
        run_id="run-wrapup",
        thread_id="thread-wrapup",
        user_turn_id="turn-user",
        user_text="finish",
    )


def _text_parts_with_content(mocks: dict) -> list[str]:
    out: list[str] = []
    for p in mocks["created_parts"]:
        if p.get("type") != "text":
            continue
        body = p.get("content_text")
        if body:
            out.append(str(body))
    return out


def _control_notice_texts(mocks: dict) -> list[str]:
    return [
        str(p.get("content_text") or "")
        for p in mocks["created_parts"]
        if p.get("type") == "control_notice"
    ]


def test_runner_wrapup_llm_error_emits_fallback_text(wrapup_runner_mocks) -> None:
    _run_finish_plan_turn(wrapup_runner_mocks, wrapup_mode="error")
    texts = _text_parts_with_content(wrapup_runner_mocks)
    notices = _control_notice_texts(wrapup_runner_mocks)
    assert texts or notices, "FinishPlan 后应有 text 或 control_notice 兜底"
    if texts:
        joined = "\n".join(texts)
        assert "wrap summary" in joined or "@lab/metrics.json" in joined


def test_runner_wrapup_empty_stream_uses_summary(wrapup_runner_mocks) -> None:
    _run_finish_plan_turn(wrapup_runner_mocks, wrapup_mode="empty")
    texts = _text_parts_with_content(wrapup_runner_mocks)
    assert texts, "空 wrapup 流应写入模板 text"
    assert "wrap summary" in texts[-1]
    assert "@products/guides/plan_1.md" in texts[-1]

    events = wrapup_runner_mocks["published_events"]
    part_added_texts = [
        p.get("text", "")
        for kind, p in events
        if kind == "part_added" and p.get("type") == "text"
    ]
    assert any("wrap summary" in t for t in part_added_texts), (
        "fallback 应通过 part_added.text 推送可见正文"
    )
    full_body_deltas = [
        p.get("delta", "")
        for kind, p in events
        if kind == "part_delta"
        and p.get("type") == "text"
        and p.get("delta") == texts[-1]
    ]
    assert not full_body_deltas, "fallback 不应再发与 part_added.text 等长的全量 part_delta"


def test_runner_wrapup_empty_stream_artifacts_only(wrapup_runner_mocks) -> None:
    mocks = wrapup_runner_mocks
    result = _finish_plan_tool_result()
    result["summary"] = ""
    mocks["mock_rt"].execute.return_value = result

    async def _exec_async(**kwargs):
        return result

    mocks["mock_rt"].execute_async.side_effect = _exec_async

    _run_finish_plan_turn(mocks, wrapup_mode="empty")
    texts = _text_parts_with_content(mocks)
    assert texts
    assert "@lab/metrics.json" in texts[-1]
    assert "@products/model.pt" in texts[-1]
    assert "@products/guides/plan_1.md" in texts[-1]


def test_runner_wrapup_llm_chunks_appends_archive_footer(wrapup_runner_mocks) -> None:
    _run_finish_plan_turn(
        wrapup_runner_mocks,
        wrapup_mode="chunks",
        wrapup_chunks=["计划", "完成", "总结"],
    )
    streaming = [
        p for p in wrapup_runner_mocks["created_parts"]
        if p.get("type") == "text" and not p.get("content_text")
    ]
    assert streaming, "正常 wrapup 应流式创建 text part"
    append_calls = wrapup_runner_mocks["mock_db"].append_part_text.call_args_list
    assert append_calls, "wrapup 流式输出应写入 part"
    footer_deltas = [c.kwargs.get("delta", "") for c in append_calls]
    assert any("@products/guides/plan_1.md" in d for d in footer_deltas)
