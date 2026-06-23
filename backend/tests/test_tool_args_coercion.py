from __future__ import annotations

import time

import pytest

from app.agentbase.tools.runtime import ApprovalSuspended, ToolCall, ToolError, ToolRuntime
from app.db.store import db_store
from app.workspace.paths import ensure_workspace_layout


def _new_project_and_run():
    project_id = db_store.create_project(owner_id="user_test", name=f"test_tool_args_coercion_{int(time.time())}").project_id
    created = db_store.create_run(project_id=project_id, name="test_run", dataset_dir=None)
    ensure_workspace_layout(project_id)
    return project_id, created.run_id


class TestToolArgsCoercion:
    def test_writefile_accepts_json_string_arguments_and_stashes(self):
        project_id, run_id = _new_project_and_run()
        rt = ToolRuntime()

        call = ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="WriteFile",
            # Use an allowlisted prefix for this repo's tool runtime.
            arguments='{"path":"atoms/x.md","content":"hi\\n"}',
        )

        with pytest.raises(ApprovalSuspended):
            rt.execute(project_id=project_id, run_id=run_id, call=call, assistant_message_id=None)

    def test_listdir_accepts_json_string_arguments(self):
        project_id, run_id = _new_project_and_run()
        rt = ToolRuntime()

        call = ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="ListDir",
            arguments='{"path":"/"}',
        )

        out = rt.execute(project_id=project_id, run_id=run_id, call=call, assistant_message_id=None)
        assert out.get("ok") is True
        assert out.get("tool_name") == "ListDir"
        assert isinstance(out.get("entries"), list)

    def test_invalid_json_string_arguments_errors(self):
        project_id, run_id = _new_project_and_run()
        rt = ToolRuntime()

        call = ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="ListDir",
            arguments="{not_json",
        )

        out = rt.execute(project_id=project_id, run_id=run_id, call=call, assistant_message_id=None)
        assert out.get("ok") is False
        assert out.get("error_type") == "ToolError"
        assert "invalid_tool_arguments_json:ListDir" in str(out.get("error_message") or "")

    def test_non_object_json_arguments_errors(self):
        project_id, run_id = _new_project_and_run()
        rt = ToolRuntime()

        call = ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="ListDir",
            arguments="[]",
        )

        out = rt.execute(project_id=project_id, run_id=run_id, call=call, assistant_message_id=None)
        assert out.get("ok") is False
        assert out.get("error_type") == "ToolError"
        assert "invalid_tool_arguments_type:ListDir" in str(out.get("error_message") or "")

