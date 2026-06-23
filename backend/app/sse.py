from __future__ import annotations

from collections.abc import Iterator

import json

from .events import event_bus


def _sse(event: str, data: dict, *, sse_id: str | None = None) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    head = ""
    if sse_id is not None:
        head = f"id: {sse_id}\n"
    return f"{head}event: {event}\ndata: {payload}\n\n".encode("utf-8")


def stream_run_events(*, project_id: str, run_id: str, since_seq: int = 0) -> Iterator[bytes]:
    # Immediately flush a first chunk so browsers fire EventSource.onopen without waiting for keepalive timeout.
    # (SSE spec allows comment lines starting with ':')
    yield b": hello\n\n"
    for rec in event_bus.subscribe(project_id=project_id, run_id=run_id, since_seq=since_seq):
        if rec is None:
            yield b": keepalive\n\n"
            continue
        # One SSE channel; UI can route by kind
        yield _sse(
            "timeline_event",
            {
                "project_id": project_id,
                "run_id": run_id,
                "seq": rec.seq,
                "kind": rec.kind,
                "payload": rec.payload,
                "created_at": rec.created_at,
                "created_at_ms": rec.created_at_ms,
            },
            sse_id=str(rec.seq),
        )


