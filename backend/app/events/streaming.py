from __future__ import annotations

from typing import Any

from .bus import event_bus


def emit_tool_stream(
    *,
    project_id: str,
    run_id: str,
    tool_call_id: str,
    channel: str = "log",
    chunk: str | None = None,
    progress: dict[str, Any] | None = None,
    message_id: str | None = None,
) -> None:
    """
    Unified tool stream emission function.
    
    Emits a tool_call_output event with channel-based routing:
    - channel="log": standard output (chunk required)
    - channel="stderr": error output (chunk required)
    - channel="progress": progress information (progress dict required, chunk optional for display)
    
    This is the single entry point for all tool streaming output, ensuring
    consistent payload structure for future long-running tasks, parsers, batch processors, etc.
    """
    if channel not in ("log", "stderr", "progress"):
        raise ValueError(f"invalid_channel:{channel}")
    
    if channel == "progress":
        if progress is None:
            raise ValueError("progress_required_for_progress_channel")
        payload: dict[str, Any] = {
            "tool_call_id": tool_call_id,
            "channel": channel,
            "progress": progress,
        }
        # Optional chunk for backward compatibility / debug display
        if chunk is not None:
            payload["chunk"] = chunk
    else:
        # log or stderr: chunk is required
        if chunk is None:
            raise ValueError(f"chunk_required_for_channel:{channel}")
        payload = {
            "tool_call_id": tool_call_id,
            "channel": channel,
            "chunk": chunk,
        }
    
    if message_id:
        payload["message_id"] = message_id
    
    event_bus.publish(
        project_id=project_id,
        run_id=run_id,
        kind="tool_call_output",
        payload=payload,
    )
