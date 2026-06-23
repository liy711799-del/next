# Requirements Baseline

## Goal

After an approved mutable tool call, resume the remaining calls in that same persisted batch before making another LLM request.

## Non-goals

- Do not change the Phase 6 skill prompt or its requested five-file workflow.
- Do not add a database table or a separate execution cursor.
- Do not weaken `WriteFile` approval requirements.

## User-visible Behavior

- A five-call `WriteFile` batch advances from the next unfinished call after each approval.
- Calls that have not started display as queued rather than running.
- The model does not regenerate the whole batch after only the first call has been approved.

## Acceptance Criteria

1. Persisted tool parts identify the earliest incomplete batch and its remaining calls in call order.
2. A same-turn continuation drains all executable incomplete batches before any next LLM request.
3. A pending approval remains blocked without a new LLM request.
4. New multi-call batches mark only an executing call as running.
5. Existing approval and orchestration tests remain green.

## Constraints

- Keep `parts` as the durable source of truth.
- Preserve manual and orchestrated approval flows.
- No git repository is present at the workspace root, so no base SHA or commit is available.

## Source Request

The user observed Phase 6 repeatedly writing the first `config.json` after an approval and asked to apply the proposed resumable-batch fix.
