"""
TDD - TC-V3-RW-001 ~ 007
测试 TriggerWorkflow 工具 V3 dispatch 行为。

设计来源：LaunchPad V3 §3 TriggerWorkflow 工具规范
模块：app.agentbase.tools.runtime（TriggerWorkflow dispatch）

V3 行为变化（对比旧版）：
  旧版: _build_register_workflow_preview → _stash_approval_required → ApprovalSuspended
  V3:  build_workflow_zip(workflow_dir) → LaunchpadClient.submit_job(zip, inputs)
       → handle_job(job, run_id) → 直接返回，不弹 approval gate

核心约束：
  - TriggerWorkflow 必须构建 zip 并调用 submit_job，不再弹 ApprovalSuspended
  - zip 必须包含 workflow.yaml 和 scripts/ 目录下的脚本
  - workflow_dir 指向的目录必须存在且含 workflow.yaml，否则抛 ToolError
  - inputs 直接透传给 submit_job（runtime_inputs）
  - 最终返回 handle_job 的结果
  - V3 schema：不含 name / production_inputs 字段，含 workflow_dir + optional inputs
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from app.agentbase.tools.runtime import ApprovalSuspended, ToolCall, ToolError, tool_runtime


# ---------------------------------------------------------------------------
# 辅助
# ---------------------------------------------------------------------------


def _pending_job(job_id: str = "j-rw-001") -> dict:
    return {"job_id": job_id, "status": "PENDING", "output_base_dir": f"/app/outputs/{job_id}/"}


def _completed_job(outputs: dict, job_id: str = "j-rw-001") -> dict:
    return {
        "job_id": job_id,
        "status": "COMPLETED",
        "tasks": [{"name": "extract", "status": "COMPLETED", "outputs": outputs}],
        "outputs": outputs,
        "error": None,
    }


def _make_workspace(tmp_path: Path) -> tuple[Path, Path]:
    """构造标准 workspace：workspace-relative script 路径。返回 (wf_dir, workspace_root)。"""
    wf_dir = tmp_path / "lab" / "workflows" / "mes_casting"
    lab_scripts = tmp_path / "lab" / "scripts"
    wf_dir.mkdir(parents=True)
    lab_scripts.mkdir(parents=True)

    (wf_dir / "workflow.yaml").write_text(
        "name: mes_casting\nversion: v1\ntasks:\n"
        "  - name: extract\n    script: lab/scripts/extract.py\n",
        encoding="utf-8",
    )
    (lab_scripts / "extract.py").write_text(
        "def run(inputs, outputs):\n    return {'rows': 10}\n",
        encoding="utf-8",
    )
    return wf_dir, tmp_path


# ---------------------------------------------------------------------------
# TC-V3-RW-001：TriggerWorkflow 调用 submit_job，不抛 ApprovalSuspended
# ---------------------------------------------------------------------------


class TestTriggerWorkflowCallsSubmitJob:
    def test_submit_job_called_no_approval_suspended(self, tmp_path):
        """
        TC-V3-RW-001: TriggerWorkflow dispatch 必须调用 LaunchpadClient.submit_job，
        不得抛出 ApprovalSuspended（V3 不再需要 approval gate）。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)
        job_pending = _pending_job()
        job_done = _completed_job({})

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.tools.runtime.handle_job", return_value=job_done):
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.return_value = job_pending

            # 不应抛 ApprovalSuspended
            result = tool_runtime._execute_inner(
                project_id="proj-1",
                run_id="run-rw-1",
                call=ToolCall(
                    tool_call_id="tc-rw-1",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {},
                    },
                ),
                assistant_message_id=None,
            )

        mock_cls.return_value.submit_job.assert_called_once()
        assert result["status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# TC-V3-RW-002：submit_job 收到的 zip_bytes 是合法 zip，含 workflow.yaml
# ---------------------------------------------------------------------------


class TestTriggerWorkflowZipIsValid:
    def test_zip_bytes_passed_to_submit_job_is_valid_zip(self, tmp_path):
        """
        TC-V3-RW-002: 传给 submit_job 的 zip_bytes 必须是合法 zip，
        且包含 workflow.yaml 和 scripts/ 下的脚本。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)
        job_pending = _pending_job()
        job_done = _completed_job({})
        captured = {}

        def capture_submit(**kwargs):
            captured["zip_bytes"] = kwargs.get("zip_bytes")
            return job_pending

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.tools.runtime.handle_job", return_value=job_done):
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.side_effect = capture_submit

            tool_runtime._execute_inner(
                project_id="proj-1",
                run_id="run-rw-2",
                call=ToolCall(
                    tool_call_id="tc-rw-2",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {},
                    },
                ),
                assistant_message_id=None,
            )

        assert "zip_bytes" in captured, "submit_job 未被调用"
        zip_bytes = captured["zip_bytes"]
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            assert "package/workflow.yaml" in names, \
                f"zip 缺少 package/workflow.yaml（LaunchPad V3 规范），namelist={names}"
            assert any(n.startswith("package/scripts/") and n.endswith(".py") for n in names), \
                f"zip 缺少 package/scripts/*.py，namelist={names}"


# ---------------------------------------------------------------------------
# TC-V3-RW-003：inputs 透传给 submit_job
# ---------------------------------------------------------------------------


class TestTriggerWorkflowInputsPassThrough:
    def test_inputs_passed_to_submit_job(self, tmp_path):
        """
        TC-V3-RW-003: TriggerWorkflow 的 inputs 参数应原样传给 submit_job(inputs=...)。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)
        job_pending = _pending_job()
        job_done = _completed_job({})

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.tools.runtime.handle_job", return_value=job_done):
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.return_value = job_pending

            tool_runtime._execute_inner(
                project_id="proj-1",
                run_id="run-rw-3",
                call=ToolCall(
                    tool_call_id="tc-rw-3",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {"data_path": "/app/external/C1L1/data.csv"},
                    },
                ),
                assistant_message_id=None,
            )

        call_kwargs = mock_cls.return_value.submit_job.call_args.kwargs
        assert call_kwargs["inputs"]["data_path"] == "/app/external/C1L1/data.csv"


# ---------------------------------------------------------------------------
# TC-V3-RW-004：handle_job 被调用，传入 submit_job 结果和 run_id
# ---------------------------------------------------------------------------


class TestTriggerWorkflowHandleJobCalled:
    def test_handle_job_called_with_submit_result_and_run_id(self, tmp_path):
        """
        TC-V3-RW-004: submit_job 的返回值应传给 handle_job，
        handle_job 的返回值即为 TriggerWorkflow 的最终结果。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)
        job_pending = _pending_job("j-rw-004")
        final = _completed_job({"registered": True}, "j-rw-004")

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.tools.runtime.handle_job", return_value=final) as mock_handle:
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.return_value = job_pending

            result = tool_runtime._execute_inner(
                project_id="proj-1",
                run_id="run-rw-4",
                call=ToolCall(
                    tool_call_id="tc-rw-4",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {},
                    },
                ),
                assistant_message_id=None,
            )

        mock_handle.assert_called_once_with(job_pending, project_id="proj-1", run_id="run-rw-4")
        assert result["status"] == "COMPLETED"
        assert result["outputs"]["registered"] is True


# ---------------------------------------------------------------------------
# TC-V3-RW-005：workflow_dir 下缺少 workflow.yaml → ToolError，不调 submit_job
# ---------------------------------------------------------------------------


class TestTriggerWorkflowMissingYaml:
    def test_missing_workflow_yaml_raises_tool_error(self, tmp_path):
        """
        TC-V3-RW-005: workflow_dir 下不存在 workflow.yaml 时，
        应抛出 ToolError，不调用 submit_job。
        """
        ws_root = tmp_path
        empty_dir = tmp_path / "lab" / "workflows" / "empty_wf"
        empty_dir.mkdir(parents=True)

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls:
            mock_db.get_thread_id.return_value = "thread-001"

            with pytest.raises(ToolError) as exc_info:
                tool_runtime._execute_inner(
                    project_id="proj-1",
                    run_id="run-rw-5",
                    call=ToolCall(
                        tool_call_id="tc-rw-5",
                        name="TriggerWorkflow",
                        arguments={
                            "workflow_dir": "lab/workflows/empty_wf",
                            "inputs": {},
                        },
                    ),
                    assistant_message_id=None,
                )

        assert "workflow.yaml" in str(exc_info.value)
        mock_cls.return_value.submit_job.assert_not_called()


# ---------------------------------------------------------------------------
# TC-V3-RW-006：脚本文件缺失 → ToolError，不调 submit_job
# ---------------------------------------------------------------------------


class TestTriggerWorkflowMissingScript:
    def test_missing_script_file_raises_tool_error(self, tmp_path):
        """
        TC-V3-RW-006: workflow.yaml 中引用的脚本文件不存在时，
        应抛出 ToolError，不调用 submit_job。
        """
        ws_root = tmp_path
        wf_dir = tmp_path / "lab" / "workflows" / "broken_wf"
        wf_dir.mkdir(parents=True)

        (wf_dir / "workflow.yaml").write_text(
            "name: broken_wf\nversion: v1\ntasks:\n"
            "  - name: missing_step\n    script: lab/scripts/missing.py\n",
            encoding="utf-8",
        )
        # lab/scripts/missing.py 故意不创建

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls:
            mock_db.get_thread_id.return_value = "thread-001"

            with pytest.raises(ToolError) as exc_info:
                tool_runtime._execute_inner(
                    project_id="proj-1",
                    run_id="run-rw-6",
                    call=ToolCall(
                        tool_call_id="tc-rw-6",
                        name="TriggerWorkflow",
                        arguments={
                            "workflow_dir": "lab/workflows/broken_wf",
                            "inputs": {},
                        },
                    ),
                    assistant_message_id=None,
                )

        assert "missing.py" in str(exc_info.value)
        mock_cls.return_value.submit_job.assert_not_called()


# ---------------------------------------------------------------------------
# TC-V3-RW-007：V3 schema 检查 — name/production_inputs 已移除，含 inputs（可选）
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# TC-V3-RW-008：workflow.yaml 语法错误 → ToolError，不发 HTTP 请求
# ---------------------------------------------------------------------------


class TestTriggerWorkflowInvalidYaml:
    def test_invalid_yaml_syntax_raises_tool_error(self, tmp_path):
        """
        TC-V3-RW-008: workflow.yaml 存在但 YAML 语法不合法时，
        应抛出 ToolError，不调用 submit_job。
        """
        ws_root = tmp_path
        wf_dir = tmp_path / "lab" / "workflows" / "bad_yaml_wf"
        wf_dir.mkdir(parents=True)
        # 写入语法错误的 YAML（缩进错误 + 重复 key）
        (wf_dir / "workflow.yaml").write_text(
            "name: bad\nversion: v1\ntasks:\n  - name: foo\n   invalid_indent: [\n",
            encoding="utf-8",
        )

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls:
            mock_db.get_thread_id.return_value = "thread-001"

            with pytest.raises(ToolError) as exc_info:
                tool_runtime._execute_inner(
                    project_id="proj-1",
                    run_id="run-rw-8",
                    call=ToolCall(
                        tool_call_id="tc-rw-8",
                        name="TriggerWorkflow",
                        arguments={
                            "workflow_dir": "lab/workflows/bad_yaml_wf",
                            "inputs": {},
                        },
                    ),
                    assistant_message_id=None,
                )

        assert "workflow.yaml" in str(exc_info.value)
        mock_cls.return_value.submit_job.assert_not_called()


# ---------------------------------------------------------------------------
# TC-AN-E2E-001：单 task 探索成功，返回 task outputs
# ---------------------------------------------------------------------------


class TestTriggerWorkflowE2ESingleTaskSuccess:
    def test_single_task_exploration_returns_task_outputs(self, tmp_path):
        """
        TC-AN-E2E-001: 单 task 探索包执行成功时，TriggerWorkflow 应返回完整结果，
        包含 status=COMPLETED 和 tasks[0].outputs.entity_count=42。
        POST 调用 1 次（zip+inputs），GET 轮询至少 1 次。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)

        job_pending = _pending_job("e2e-001")
        job_done = {
            "job_id": "e2e-001",
            "status": "COMPLETED",
            "tasks": [
                {"name": "extract", "status": "COMPLETED", "outputs": {"entity_count": 42}},
            ],
            "outputs": {"entity_count": 42},
            "error": None,
        }

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=job_done), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time"):
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.return_value = job_pending

            result = tool_runtime._execute_inner(
                project_id="proj-e2e",
                run_id="run-e2e-001",
                call=ToolCall(
                    tool_call_id="tc-e2e-1",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {"heat_plan_csv": "/app/external/C1L1/data.csv"},
                    },
                ),
                assistant_message_id=None,
            )

        assert result["status"] == "COMPLETED"
        assert result["tasks"][0]["outputs"]["entity_count"] == 42
        # inputs 必须透传给 submit_job
        call_kwargs = mock_cls.return_value.submit_job.call_args.kwargs
        assert call_kwargs["inputs"]["heat_plan_csv"] == "/app/external/C1L1/data.csv"


# ---------------------------------------------------------------------------
# TC-AN-E2E-002：LaunchPad 返回 FAILED，error 字段透传给 LLM
# ---------------------------------------------------------------------------


class TestTriggerWorkflowE2EFailed:
    def test_launchpad_failed_error_transparent(self, tmp_path):
        """
        TC-AN-E2E-002: LaunchPad 执行 FAILED 时，TriggerWorkflow 应返回 status=FAILED
        且 tasks 中的 error 字段透传，不抛异常。
        """
        wf_dir, ws_root = _make_workspace(tmp_path)

        job_pending = _pending_job("e2e-002")
        job_failed = {
            "job_id": "e2e-002",
            "status": "FAILED",
            "tasks": [
                {"name": "extract", "status": "FAILED", "error": "KeyError: 'HEAT_NO'"},
            ],
            "error": "KeyError: 'HEAT_NO'",
        }

        with patch("app.agentbase.tools.runtime.db_store") as mock_db, \
             patch("app.agentbase.tools.runtime.workspace_root", return_value=ws_root), \
             patch("app.agentbase.tools.runtime.LaunchpadClient") as mock_cls, \
             patch("app.agentbase.launchpad_client._launchpad_get_job", return_value=job_failed), \
             patch("app.agentbase.launchpad_client.event_bus"), \
             patch("app.agentbase.launchpad_client.time"):
            mock_db.get_thread_id.return_value = "thread-001"
            mock_cls.return_value.submit_job.return_value = job_pending

            result = tool_runtime._execute_inner(
                project_id="proj-e2e",
                run_id="run-e2e-002",
                call=ToolCall(
                    tool_call_id="tc-e2e-2",
                    name="TriggerWorkflow",
                    arguments={
                        "workflow_dir": "lab/workflows/mes_casting",
                        "inputs": {},
                    },
                ),
                assistant_message_id=None,
            )

        assert result["status"] == "FAILED"
        assert result["tasks"][0]["error"] == "KeyError: 'HEAT_NO'"


# ---------------------------------------------------------------------------
# TC-V3-RW-007：V3 schema 检查 — name/production_inputs 已移除，含 inputs（可选）
# ---------------------------------------------------------------------------


class TestTriggerWorkflowSchemaV3:
    def test_no_name_no_production_inputs_in_schema(self):
        """
        TC-V3-RW-007: V3 TriggerWorkflow schema 不应含 name / production_inputs 字段。
        V3 通过 zip package 传递脚本，不再需要分步注册脚本 + 生产 inputs 替换。
        """
        from app.agentbase.tools.registry import system_tools

        tools = system_tools()
        schema = next(t for t in tools if t["function"]["name"] == "TriggerWorkflow")
        props = schema["function"]["parameters"]["properties"]

        assert "name" not in props, "V3 TriggerWorkflow schema 不应包含 name（已废弃）"
        assert "production_inputs" not in props, \
            "V3 TriggerWorkflow schema 不应包含 production_inputs（已废弃）"
        assert "workflow_dir" in props, "V3 TriggerWorkflow schema 必须包含 workflow_dir"
        assert "inputs" in props, "V3 TriggerWorkflow schema 必须包含 inputs（可选，runtime_inputs）"
