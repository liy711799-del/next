"""
测试工具注册层 schema 注册与 dispatch 路由。

模块：
  - app.agentbase.tools.registry（system_tools schema）
  - app.agentbase.tools.runtime（_execute_inner dispatch）
"""
from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import pytest

from app.agentbase.tools.registry import system_tools
from app.agentbase.tools.runtime import ToolCall, ToolError, tool_runtime


# ---------------------------------------------------------------------------
# TriggerWorkflow 出现在 system_tools() schema 中
# ---------------------------------------------------------------------------


class TestTriggerWorkflowSchema:
    def test_register_workflow_in_system_tools(self):
        """TriggerWorkflow schema 应注册到 system_tools()。"""
        tools = system_tools()
        names = {t["function"]["name"] for t in tools}
        assert "TriggerWorkflow" in names

    def test_register_workflow_schema_has_required_params(self):
        """TriggerWorkflow V3 schema: workflow_dir 为 required，inputs 可选，无 name/production_inputs。"""
        tools = system_tools()
        schema = next(t for t in tools if t["function"]["name"] == "TriggerWorkflow")
        params = schema["function"]["parameters"]
        props = params["properties"]
        required = set(params["required"])

        assert "workflow_dir" in props
        assert "inputs" in props
        assert "name" not in props, "V3 schema 不含 name"
        assert "production_inputs" not in props, "V3 schema 不含 production_inputs"
        assert "workflow_dir" in required
        assert "inputs" not in required, "inputs 为可选参数"


