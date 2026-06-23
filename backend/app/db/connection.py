"""Connection lifecycle management for per-project SQLite databases.

Separates three distinct concerns that were previously collapsed into _connect():

- ProjectInitializer : runs migrate() exactly once per project per process lifetime.
                       Thread-safe via double-checked locking.
- open_connection()  : creates a new SQLite connection with busy_timeout and
                       foreign_keys configured. Does NOT run migrations.
- project_initializer: process-level singleton used by DbStore._connect().
"""
from __future__ import annotations

import sqlite3
import threading

from .migrate import migrate
from .router import project_paths

# SQLite busy_timeout in milliseconds.
# Allows concurrent writers to wait instead of raising OperationalError immediately,
# preventing SQLITE_BUSY errors under multi-thread write contention.
BUSY_TIMEOUT_MS = 5000


class ProjectInitializer:
    """Ensures migrate() runs exactly once per project per process lifetime.

    Thread-safe via double-checked locking: the outer check skips the lock on
    the hot path (already migrated); the inner check prevents two threads that
    both pass the outer check from running migrate() concurrently.
    """

    def __init__(self) -> None:
        self._migrated: set[str] = set()
        self._lock = threading.Lock()

    def ensure_initialized(self, project_id: str) -> None:
        if project_id not in self._migrated:
            with self._lock:
                if project_id not in self._migrated:
                    migrate(project_paths(project_id).db_path)
                    self._migrated.add(project_id)


def open_connection(project_id: str) -> sqlite3.Connection:
    """Create a SQLite connection with standard pragmas configured.

    Does NOT run migrations — call ProjectInitializer.ensure_initialized() first.

    Pragmas set on every connection:
    - foreign_keys = ON   : enforce referential integrity
    - busy_timeout = 5000 : wait up to 5 s on write contention instead of raising
    """
    pp = project_paths(project_id)
    return open_connection_by_path(pp.db_path)


def open_connection_by_path(db_path: Path) -> sqlite3.Connection:
    """Create a SQLite connection to an arbitrary db_path with standard pragmas.

    Use this when the project_id is not known (e.g. scanning all project directories).
    Does NOT run migrations.
    """
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON;")
    con.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS};")
    return con


# Process-level singleton used by DbStore._connect().
project_initializer = ProjectInitializer()
