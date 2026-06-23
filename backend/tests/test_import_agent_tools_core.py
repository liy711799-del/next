"""部署 sanity：backend 运行时必须能 import agent_tools.core。"""
from __future__ import annotations


def test_can_import_core_launchpad_client():
    from agent_tools.core.launchpad import LaunchpadClient
    assert LaunchpadClient is not None


def test_can_import_core_package_builder():
    from agent_tools.core.package_builder import build_workflow_package_zip
    assert build_workflow_package_zip is not None


def test_can_import_core_schemas():
    from agent_tools.core.schemas import TRIGGER_WORKFLOW, ToolSpec
    assert TRIGGER_WORKFLOW.name == "TriggerWorkflow"
    assert isinstance(TRIGGER_WORKFLOW, ToolSpec)
