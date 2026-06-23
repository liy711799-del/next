"""
TC-BASH-TIMEOUT-01: Bash 无 timeout_s 时应有默认上限。

当前 R-P0-003：无默认超时，sleep 可无限挂起。
"""
from __future__ import annotations

import time
import uuid

import pytest

from app.agentbase.tools.runtime import ToolError, tool_runtime
from app.db.store import db_store

from .conftest import mk_project_and_run

DEFAULT_BASH_TIMEOUT_S = 30.0  # desired default


def _approve_bash(project_id: str, run_id: str, command: str, *, timeout_s: float | None = None) -> dict:
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    approval_id = f"appr_{uuid.uuid4().hex[:10]}"
    tool_call_id = f"tc_{uuid.uuid4().hex[:10]}"
    args: dict = {"command": command}
    if timeout_s is not None:
        args["timeout_s"] = timeout_s

    db_store.create_tool_approval_request(
        project_id=project_id,
        approval_id=approval_id,
        run_id=run_id,
        thread_id=thread_id,
        assistant_message_id=None,
        tool_call_id=tool_call_id,
        tool_name="Bash",
        arguments=args,
        preview={"tool_name": "Bash", "command_preview": command, "cwd": "/"},
    )
    return tool_runtime.execute_approval_decision(
        project_id=project_id,
        run_id=run_id,
        approval_id=approval_id,
        decision="APPROVED",
    )


def test_bash_with_explicit_short_timeout_terminates():
    project_id, run_id, _ = mk_project_and_run(name_prefix="bash_timeout_ok")
    t0 = time.monotonic()
    result = _approve_bash(project_id, run_id, "sleep 60", timeout_s=1.0)
    elapsed = time.monotonic() - t0
    assert result.get("ok") is False
    assert "bash_timeout" in str(result.get("error_message") or "")
    assert elapsed < 10


def test_bash_without_timeout_hangs_beyond_threshold():
    """Document R-P0-003: sleep 5 without timeout_s completes; sleep 9999 would hang."""
    project_id, run_id, _ = mk_project_and_run(name_prefix="bash_no_timeout")

    t0 = time.monotonic()
    result = _approve_bash(project_id, run_id, "sleep 3")
    elapsed = time.monotonic() - t0
    assert result.get("ok") is True
    assert elapsed >= 2.5, "short sleep should run to completion when no timeout"
    # No timeout_s in args means no bash_timeout for long commands.
    assert "timeout_s" not in (db_store.get_tool_approval(
        project_id=project_id, approval_id=result.get("approval_id", "")
    ).get("arguments") or {})


def test_bash_default_timeout_is_applied_when_omitted():
    """R-P0-003 fixed: a hard default timeout is enforced when timeout_s is omitted."""
    from app.settings import settings

    project_id, run_id, _ = mk_project_and_run(name_prefix="bash_default_timeout")
    old = settings.bash_default_timeout_s
    try:
        settings.bash_default_timeout_s = 1.0  # shrink so the test is fast
        t0 = time.monotonic()
        result = _approve_bash(project_id, run_id, "sleep 60")  # no timeout_s
        elapsed = time.monotonic() - t0
        assert result.get("ok") is False
        assert "bash_timeout" in str(result.get("error_message") or "")
        assert elapsed < 10, "default timeout should terminate the hung command quickly"
    finally:
        settings.bash_default_timeout_s = old
