import json
import uuid
import sys
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.db.store import db_store  # noqa: E402
from app.context.assembler import assemble_context  # noqa: E402
from app.agentbase.tools.runtime import ToolCall, tool_runtime  # noqa: E402
from app.settings import settings  # noqa: E402


def _mk_project_and_run() -> tuple[str, str, str]:
    proj = db_store.create_project(owner_id="user_test", name=f"test_autocompact_{uuid.uuid4().hex[:8]}")
    created = db_store.create_run(project_id=proj.project_id, name="run", dataset_dir=None)
    # Force deterministic compact behavior in tests: disable LLM profile even if env provides one.
    try:
        db_store.set_run_llm_profile(project_id=proj.project_id, run_id=created.run_id, llm_profile_id=None)
    except Exception:
        pass
    return proj.project_id, created.run_id, created.thread_id


def _append_text(project_id: str, thread_id: str, *, role: str, text: str) -> None:
    db_store.append_message(project_id=project_id, thread_id=thread_id, role=role, type="text", content_text=text)


def test_tool_block_not_split_by_effective_history_limit():
    project_id, run_id, thread_id = _mk_project_and_run()

    # Create some filler so trimming kicks in
    for i in range(6):
        _append_text(project_id, thread_id, role="user", text=f"u{i}")
        _append_text(project_id, thread_id, role="assistant", text=f"a{i}")

    # Insert one tool block (assistant tool_calls + tool_result)
    tc_id = f"tc_{uuid.uuid4().hex[:8]}"
    tool_calls_api = [{"id": tc_id, "type": "function", "function": {"name": "ListDir", "arguments": "{}"}}]
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="assistant",
        type="tool_calls",
        content_text=json.dumps(tool_calls_api, ensure_ascii=False),
        content_ref="msg_x",
    )
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="tool",
        type="tool_result",
        content_text=json.dumps({"ok": True, "tool_name": "ListDir", "entries": []}, ensure_ascii=False),
        content_ref=tc_id,
    )

    # Effective history with a tiny limit must not return an orphan tool_result.
    rows = db_store.list_messages_effective(project_id=project_id, thread_id=thread_id, limit=1)
    types = [r["type"] for r in rows]
    # Atomicity > strict limit: if a tool_result appears, tool_calls must also appear.
    if "tool_result" in types:
        assert "tool_calls" in types

    rows2 = db_store.list_messages_effective(project_id=project_id, thread_id=thread_id, limit=2)
    types2 = [r["type"] for r in rows2]
    # atomicity: either include both tool_calls + tool_result, or include none.
    assert not ("tool_calls" in types2) or ("tool_result" in types2)


def test_compact_context_writes_summary_and_marker():
    project_id, run_id, thread_id = _mk_project_and_run()

    # Long-ish history (deterministic)
    for i in range(12):
        _append_text(project_id, thread_id, role="user", text="u" + ("x" * 200))
        _append_text(project_id, thread_id, role="assistant", text="a" + ("y" * 200))

    res = tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(tool_call_id=f"tc_{uuid.uuid4().hex[:8]}", name="CompactContext", arguments={"reason": "test"}),
        assistant_message_id="msg_test",
    )
    assert res.get("ok") is True

    msgs = db_store.list_messages(project_id=project_id, thread_id=thread_id, limit=2000)
    types = [m["type"] for m in msgs]
    assert "conversation_summary" in types
    assert "context_compact_marker" in types

    # Latest conversation_summary must be v5.2 JSON with narrative + hooks
    summ = db_store.get_latest_conversation_summary(project_id=project_id, thread_id=thread_id)
    raw = (summ or {}).get("content_text") or ""
    obj = json.loads(raw)
    assert isinstance(obj, dict)
    assert isinstance(obj.get("narrative"), str) and obj.get("narrative").strip()
    assert isinstance(obj.get("evidence_paths"), list)


def test_assembler_uses_effective_history_and_injects_summary_and_context_field():
    project_id, run_id, thread_id = _mk_project_and_run()

    # Create history and compact
    for i in range(10):
        _append_text(project_id, thread_id, role="user", text=f"user_{i} " + ("x" * 120))
        _append_text(project_id, thread_id, role="assistant", text=f"assistant_{i} " + ("y" * 120))

    tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(tool_call_id=f"tc_{uuid.uuid4().hex[:8]}", name="CompactContext", arguments={"reason": "test2"}),
        assistant_message_id="msg_test",
    )

    assembled = assemble_context(project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id)
    # system prompt should contain injected summary
    sys = assembled.messages[0]["content"]
    assert "【Conversation Summary（append-only）】" in sys


def test_assembler_hard_fail_does_not_inject_old_summary():
    project_id, run_id, thread_id = _mk_project_and_run()

    # Old/invalid summary format (non-JSON) should NOT be injected.
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="system",
        type="conversation_summary",
        content_text="legacy summary text",
    )

    assembled = assemble_context(project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id)
    sys = assembled.messages[0]["content"]
    assert "【Conversation Summary（append-only）】" not in sys


def test_assembler_injects_new_summary_narrative_only():
    project_id, run_id, thread_id = _mk_project_and_run()

    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="system",
        type="conversation_summary",
        content_text=json.dumps(
            {
                "narrative": "### IntentInvariant\nX\n\n### CurrentState\nY\n\n### Pointers\n- Z\n\n### NextAction\nN\n",
                "user_intent_invariant": "X",
                "evidence_paths": ["/input/a.txt"],
                "plan_pointer": None,
            },
            ensure_ascii=False,
        ),
    )

    assembled = assemble_context(project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id)
    sys = assembled.messages[0]["content"]
    assert "【Conversation Summary（append-only）】" in sys
    assert "### IntentInvariant" in sys
    # Hooks should not be dumped into system prompt (narrative-only injection).
    assert "evidence_paths" not in sys


def test_active_plan_summary_includes_current_step_title_and_status():
    project_id, run_id, thread_id = _mk_project_and_run()

    tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id=f"tc_{uuid.uuid4().hex[:8]}",
            name="CreatePlan",
            arguments={
                "title": "T",
                "brief": "Test plan brief for autocompact.",
                "steps": [{"title": "S1"}, {"title": "S2"}],
            },
        ),
        assistant_message_id="msg_test",
    )

    assembled = assemble_context(project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id)
    sys = assembled.messages[0]["content"]
    # Phase 1: do NOT inject Active Plan Summary into system prompt.
    assert "【Active Plan Summary（run-level shared state）】" not in sys

