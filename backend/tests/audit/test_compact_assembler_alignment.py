"""
TC-COMPACT-01: Compact 后 assembled token 应显著下降。

当前已知缺陷 R-P0-001：compact 写 messages，assembler 仍全量读 turns/parts。
测试断言期望行为；xfail 标记直至修复。
"""
from __future__ import annotations

import uuid

import pytest

from app.agentbase.tools.runtime import ToolCall, tool_runtime
from app.context.assembler import assemble_context
from app.context.token_estimator import estimate_tokens_message
from app.settings import settings

from .conftest import mk_project_and_run, seed_user_assistant_turns


def _assembled_tokens(project_id: str, run_id: str, thread_id: str) -> int:
    assembled = assemble_context(
        project_id=project_id,
        run_id=run_id,
        user_text="",
        thread_id=thread_id,
    )
    return sum(estimate_tokens_message(m) for m in assembled.messages)


def test_compact_reduces_assembled_tokens_after_turns_history():
    """50 轮 × 4k chars → compact → tokens 应下降 ≥50%。"""
    project_id, run_id, thread_id = mk_project_and_run(name_prefix="compact_align")

    # Lower trigger so compact runs in test without 128k tokens.
    old_trigger = settings.compact_trigger_tokens
    old_keep = settings.compact_keep_turns
    try:
        settings.compact_trigger_tokens = 8_000
        settings.compact_keep_turns = 3

        seed_user_assistant_turns(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            n_pairs=30,
            chars_per_msg=3000,
        )

        before = _assembled_tokens(project_id, run_id, thread_id)
        assert before > 5_000, f"precondition: history should be large, got {before}"

        res = tool_runtime.execute(
            project_id=project_id,
            run_id=run_id,
            call=ToolCall(
                tool_call_id=f"tc_{uuid.uuid4().hex[:8]}",
                name="CompactContext",
                arguments={"reason": "audit_tc_compact_01"},
            ),
            assistant_message_id="msg_audit",
        )
        assert res.get("ok") is True

        after = _assembled_tokens(project_id, run_id, thread_id)
        # Expect significant drop once assembler respects marker.
        assert after < before * 0.5, (
            f"assembled tokens should drop ≥50% after compact: before={before} after={after}"
        )
    finally:
        settings.compact_trigger_tokens = old_trigger
        settings.compact_keep_turns = old_keep


def test_compact_writes_marker_and_assembler_trims_history():
    """Marker exists; physical turns are NOT superseded, but assembler trims by the marker."""
    from app.db import store as db_mod

    project_id, run_id, thread_id = mk_project_and_run(name_prefix="compact_doc")

    seed_user_assistant_turns(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        n_pairs=8,
        chars_per_msg=500,
    )

    turns_before = db_mod.db_store.list_turns_with_parts(
        project_id=project_id, run_id=run_id, include_superseded=False, limit=500
    )

    tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id=f"tc_{uuid.uuid4().hex[:8]}",
            name="CompactContext",
            arguments={"reason": "audit_doc"},
        ),
        assistant_message_id="msg_audit",
    )

    marker = db_mod.db_store.get_latest_compact_marker(project_id=project_id, thread_id=thread_id)
    assert marker is not None, "compact should write context_compact_marker"

    turns_after = db_mod.db_store.list_turns_with_parts(
        project_id=project_id, run_id=run_id, include_superseded=False, limit=500
    )
    # Physical turns are not superseded/deleted by compact (append-only marker).
    assert len(turns_after) == len(turns_before), "turns are not superseded/truncated"

    # ...but the assembler now respects the marker and trims old user history.
    assembled = assemble_context(
        project_id=project_id, run_id=run_id, user_text="", thread_id=thread_id
    )
    user_msgs = [m for m in assembled.messages if m.get("role") == "user"]
    user_turns_before = sum(1 for t in turns_before if t.get("role") == "user")
    assert len(user_msgs) < user_turns_before, "assembler should drop user turns before cutoff"
