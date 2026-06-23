from __future__ import annotations

import logging
import threading
import time
import asyncio
import inspect
from collections.abc import Coroutine
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar

T = TypeVar("T")

from ..db.store import db_store
from ..events import event_bus
from .cancel_guard import cancel_guard
from .runner import run_chat_turn

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class QueueItem:
    project_id: str
    run_id: str
    thread_id: str
    user_turn_id: str
    user_text: str
    kind: Literal["input", "retry"] = "input"
    retry_supersedes_turn_id: str | None = None
    enqueued_at: float = field(default_factory=time.time)


def _emit_queue_updated(project_id: str, run_id: str, items: list[QueueItem]) -> None:
    try:
        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="run_queue_updated",
            payload={
                "queue_length": len(items),
                "items": [
                    {
                        "user_turn_id": it.user_turn_id,
                        "text": it.user_text,
                        "kind": it.kind,
                        "position": i + 1,
                        "enqueued_at": it.enqueued_at,
                    }
                    for i, it in enumerate(items)
                ],
            },
        )
    except Exception:
        pass


def _emit_status_changed(project_id: str, run_id: str, status: str) -> None:
    try:
        event_bus.publish(
            project_id=project_id,
            run_id=run_id,
            kind="run_status_changed",
            payload={"status": status},
        )
    except Exception:
        pass


class RunQueue:
    """
    Per-(project_id, run_id) FIFO queue with one async worker task.
    QueueItem is anchored by user_turn_id (not msg_id).
    User turn is persisted to DB only when the item is dequeued for execution.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._queues: dict[tuple[str, str], list[QueueItem]] = {}
        # concurrent.futures.Future from asyncio.run_coroutine_threadsafe (wraps asyncio.Task).
        self._workers: dict[tuple[str, str], Future[Any]] = {}
        self._running_turn: dict[tuple[str, str], str] = {}
        self._loop = asyncio.new_event_loop()
        self._loop_thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name="run-queue-loop",
        )
        self._loop_thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def schedule_coroutine(self, coro: Coroutine[Any, Any, T]) -> Future[Any]:
        """Run *coro* on the queue event loop (same loop as worker / runner for asyncio.Lock)."""
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def enqueue(self, item: QueueItem) -> int:
        key = (item.project_id, item.run_id)
        with self._guard:
            q = self._queues.get(key)
            if q is None:
                q = []
                self._queues[key] = q
            q.append(item)
            position = len(q)
            queue_snapshot = list(q)
            self._ensure_worker_locked(key)

        try:
            db_store.set_run_status(project_id=item.project_id, run_id=item.run_id, status="queued")
        except Exception:
            pass
        _emit_status_changed(item.project_id, item.run_id, "queued")
        _emit_queue_updated(item.project_id, item.run_id, queue_snapshot)
        return position

    def list_pending(self, *, project_id: str, run_id: str) -> list[dict]:
        key = (project_id, run_id)
        with self._guard:
            q = list(self._queues.get(key) or [])
        return [
            {
                "user_turn_id": item.user_turn_id,
                "text": item.user_text,
                "kind": item.kind,
                "position": i + 1,
                "enqueued_at": item.enqueued_at,
            }
            for i, item in enumerate(q)
        ]

    def cancel_pending(self, *, project_id: str, run_id: str, user_turn_id: str) -> tuple[bool, str]:
        key = (project_id, run_id)
        with self._guard:
            running = self._running_turn.get(key)
            if running == user_turn_id:
                return (False, "already_started")
            q = self._queues.get(key) or []
            before = len(q)
            q2 = [x for x in q if x.user_turn_id != user_turn_id]
            if len(q2) == before:
                return (False, "not_found")
            self._queues[key] = q2
            queue_snapshot = list(q2)

        _emit_queue_updated(project_id, run_id, queue_snapshot)
        return (True, "removed")

    def _ensure_worker_locked(self, key: tuple[str, str]) -> None:
        task = self._workers.get(key)
        if task and not task.done():
            return
        project_id, run_id = key
        fut = asyncio.run_coroutine_threadsafe(self._worker(project_id, run_id), self._loop)
        self._workers[key] = fut

    async def _worker(self, project_id: str, run_id: str) -> None:
        key = (project_id, run_id)
        while True:
            item: QueueItem | None = None
            with self._guard:
                q = self._queues.get(key) or []
                if not q:
                    self._workers.pop(key, None)
                    self._queues.pop(key, None)
                    self._running_turn.pop(key, None)
                    return
                item = q.pop(0)
                self._running_turn[key] = item.user_turn_id
                queue_snapshot = list(q)

            _emit_queue_updated(project_id, run_id, queue_snapshot)

            try:
                await self._execute_item(item)
            except Exception as e:
                # run_chat_turn handles its own errors; reaching here means an unexpected
                # escape that would otherwise leave the run silently stuck. Surface it:
                # log with traceback, mark the run errored, and notify the UI.
                logger.exception(
                    "[run_queue] worker failed project=%s run=%s turn=%s: %s",
                    project_id, run_id, item.user_turn_id, e,
                )
                try:
                    db_store.set_run_status(project_id=project_id, run_id=run_id, status="error")
                except Exception:
                    pass
                _emit_status_changed(project_id, run_id, "error")
                try:
                    event_bus.publish(
                        project_id=project_id,
                        run_id=run_id,
                        kind="error_event",
                        payload={
                            "error_type": type(e).__name__,
                            "error_message": "运行意外终止，请重试。",
                            "turn_id": item.user_turn_id,
                        },
                    )
                except Exception:
                    pass
            finally:
                with self._guard:
                    remaining = list(self._queues.get(key) or [])
                    self._running_turn.pop(key, None)

                if not remaining:
                    try:
                        run_meta = db_store.get_run(project_id=project_id, run_id=run_id)
                        current_status = str(run_meta.get("status") or "")
                        if current_status in {"running", "queued"}:
                            db_store.set_run_status(project_id=project_id, run_id=run_id, status="idle")
                            _emit_status_changed(project_id, run_id, "idle")
                    except Exception:
                        pass

            await asyncio.sleep(0)

    async def _execute_item(self, item: QueueItem) -> None:
        try:
            db_store.clear_run_cancel(project_id=item.project_id, run_id=item.run_id)
        except Exception:
            pass
        try:
            cancel_guard.clear_cancel(project_id=item.project_id, run_id=item.run_id)
        except Exception:
            pass

        # Persist user turn when dequeued for execution (input only; retry reuses existing turn).
        if item.kind == "input":
            try:
                db_store.create_turn(
                    project_id=item.project_id,
                    run_id=item.run_id,
                    thread_id=item.thread_id,
                    role="user",
                    kind="user_input",
                    turn_id=item.user_turn_id,
                    status="done",
                )
                db_store.create_part(
                    project_id=item.project_id,
                    turn_id=item.user_turn_id,
                    part_seq=1,
                    type="text",
                    content_text=item.user_text,
                )
            except Exception:
                pass

        # Emit user turn event so frontend can render the user bubble.
        try:
            event_bus.publish(
                project_id=item.project_id,
                run_id=item.run_id,
                kind="turn_started",
                payload={
                    "turn_id": item.user_turn_id,
                    "role": "user",
                    "kind": item.kind,
                    "content": item.user_text,
                },
            )
        except Exception:
            pass

        maybe = run_chat_turn(
            project_id=item.project_id,
            run_id=item.run_id,
            thread_id=item.thread_id,
            user_turn_id=item.user_turn_id,
            user_text=item.user_text,
            retry_supersedes_turn_id=item.retry_supersedes_turn_id,
        )
        if inspect.isawaitable(maybe):
            await maybe


run_queue = RunQueue()
