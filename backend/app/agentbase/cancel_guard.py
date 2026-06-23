from __future__ import annotations

import threading
import time
import asyncio
from typing import Any, Callable


class RunCancelledError(Exception):
    """Raised to abort the current run immediately (Ctrl+C semantics)."""

class ToolSubprocessKilledError(Exception):
    """Raised when a tool subprocess is killed due to cancellation."""


class CancelGuard:
    """
    In-process cancellation registry.

    DB is the source of truth for persistence; this is only for low-latency interrupt
    within a running backend process.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._events: dict[tuple[str, str], threading.Event] = {}
        self._async_events: dict[tuple[str, str], asyncio.Event] = {}
        self._procs: dict[tuple[str, str], set[Any]] = {}
        self._stream_closers: dict[tuple[str, str], Callable[[], None]] = {}

    def request_cancel(self, *, project_id: str, run_id: str) -> None:
        key = (project_id, run_id)
        procs: list[Any] = []
        closer: Callable[[], None] | None = None
        with self._guard:
            ev = self._events.get(key)
            if ev is None:
                ev = threading.Event()
                self._events[key] = ev
            ev.set()
            aev = self._async_events.get(key)
            if aev is None:
                aev = asyncio.Event()
                self._async_events[key] = aev
            aev.set()
            procs = list(self._procs.get(key) or [])
            closer = self._stream_closers.get(key)

        # Best-effort: kill any active subprocesses for this run (2nd Ctrl+C semantics).
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        # Give it a tiny grace, then hard kill.
        t0 = time.time()
        while time.time() - t0 < 0.2:
            alive = False
            for p in procs:
                try:
                    if p.poll() is None:
                        alive = True
                except Exception:
                    pass
            if not alive:
                break
            time.sleep(0.02)
        for p in procs:
            try:
                if p.poll() is None:
                    p.kill()
            except Exception:
                pass
        # Best-effort: actively close provider stream to unblock next(it) quickly.
        if closer is not None:
            try:
                closer()
            except Exception:
                pass

    def clear_cancel(self, *, project_id: str, run_id: str) -> None:
        key = (project_id, run_id)
        with self._guard:
            ev = self._events.get(key)
            if ev is None:
                return
            ev.clear()
            aev = self._async_events.get(key)
            if aev is not None:
                aev.clear()

    def is_cancel_requested(self, *, project_id: str, run_id: str) -> bool:
        key = (project_id, run_id)
        with self._guard:
            ev = self._events.get(key)
            return bool(ev and ev.is_set())

    def check(self, *, project_id: str, run_id: str) -> None:
        if self.is_cancel_requested(project_id=project_id, run_id=run_id):
            raise RunCancelledError("run_cancelled")

    async def wait_cancel(self, *, project_id: str, run_id: str, timeout_s: float | None = None) -> bool:
        key = (project_id, run_id)
        with self._guard:
            aev = self._async_events.get(key)
            if aev is None:
                aev = asyncio.Event()
                self._async_events[key] = aev
        try:
            if timeout_s is None:
                await aev.wait()
                return True
            await asyncio.wait_for(aev.wait(), timeout=timeout_s)
            return True
        except asyncio.TimeoutError:
            return False

    def register_subprocess(self, *, project_id: str, run_id: str, proc: Any) -> None:
        key = (project_id, run_id)
        with self._guard:
            s = self._procs.get(key)
            if s is None:
                s = set()
                self._procs[key] = s
            s.add(proc)

    def unregister_subprocess(self, *, project_id: str, run_id: str, proc: Any) -> None:
        key = (project_id, run_id)
        with self._guard:
            s = self._procs.get(key)
            if not s:
                return
            try:
                s.remove(proc)
            except KeyError:
                return
            if not s:
                self._procs.pop(key, None)

    def register_stream_closer(
        self,
        *,
        project_id: str,
        run_id: str,
        closer: Callable[[], None],
    ) -> None:
        key = (project_id, run_id)
        with self._guard:
            self._stream_closers[key] = closer

    def clear_stream_closer(self, *, project_id: str, run_id: str) -> None:
        key = (project_id, run_id)
        with self._guard:
            self._stream_closers.pop(key, None)


cancel_guard = CancelGuard()

