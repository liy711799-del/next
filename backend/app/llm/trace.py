from __future__ import annotations

import json
import uuid
from typing import Any
from ..events import event_bus
from ..settings import settings
from ..db.store import db_store
from ..context.token_estimator import estimate_tokens_message, estimate_tokens_text

def publish_llm_interaction(
    *,
    project_id: str,
    run_id: str,
    assistant_message_id: str | None,
    step_index: int,
    call_kind: str,  # "chat" | "structured_json"
    profile: dict[str, Any],
    request_messages: list[dict[str, Any]],
    request_tools: list[dict[str, Any]] | None,
    response: dict[str, Any],
    compact_signal: dict[str, Any] | None = None,
    compact_config_snapshot: dict[str, Any] | None = None,
) -> None:
    if not settings.llm_trace_enabled:
        return

    interaction_id = str(uuid.uuid4())
    
    # 1) Truncate large content in messages if total payload exceeds threshold
    # To keep it simple, we just truncate individual message contents if they are huge.
    max_payload = settings.llm_trace_max_payload_bytes
    
    def truncate_content(c: Any) -> Any:
        if not isinstance(c, str):
            return c
        if len(c) > 50000: # Individual message limit for trace
            return c[:25000] + f"\n\n... [TRUNCATED {len(c) - 30000} chars] ...\n\n" + c[-5000:]
        return c

    safe_messages = []
    input_by_role: dict[str, int] = {}
    input_by_type: dict[str, int] = {}
    input_total = 0

    for m in request_messages:
        m_copy = dict(m)
        if "content" in m_copy:
            m_copy["content"] = truncate_content(m_copy["content"])
        safe_messages.append(m_copy)

        # Token estimation for breakdown
        tokens = estimate_tokens_message(m)
        input_total += tokens
        
        role = str(m.get("role") or "unknown")
        input_by_role[role] = input_by_role.get(role, 0) + tokens
        
        # Determine type
        m_type = "text"
        if m.get("tool_calls"):
            m_type = "tool_calls"
        elif role == "tool":
            m_type = "tool_result"
        input_by_type[m_type] = input_by_type.get(m_type, 0) + tokens

    # Response tokens
    output_total = 0
    output_by_kind: dict[str, int] = {}
    
    content = response.get("content")
    if content:
        c_tokens = estimate_tokens_text(str(content)).tokens
        output_total += c_tokens
        output_by_kind["content"] = output_by_kind.get("content", 0) + c_tokens
    
    thinking = response.get("thinking")
    if thinking:
        th_tokens = estimate_tokens_text(str(thinking)).tokens
        output_total += th_tokens
        output_by_kind["thinking"] = output_by_kind.get("thinking", 0) + th_tokens
    
    tool_calls = response.get("tool_calls")
    if tool_calls:
        tc_tokens = estimate_tokens_text(json.dumps(tool_calls, ensure_ascii=False)).tokens
        output_total += tc_tokens
        output_by_kind["tool_calls"] = output_by_kind.get("tool_calls", 0) + tc_tokens

    payload = {
        "interaction_id": interaction_id,
        "assistant_message_id": assistant_message_id,
        "step_index": step_index,
        "profile": {
            "id": profile.get("id"),
            "model": profile.get("model"),
            "temperature": profile.get("temperature"),
            "max_tokens": profile.get("max_tokens"),
        },
        "request": {
            "messages": safe_messages,
            "tools": request_tools,
            "call_kind": call_kind,
        },
        "response": response,
        "stats": {
            "request_bytes_est": len(json.dumps(safe_messages, ensure_ascii=False)),
            "response_bytes_est": len(json.dumps(response, ensure_ascii=False)),
            "tokens_est": {
                "input_total": input_total,
                "input_by_role": input_by_role,
                "input_by_type": input_by_type,
                "output_total": output_total,
                "output_by_kind": output_by_kind,
            },
            "compact_config_snapshot": compact_config_snapshot,
        },
        "compact_signal": compact_signal,
    }

    # DB-first publish
    event_bus.publish(
        project_id=project_id,
        run_id=run_id,
        kind="llm_interaction",
        payload=payload,
    )

    # Best-effort cleanup: remove old interactions if they exceed LLM_TRACE_MAX_EVENTS
    try:
        db_store.cleanup_old_events(
            project_id=project_id,
            run_id=run_id,
            kind="llm_interaction",
            keep_count=settings.llm_trace_max_events
        )
    except Exception:
        pass
