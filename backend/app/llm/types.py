from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Optional


@dataclass(frozen=True)
class LLMUsage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class LLMCallRecord:
    run_id: str
    call_id: str
    ts_iso: str
    model: str
    base_url: str | None
    mode: Literal["chat", "chat_stream", "structured"]
    # only store summaries to avoid leaking large prompts into logs by default
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    usage: Optional[LLMUsage] = None
    error_type: str | None = None
    error_message: str | None = None
    search_enabled: bool = False
    sources: list[dict[str, Any]] | None = None


