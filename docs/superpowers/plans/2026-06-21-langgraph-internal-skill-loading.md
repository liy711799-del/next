# LangGraph Internal Skill Loading Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every LangGraph training phase internally load its fixed Skill SOP through shared `UseSkill` semantics, while exposing only phase progress in the chat UI.

**Architecture:** Extract the filesystem-loading portion of `UseSkill` into a pure shared loader. LangGraph calls that loader before invoking the phase agent and injects the returned SOP into a hidden orchestration turn; manual chat continues to call the same loader through `ToolRuntime`. Pipeline events carry display metadata, while internal turns are filtered from API hydration and live SSE rendering.

**Tech Stack:** Python 3.12, FastAPI, LangGraph, SQLite, pytest, React 18, TypeScript, Vitest.

---

### Task 1: Shared Skill payload loader

**Files:**
- Create: `backend/app/agentbase/tools/skill_loader.py`
- Modify: `backend/app/agentbase/tools/runtime.py`
- Test: `backend/tests/test_use_skill.py`

- [ ] **Step 1: Write failing tests**

Add tests proving `load_skill_payload(project_id, "deep-analysis")` returns the nested Phase 2 SOP and that a resource path returns only the requested workflow.

- [ ] **Step 2: Verify RED**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests/test_use_skill.py -q`

Expected: import failure because `skill_loader.py` does not exist.

- [ ] **Step 3: Implement the shared loader**

Move the current `UseSkill` resolution, frontmatter, resource traversal, path-jail and result construction into:

```python
def load_skill_payload(*, project_id: str, name: str, resource: str | None = None) -> dict[str, Any]:
    ...
```

`ToolRuntime` delegates to this function and remains responsible only for tool-stream emission.

- [ ] **Step 4: Verify GREEN**

Run the Task 1 pytest command and confirm all tests pass.

### Task 2: Deterministic LangGraph phase bootstrap

**Files:**
- Modify: `backend/app/orchestration/agent_adapter.py`
- Modify: `backend/app/orchestration/nodes.py`
- Modify: `backend/app/orchestration/context.py`
- Test: `backend/tests/test_orchestration_phase_skill.py`

- [ ] **Step 1: Write failing tests**

Cover these contracts:

```python
assert load_phase_skill("phase2_deep")["skill"] == "deep-analysis"
assert "数据深层统计分析专家" in captured_instruction
assert "UseSkill('deep-analysis')" not in captured_instruction
```

Also assert a missing Skill returns `phase_skill_load_failed` before `_drive_turn` runs.

- [ ] **Step 2: Verify RED**

Run: `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests/test_orchestration_phase_skill.py -q`

Expected: failures because the adapter currently forwards only a natural-language `UseSkill` request.

- [ ] **Step 3: Implement minimal bootstrap**

Before the first phase turn, call `load_skill_payload()` with the `skill` argument supplied by LangGraph. Build an internal instruction containing phase metadata, loaded SOP, resource list, state pointers and the rule that resource loads stay under the fixed Skill.

- [ ] **Step 4: Verify GREEN**

Run the Task 2 pytest command and confirm all tests pass.

### Task 3: Hide orchestration-internal turns

**Files:**
- Modify: `backend/app/orchestration/agent_adapter.py`
- Modify: `backend/app/agentbase/runner.py`
- Modify: `backend/app/main.py`
- Modify: `frontend/src/pages/ChatPage.tsx`
- Test: `backend/tests/test_list_turns_pagination.py`
- Test: `frontend/src/utils/__tests__/turnAssembler.provisionalTool.test.ts`

- [ ] **Step 1: Write failing tests**

Backend test: `/turns`-facing filtering excludes `orchestration_input` and anchored `orchestration_response` turns while internal DB access keeps them.

Frontend test: an SSE `turn_started` event with `kind=orchestration_input` and all events for its anchored assistant produce no chat messages.

- [ ] **Step 2: Verify RED**

Run the targeted backend and frontend test files. Expected: internal turns are currently returned/rendered.

- [ ] **Step 3: Implement hidden visibility**

Publish orchestration user turns with their real kind, mark their assistant turns as `orchestration_response`, filter both kinds in the public turns endpoint, and ignore live events belonging to hidden turn IDs in `ChatPage`.

- [ ] **Step 4: Verify GREEN**

Run the targeted tests and confirm the chat timeline remains unchanged by internal events.

### Task 4: Phase progress metadata

**Files:**
- Modify: `backend/app/orchestration/context.py`
- Modify: `backend/app/orchestration/nodes.py`
- Modify: `frontend/src/pages/ChatPage.tsx`
- Test: `backend/tests/test_orchestration_loop.py`
- Test: `frontend/src/pages/__tests__/homePage.bdd.test.ts`

- [ ] **Step 1: Write failing tests**

Assert `pipeline_phase_started` contains `phase`, `label`, `description`, `layer`, and `status`. Add a frontend utility test for rendering the received description.

- [ ] **Step 2: Verify RED**

Run targeted pytest/Vitest commands. Expected: description and status are absent.

- [ ] **Step 3: Implement metadata emission and display**

Add stable descriptions for Phase 1–9, emit them on started/finished events, store `pipelineDescription` in `ChatPage`, and render it beside the existing phase label.

- [ ] **Step 4: Verify GREEN**

Run the targeted tests and confirm phase progress rendering.

### Task 5: Regression verification

**Files:**
- Verify only.

- [ ] **Step 1: Run backend Skill and orchestration tests**

```bash
PYTHONPATH=backend .venv/bin/python -m pytest \
  backend/tests/test_use_skill.py \
  backend/tests/test_skill_index.py \
  backend/tests/test_orchestration_phase_skill.py \
  backend/tests/test_orchestration_loop.py -q
```

- [ ] **Step 2: Run frontend tests and build**

```bash
cd frontend
npm test
npm run build
```

- [ ] **Step 3: Inspect changes**

Because this workspace has no `.git`, use `find`, `rg`, and direct file inspection to confirm only planned files changed. Record test output instead of creating commits.
