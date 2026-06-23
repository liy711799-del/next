# Implementation Plan

1. Add a pure helper that scans persisted tool-call parts by batch and returns the first executable remainder.
2. On `continue_assistant_turn_id`, execute that remainder before assembling context or calling the LLM.
3. If a new call suspends for approval, update that existing part and suspend the turn again.
4. Initialize new parts as queued and transition a part to running immediately before execution.
5. Cover ordering, approval blocking, continuation, and UI states with regression tests.

## Changed Files

- `backend/app/agentbase/runner.py`
- `backend/tests/test_runner_resumable_tool_batch.py`

## Verification

```text
uv run --group dev python -m py_compile backend/app/agentbase/runner.py backend/tests/test_runner_resumable_tool_batch.py
uv run --group dev pytest backend/tests/test_runner_resumable_tool_batch.py backend/tests/test_approval_continue_turn.py backend/tests/test_approval_loop_v3.py backend/tests/test_phase1_foundation.py backend/tests/test_execution_log_api.py backend/tests/test_orchestration_phase_skill.py -q
```
