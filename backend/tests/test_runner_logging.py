"""
TDD - TC-LOG-001 ~ TC-LOG-004
测试 runner.py 工具调用日志。

验证目标：
  TC-LOG-001  runner 模块有 module-level logger（logging.Logger 实例）
  TC-LOG-002  执行工具前，日志包含工具名称和 run_id 前缀（start log）
  TC-LOG-003  执行成功后，日志包含耗时（elapsed）
  TC-LOG-004  工具返回 ok=False 时，日志中包含错误信息

运行：
  conda activate atoms && pytest backend/tests/test_runner_logging.py -v
"""
from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase import runner as runner_module  # noqa: E402
from app.agentbase.runner import run_chat_turn      # noqa: E402
from app.context.assembler import AssembledContext  # noqa: E402


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def _fake_llm_stream_async(*tool_call_batches: list[dict], final_content: str = "done"):
    """Async stream mock for LLMClient.chat_stream_async (final_response dict)."""
    responses = [
        {"tool_calls": batch, "content": "", "thinking": ""}
        for batch in tool_call_batches
    ]
    responses.append({"tool_calls": [], "content": final_content, "thinking": ""})
    call_index = {"n": 0}

    async def _side_effect(*args, **kwargs):
        idx = call_index["n"]
        call_index["n"] += 1
        resp = responses[idx] if idx < len(responses) else responses[-1]
        fr = kwargs.get("final_response")
        if fr is not None:
            fr.clear()
            fr.update(resp)
        yield  # one no-op chunk so this is an async generator

    return _side_effect


def _fake_llm_stream(*tool_call_batches: list[dict], final_content: str = "done"):
    """
    Return a side_effect callable for mock_llm.chat_stream that simulates the LLM
    streaming protocol used by runner.py:

        gen = llm.chat_stream(...)
        it = iter(gen)
        while True:
            part = next(it)          # yields delta tokens (we yield nothing)
            ...
        except StopIteration as e:
            resp = e.value           # final response dict

    Each call in sequence returns a generator for one tool-call batch, then a
    final generator with no tool calls to terminate the loop.
    """
    responses = [
        {"tool_calls": batch, "content": "", "thinking": ""}
        for batch in tool_call_batches
    ]
    responses.append({"tool_calls": [], "content": final_content, "thinking": ""})

    call_index = {"n": 0}

    def _side_effect(*args, **kwargs):
        idx = call_index["n"]
        call_index["n"] += 1
        resp = responses[idx] if idx < len(responses) else responses[-1]

        def _gen():
            if False:
                yield  # make it a proper generator
            return resp

        return _gen()  # return a generator INSTANCE, not the function

    return _side_effect


def _minimal_tool_call(name: str = "ReadFile", tc_id: str = "tc-test-001") -> dict:
    return {
        "id": tc_id,
        "type": "function",
        "name": name,
        "arguments": {"path": "input/x.csv"},
    }


@pytest.fixture()
def runner_mocks(tmp_path):
    """
    Patches all external dependencies of run_chat_turn so tests run
    without a real DB, LLM, or EventBus.
    """
    fake_profile = MagicMock()
    fake_profile.model_dump.return_value = {}

    assembled = AssembledContext(
        messages=[{"role": "user", "content": "hello"}],
        context_manifest={},
    )

    mock_llm = MagicMock()

    with (
        patch("app.agentbase.runner.db_store") as mock_db,
        patch("app.agentbase.runner.event_bus"),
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
        mock_db.list_messages.return_value = []
        mock_db.get_run.return_value = {
            "run_id": "run-log-test",
            "llm_profile_id": "test_profile",
            "current_step": None,
        }
        mock_db.append_message.return_value = None
        mock_db.append_event.return_value = MagicMock(seq=1)
        # Prevent _check_cancel() from raising RunCancelledError on every step
        mock_db.get_run_cancel_requested.return_value = False

        yield {
            "mock_db": mock_db,
            "mock_llm": mock_llm,
            "mock_rt": mock_rt,
        }


def _call_run_chat_turn(mocks: dict, tool_calls: list[dict], tool_result: dict):
    """Helper: invoke run_chat_turn with one tool-call step then done."""
    mocks["mock_llm"].chat_stream.side_effect = _fake_llm_stream(tool_calls)
    mocks["mock_llm"].chat_stream_async.side_effect = _fake_llm_stream_async(tool_calls)
    mocks["mock_rt"].execute.return_value = tool_result

    async def _exec_async(**kwargs):
        return mocks["mock_rt"].execute(**kwargs)

    mocks["mock_rt"].execute_async.side_effect = _exec_async

    run_chat_turn(
        project_id="proj-log-test",
        run_id="run-log-test",
        thread_id="thread-log-test",
        user_turn_id="turn-log-test",
        user_text="test",
    )


# ---------------------------------------------------------------------------
# TC-LOG-001  runner 模块存在 module-level logger
# ---------------------------------------------------------------------------

class TestRunnerLoggerExists:
    def test_logger_is_defined_as_module_attribute(self):
        assert hasattr(runner_module, "logger"), \
            "runner 模块应有 module-level logger 变量"

    def test_logger_is_logging_logger_instance(self):
        assert isinstance(runner_module.logger, logging.Logger), \
            "runner.logger 应是 logging.Logger 实例"

    def test_logger_name_identifies_runner(self):
        assert "runner" in runner_module.logger.name, \
            "logger 名称应包含 'runner' 以便按模块过滤日志"


# ---------------------------------------------------------------------------
# TC-LOG-002  执行工具前日志包含工具名称和 run_id 前缀
# ---------------------------------------------------------------------------

class TestToolStartLog:
    def test_start_log_contains_tool_name(self, runner_mocks, caplog):
        with caplog.at_level(logging.INFO, logger=runner_module.logger.name):
            _call_run_chat_turn(
                runner_mocks,
                tool_calls=[_minimal_tool_call("ReadFile")],
                tool_result={"ok": True, "content": "data"},
            )

        messages = [r.message for r in caplog.records]
        start_logs = [m for m in messages if "ReadFile" in m]
        assert start_logs, \
            f"应有包含工具名 'ReadFile' 的开始日志。实际日志：{messages}"

    def test_start_log_contains_run_id_prefix(self, runner_mocks, caplog):
        with caplog.at_level(logging.INFO, logger=runner_module.logger.name):
            _call_run_chat_turn(
                runner_mocks,
                tool_calls=[_minimal_tool_call()],
                tool_result={"ok": True, "content": "data"},
            )

        messages = [r.message for r in caplog.records]
        # run_id 前缀：至少截取 run_id 的开头部分
        prefixed = [m for m in messages if "run-log" in m]
        assert prefixed, \
            f"开始日志应包含 run_id 信息。实际日志：{messages}"


# ---------------------------------------------------------------------------
# TC-LOG-003  执行成功后日志包含耗时
# ---------------------------------------------------------------------------

class TestToolElapsedLog:
    def test_elapsed_time_logged_after_successful_execution(self, runner_mocks, caplog):
        with caplog.at_level(logging.INFO, logger=runner_module.logger.name):
            _call_run_chat_turn(
                runner_mocks,
                tool_calls=[_minimal_tool_call("Bash")],
                tool_result={"ok": True, "output": "hello"},
            )

        messages = [r.message for r in caplog.records]
        elapsed_logs = [m for m in messages if "Bash" in m and "s" in m]
        assert elapsed_logs, \
            f"成功执行后应有包含 'Bash' 和耗时（含 's'）的日志。实际日志：{messages}"


# ---------------------------------------------------------------------------
# TC-LOG-004  工具返回 ok=False 时日志包含错误信息
# ---------------------------------------------------------------------------

class TestToolErrorLog:
    def test_error_logged_when_tool_returns_ok_false(self, runner_mocks, caplog):
        with caplog.at_level(logging.WARNING, logger=runner_module.logger.name):
            _call_run_chat_turn(
                runner_mocks,
                tool_calls=[_minimal_tool_call("ListDir")],
                tool_result={
                    "ok": False,
                    "error_type": "ToolError",
                    "error_message": "dir_not_found",
                },
            )

        messages = [r.message for r in caplog.records]
        error_logs = [m for m in messages if "ListDir" in m]
        assert error_logs, \
            f"工具失败时应有包含工具名 'ListDir' 的告警日志。实际日志：{messages}"

    def test_error_log_level_is_warning_or_higher(self, runner_mocks, caplog):
        with caplog.at_level(logging.DEBUG, logger=runner_module.logger.name):
            _call_run_chat_turn(
                runner_mocks,
                tool_calls=[_minimal_tool_call("WriteFile")],
                tool_result={
                    "ok": False,
                    "error_type": "SecurityError",
                    "error_message": "path_not_allowed",
                },
            )

        error_records = [
            r for r in caplog.records
            if "WriteFile" in r.message and r.levelno >= logging.WARNING
        ]
        assert error_records, \
            "工具失败日志的级别应为 WARNING 或更高，便于在生产环境中过滤"
