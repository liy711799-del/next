"""pytest-bdd steps for agent_tools_alignment.feature."""
from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenarios, then, when

from app.agentbase.tools.runtime import ToolCall, tool_runtime

scenarios("../features/agent_tools_alignment.feature")


@pytest.fixture
def context():
    return {}


@given("LaunchPad 已被 mock")
def mock_launchpad(context, tmp_path):
    wf_dir = tmp_path / "workspace" / "wf"
    wf_dir.mkdir(parents=True)
    (wf_dir / "workflow.yaml").write_text("name: test\n", encoding="utf-8")
    (wf_dir / "main.py").write_text("print('ok')\n", encoding="utf-8")
    context["wf_dir"] = "wf"
    context["tmp_path"] = tmp_path

    mock_submit = MagicMock(return_value={"job_id": "job-bdd-001", "status": "SUBMITTED"})
    mock_get = MagicMock(return_value={"job_id": "job-bdd-001", "status": "RUNNING", "prefect_flow_run_id": "flow-abc"})
    context["mock_submit"] = mock_submit
    context["mock_get"] = mock_get

    client_ctx = MagicMock()
    client_ctx.__enter__ = MagicMock(return_value=client_ctx)
    client_ctx.__exit__ = MagicMock(return_value=False)
    client_ctx.submit_job = mock_submit
    client_ctx.get_job = mock_get
    context["client_ctx"] = client_ctx


@when("调用 TriggerWorkflow")
def call_trigger_workflow(context):
    patches = [
        patch("app.agentbase.tools.runtime.workspace_root", return_value=context["tmp_path"] / "workspace"),
        patch("app.agentbase.tools.runtime.db_store"),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
        patch("app.agentbase.tools._workflow_adapter.event_bus"),
        patch("app.agentbase.tools._workflow_adapter.LaunchpadClient", return_value=context["client_ctx"]),
        patch("app.agentbase.tools._workflow_adapter.time.sleep"),
    ]
    for p in patches:
        p.start()
    context["patches"] = patches

    result = tool_runtime._execute_inner(
        project_id="proj-bdd",
        run_id="run-bdd",
        call=ToolCall(
            tool_call_id="tc-bdd",
            name="TriggerWorkflow",
            arguments={"workflow_dir": context["wf_dir"], "inputs": {"x": 1}},
        ),
        assistant_message_id="msg-bdd",
    )
    context["result"] = result


@then("应走 _workflow_adapter 且返回 job_id")
def assert_trigger_workflow_result(context):
    result = context["result"]
    assert result.get("job_id") == "job-bdd-001"
    context["mock_submit"].assert_called_once()
    for p in context.get("patches", []):
        p.stop()


@given("存在一个测试 docx 文档")
def seed_docx(context, tmp_path):
    doc_path = tmp_path / "sample.docx"
    # Minimal valid docx (Office Open XML zip)
    content_types = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""
    rels = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    document = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body><w:p><w:r><w:t>BDD 测试正文</w:t></w:r></w:p></w:body>
</w:document>""".encode("utf-8")
    with zipfile.ZipFile(doc_path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document)
    context["doc_path"] = doc_path
    context["tmp_path"] = tmp_path


@when("调用 ReadDocument")
def call_read_document(context):
    with patch("app.agentbase.tools.runtime.workspace_root", return_value=context["tmp_path"]), \
         patch("app.agentbase.tools.runtime.db_store"), \
         patch("app.agentbase.tools.runtime.event_bus"), \
         patch("app.agentbase.tools.runtime.emit_tool_stream"):
        context["read_result"] = tool_runtime._execute_inner(
            project_id="proj-bdd",
            run_id="run-bdd",
            call=ToolCall(
                tool_call_id="tc-rd",
                name="ReadDocument",
                arguments={"path": "sample.docx"},
            ),
            assistant_message_id="msg-rd",
        )


@then("返回解析文本且不依赖 markitdown")
def assert_read_document(context):
    result = context["read_result"]
    assert result["ok"] is True
    assert "BDD 测试正文" in result["content"]
    import importlib.util
    assert importlib.util.find_spec("markitdown") is None or "markitdown" not in open(
        Path(__file__).resolve().parents[3] / "app" / "agentbase" / "tools" / "runtime.py",
        encoding="utf-8",
    ).read()


@when("扫描 backend app 源码 import")
def scan_imports(context):
    from tests.test_backend_does_not_use_agent_tools import _scan, _BACKEND_ROOT

    violations: list[str] = []
    for py in _BACKEND_ROOT.rglob("*.py"):
        violations.extend(_scan(py))
    context["import_violations"] = violations


@then("只允许 agent_tools.core.* 子包")
def assert_no_forbidden_imports(context):
    violations = context["import_violations"]
    assert not violations, "backend 只允许 import agent_tools.core.*：\n  " + "\n  ".join(violations)
