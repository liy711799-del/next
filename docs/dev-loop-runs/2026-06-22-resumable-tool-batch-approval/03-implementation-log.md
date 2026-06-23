# Implementation Log

## Implemented

- Added `_find_incomplete_tool_batch` to derive the earliest unfinished persisted batch.
- Added a continuation-only executor that runs queued/running calls serially from the persisted `call_index` and drains legacy stale batches before the LLM resumes.
- Kept a pending approval blocked and prevented an LLM request while the tool sequence is incomplete.
- Persisted resumed results back to their existing `parts` rows.
- Changed newly-created tool-call parts from `running` to `queued` and transition them immediately before execution.

## TDD Evidence

1. The helper import first failed because it did not exist.
2. The continuation regression first failed with `call_order == ['llm']`, proving the previous runner skipped the remaining writes.
3. The queued-state regression first failed because the unstarted calls were marked `running`.
4. The implementation then made all five focused tests pass.

## Notes

- `uv run --group dev` is the project test entry point. The pre-existing `atoms` Conda environment lacked `pytest`.
- `ruff` is not installed in the project development dependency group; Python compilation was used for syntax validation.
