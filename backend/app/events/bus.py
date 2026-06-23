from __future__ import annotations

import queue
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Optional

from ..db.store import db_store


@dataclass(frozen=True)
class EventRecord:
    project_id: str
    run_id: str
    seq: int
    kind: str
    payload: dict[str, Any]
    created_at: str
    created_at_ms: int


class EventBus:
    """
    Phase 2.5:
    - DB-first: publish writes to SQLite (events table) to obtain a monotonically increasing seq.
    - SSE subscribe can replay via since_seq, then stream realtime via in-memory queue.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: dict[tuple[str, str], list["queue.Queue[EventRecord]"]] = {}

    def publish(self, *, project_id: str, run_id: str, kind: str, payload: dict[str, Any]) -> EventRecord:
        ev = db_store.append_event(project_id=project_id, run_id=run_id, kind=kind, payload=payload)
        rec = EventRecord(
            project_id=project_id,
            run_id=run_id,
            seq=int(ev["seq"]),
            kind=kind,
            payload=payload,
            created_at=ev["created_at"],
            created_at_ms=ev["created_at_ms"],
        )
        key = (project_id, run_id)
        with self._lock:
            for q in self._subs.get(key, []):
                try:
                    q.put_nowait(rec)
                except queue.Full:
                    # drop realtime delivery; replay still available from DB
                    pass
        return rec

    def subscribe(
        self,
        *,
        project_id: str,
        run_id: str,
        since_seq: int = 0,
        keepalive_s: float = 5.0,
    ) -> Iterator[EventRecord | None]:
        # 1) replay from DB
        for ev in db_store.list_events(project_id=project_id, run_id=run_id, since_seq=since_seq):
            yield EventRecord(
                project_id=project_id,
                run_id=run_id,
                seq=ev["seq"],
                kind=ev["kind"],
                payload=ev["payload"],
                created_at=ev["created_at"],
                created_at_ms=ev["created_at_ms"],
            )

        # 2) realtime subscription
        q: "queue.Queue[EventRecord]" = queue.Queue(maxsize=2000)
        key = (project_id, run_id)
        with self._lock:
            self._subs.setdefault(key, []).append(q)

        try:
            while True:
                try:
                    item = q.get(timeout=keepalive_s)
                    yield item
                except queue.Empty:
                    yield None  # keepalive tick
        finally:
            with self._lock:
                lst = self._subs.get(key, [])
                if q in lst:
                    lst.remove(q)
                if not lst and key in self._subs:
                    del self._subs[key]


event_bus = EventBus()


