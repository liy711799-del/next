"""
TC-BASH-ENV-01: 批准的 Bash 不应泄露敏感环境变量。

当前 R-P0-004：继承完整 os.environ。
"""
from __future__ import annotations

import os
import time
import uuid

import pytest

from app.agentbase.tools.runtime import tool_runtime
from app.db.store import db_store

from .conftest import mk_project_and_run

SENSITIVE_KEYS = ("JWT_SECRET", "SEARCH_API_KEY", "LLM_PROFILES_JSON", "AUDIT_LEAK_MARKER")


@pytest.fixture()
def seeded_env(monkeypatch):
    monkeypatch.setenv("AUDIT_LEAK_MARKER", "super_secret_audit_value_12345")
    monkeypatch.setenv("JWT_SECRET", "audit_test_jwt_secret_do_not_leak")
    yield


def test_bash_env_leaks_sensitive_variables(seeded_env):
    """Document current behavior: printenv exposes inherited secrets."""
    project_id, run_id, _thread_id = mk_project_and_run(name_prefix="bash_env")
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    approval_id = f"appr_{uuid.uuid4().hex[:10]}"
    tool_call_id = f"tc_{uuid.uuid4().hex[:10]}"

    db_store.create_tool_approval_request(
        project_id=project_id,
        approval_id=approval_id,
        run_id=run_id,
        thread_id=thread_id,
        assistant_message_id=None,
        tool_call_id=tool_call_id,
        tool_name="Bash",
        arguments={"command": "printenv | sort"},
        preview={"tool_name": "Bash", "command_preview": "printenv", "cwd": "/"},
    )

    result = tool_runtime.execute_approval_decision(
        project_id=project_id,
        run_id=run_id,
        approval_id=approval_id,
        decision="APPROVED",
    )
    assert result.get("ok") is True
    out = (result.get("stdout_tail") or "") + (result.get("stderr_tail") or "")

    leaked = [k for k in SENSITIVE_KEYS if k in out and os.environ.get(k, "") in out]
    # This test DOCUMENTS the vulnerability: today secrets leak.
    assert leaked, (
        "expected sensitive env vars in bash output (documents R-P0-004); "
        "if empty, env isolation may have been fixed"
    )


@pytest.mark.xfail(strict=True, reason="R-P0-004: desired behavior — env whitelist")
def test_bash_env_should_not_leak_secrets(seeded_env):
    """期望行为：批准后 stdout 不含敏感 key。"""
    project_id, run_id, _thread_id = mk_project_and_run(name_prefix="bash_env_desired")
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    approval_id = f"appr_{uuid.uuid4().hex[:10]}"
    tool_call_id = f"tc_{uuid.uuid4().hex[:10]}"

    db_store.create_tool_approval_request(
        project_id=project_id,
        approval_id=approval_id,
        run_id=run_id,
        thread_id=thread_id,
        assistant_message_id=None,
        tool_call_id=tool_call_id,
        tool_name="Bash",
        arguments={"command": "printenv | grep -i secret || true"},
        preview={"tool_name": "Bash", "command_preview": "printenv", "cwd": "/"},
    )

    result = tool_runtime.execute_approval_decision(
        project_id=project_id,
        run_id=run_id,
        approval_id=approval_id,
        decision="APPROVED",
    )
    out = (result.get("stdout_tail") or "") + (result.get("stderr_tail") or "")
    for key in SENSITIVE_KEYS:
        val = os.environ.get(key, "")
        if val:
            assert val not in out, f"secret value for {key} leaked in bash output"
