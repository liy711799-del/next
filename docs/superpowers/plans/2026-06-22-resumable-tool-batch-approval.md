# Resumable Tool-Batch Approval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resume the unexecuted calls in an approved mutable tool batch before asking the model for another response, preventing repeated writes of the first file.

**Architecture:** Persisted `parts` are the durable batch journal. When a continuation starts, the runner will find the earliest incomplete batch on the resumed assistant turn, execute calls from its first nonterminal `call_index`, and suspend again only when that next call needs approval. The LLM is invoked only after every call in that batch has a terminal result, so the context assembler always receives a valid assistant-tool sequence.

**Tech Stack:** Python 3.12+, FastAPI, SQLite, pytest, existing `ToolRuntime` and `parts` persistence.

---

### Task 1: Reproduce the partial mutable-batch failure

**Files:**

- Create: `backend/tests/test_runner_resumable_tool_batch.py`
- Test: `backend/tests/test_runner_resumable_tool_batch.py`

- [ ] **Step 1: Write a failing test for a five-call batch that pauses after its first write**

```python
async def test_continuation_executes_remaining_write_calls_before_next_llm_response(...):
    # Persist one assistant tool batch with five WriteFile parts.
    # Mark call index 0 done and indexes 1..4 queued.
    # Resume the same assistant turn with a fake runtime that succeeds.
    # Assert calls 1..4 execute exactly once and the LLM receives no request
    # while the batch is incomplete.
```

- [ ] **Step 2: Run the test and verify it fails because no batch resumer exists**

Run: `pytest backend/tests/test_runner_resumable_tool_batch.py -q`

Expected: FAIL because continuation proceeds to the LLM instead of executing queued calls.

### Task 2: Add durable batch resumption in the runner

**Files:**

- Modify: `backend/app/agentbase/runner.py`
- Test: `backend/tests/test_runner_resumable_tool_batch.py`

- [ ] **Step 1: Add a helper that finds incomplete batches in the resumed assistant turn**

Use `parts` grouped by `batch_id`, ordered by `call_index`. Treat `done`, `error`, and `rejected` as terminal; select the first call with any other state.

- [ ] **Step 2: Execute the remaining calls from that index in call order**

For each queued call, call the existing `tool_runtime.execute_async`. Persist a terminal result with the same `part_id` on success. On `ApprovalSuspended`, set only that part to `approval_required`, link the approval row to the existing turn/part, mark the turn as awaiting approval, and return without invoking the LLM.

- [ ] **Step 3: Invoke this helper before assembling messages when `continue_assistant_turn_id` is supplied**

If a resumed batch is incomplete, return after it suspends. If it completes, build a fresh context; the existing assembler will then include all five tool results and the next LLM request will advance to the next workflow action.

- [ ] **Step 4: Run the focused test and verify it passes**

Run: `pytest backend/tests/test_runner_resumable_tool_batch.py -q`

Expected: PASS.

### Task 3: Make pending batch state accurate and test approval integration

**Files:**

- Modify: `backend/app/agentbase/runner.py`
- Modify: `backend/tests/test_approval_continue_turn.py`
- Modify: `backend/tests/test_approval_loop_v3.py`

- [ ] **Step 1: Create new tool-call parts as `queued`, then change a call to `running` immediately before execution**

This prevents the UI from showing unstarted calls as running when the first mutable call is awaiting approval.

- [ ] **Step 2: Add an integration regression test for five `WriteFile` calls with automatic approval**

Assert that the five distinct paths are each executed once, no duplicated first-path approval is created, and all tool-call parts reach terminal states before the next model response.

- [ ] **Step 3: Run the focused approval and runner tests**

Run: `pytest backend/tests/test_runner_resumable_tool_batch.py backend/tests/test_approval_continue_turn.py backend/tests/test_approval_loop_v3.py -q`

Expected: PASS.

### Task 4: Verify no regressions in batching and orchestration behavior

**Files:**

- Test: `backend/tests/test_phase1_foundation.py`
- Test: `backend/tests/test_execution_log_api.py`
- Test: `backend/tests/test_orchestration_phase_skill.py`

- [ ] **Step 1: Run existing tool-batching and orchestration tests**

Run: `pytest backend/tests/test_phase1_foundation.py backend/tests/test_execution_log_api.py backend/tests/test_orchestration_phase_skill.py -q`

Expected: PASS.

- [ ] **Step 2: Run the full backend test suite relevant to the changed modules**

Run: `pytest backend/tests/test_runner_resumable_tool_batch.py backend/tests/test_approval_continue_turn.py backend/tests/test_approval_loop_v3.py backend/tests/test_phase1_foundation.py backend/tests/test_execution_log_api.py backend/tests/test_orchestration_phase_skill.py -q`

Expected: all tests pass.

## Review notes

- Keep `assembler.py` unchanged: it correctly rejects incomplete assistant-tool sequences required by model tool-call protocols.
- Do not modify Skill 6 in this fix. The root defect affects every multi-mutation batch, not only training-code generation.
- Do not add a new SQLite table. `parts` already persist `turn_id`, `batch_id`, `call_index`, arguments, and per-call state; deriving the cursor from the first nonterminal part is restart-safe and avoids a second source of truth.
