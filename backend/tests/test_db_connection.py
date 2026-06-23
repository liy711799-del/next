"""TDD tests for connection lifecycle management.

Validates the separation of three concerns in DB access:
1. ProjectInitializer  — runs migrate() exactly once per project per process
2. open_connection()   — creates connections with busy_timeout + foreign_keys
3. DbStore._connect()  — delegates to the above two; no longer calls migrate directly

Run: conda activate atoms && pytest backend/tests/test_db_connection.py -v
"""
from __future__ import annotations

import sqlite3
import threading
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fake_project_paths(tmp_path: Path):
    """Return a project_paths factory that writes under tmp_path."""
    from app.db.router import ProjectPaths

    def _factory(project_id: str) -> ProjectPaths:
        root = tmp_path / "projects" / project_id
        root.mkdir(parents=True, exist_ok=True)
        return ProjectPaths(project_id=project_id, project_root=root, db_path=root / "project.db")

    return _factory


def _patch_settings(monkeypatch, tmp_path: Path) -> None:
    """Point all settings references to tmp_path so real files don't pollute data root."""
    monkeypatch.setenv("ATOMS_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("PROJECT_ID", raising=False)
    # Reload settings instance so env changes propagate
    from app.settings import Settings
    s = Settings()
    monkeypatch.setattr("app.db.router.settings", s)
    monkeypatch.setattr("app.db.store.settings", s)


# ---------------------------------------------------------------------------
# 1. ProjectInitializer unit tests (migrate is mocked)
# ---------------------------------------------------------------------------

class TestProjectInitializer:
    """ProjectInitializer must run migrate() exactly once per project, thread-safely."""

    def test_calls_migrate_exactly_once_for_same_project(self, tmp_path):
        """Calling ensure_initialized() N times for the same project runs migrate once."""
        from app.db.connection import ProjectInitializer

        calls: list[Path] = []
        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)), \
             patch("app.db.connection.migrate", lambda path: calls.append(path)):
            init = ProjectInitializer()
            init.ensure_initialized("proj_a")
            init.ensure_initialized("proj_a")
            init.ensure_initialized("proj_a")

        assert len(calls) == 1

    def test_calls_migrate_once_per_distinct_project(self, tmp_path):
        """Each distinct project_id triggers exactly one migrate() call."""
        from app.db.connection import ProjectInitializer

        calls: list[Path] = []
        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)), \
             patch("app.db.connection.migrate", lambda path: calls.append(path)):
            init = ProjectInitializer()
            init.ensure_initialized("proj_a")
            init.ensure_initialized("proj_b")
            init.ensure_initialized("proj_a")  # duplicate — must not re-migrate

        assert len(calls) == 2
        # Each project gets its own path
        assert calls[0] != calls[1]

    def test_thread_safe_exactly_one_migration_under_concurrent_access(self, tmp_path):
        """10 threads calling ensure_initialized() simultaneously trigger migrate() once."""
        from app.db.connection import ProjectInitializer

        calls: list[Path] = []
        # Barrier goes in the worker, not inside migrate.
        # This ensures all 10 threads race to call ensure_initialized() at the same moment.
        # Only 1 will actually enter migrate() — that is what we are asserting.
        start_barrier = threading.Barrier(10)

        def counting_migrate(path: Path) -> None:
            calls.append(path)

        def worker(init: ProjectInitializer) -> None:
            start_barrier.wait()  # all threads start simultaneously
            init.ensure_initialized("proj_concurrent")

        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)), \
             patch("app.db.connection.migrate", counting_migrate):
            init = ProjectInitializer()
            threads = [threading.Thread(target=worker, args=(init,)) for _ in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        assert len(calls) == 1, f"Expected 1 migration, got {len(calls)}"

    def test_independent_instances_do_not_share_state(self, tmp_path):
        """Two ProjectInitializer instances each maintain independent migration state."""
        from app.db.connection import ProjectInitializer

        calls: list[str] = []
        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)), \
             patch("app.db.connection.migrate", lambda path: calls.append("migrated")):
            init1 = ProjectInitializer()
            init2 = ProjectInitializer()
            init1.ensure_initialized("proj_x")
            init2.ensure_initialized("proj_x")  # different instance → separate state

        assert len(calls) == 2


# ---------------------------------------------------------------------------
# 2. open_connection() tests (real SQLite, migrated DB)
# ---------------------------------------------------------------------------

class TestOpenConnection:
    """open_connection() must configure connections correctly without running migrate."""

    def _make_db(self, tmp_path: Path, project_id: str) -> Path:
        """Create a real migrated DB under tmp_path and return its path."""
        from app.db.connection import ProjectInitializer

        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)):
            init = ProjectInitializer()
            # Use real migrate so the schema exists
            with patch("app.db.connection.migrate") as mock_migrate:
                # We still need the DB file to exist for open_connection to work.
                # Actually create the file with the real schema.
                pass
            # Re-do without mock to get a real DB
            init2 = ProjectInitializer()
            # Force real migrate by importing directly
            from app.db.migrate import migrate as real_migrate
            pp = _fake_project_paths(tmp_path)(project_id)
            real_migrate(pp.db_path)
            return pp.db_path

    def test_busy_timeout_is_5000ms(self, tmp_path):
        """open_connection() must set busy_timeout = 5000 ms on every connection."""
        from app.db.connection import open_connection, BUSY_TIMEOUT_MS
        from app.db.migrate import migrate as real_migrate

        pp = _fake_project_paths(tmp_path)("proj_t1")
        real_migrate(pp.db_path)

        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)):
            con = open_connection("proj_t1")
            try:
                timeout = con.execute("PRAGMA busy_timeout").fetchone()[0]
                assert timeout == BUSY_TIMEOUT_MS, f"Expected {BUSY_TIMEOUT_MS}, got {timeout}"
            finally:
                con.close()

    def test_foreign_keys_enabled(self, tmp_path):
        """open_connection() must enable foreign_keys pragma."""
        from app.db.connection import open_connection
        from app.db.migrate import migrate as real_migrate

        pp = _fake_project_paths(tmp_path)("proj_t2")
        real_migrate(pp.db_path)

        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)):
            con = open_connection("proj_t2")
            try:
                fk = con.execute("PRAGMA foreign_keys").fetchone()[0]
                assert fk == 1, "foreign_keys must be ON"
            finally:
                con.close()

    def test_row_factory_is_sqlite_row(self, tmp_path):
        """open_connection() must set row_factory = sqlite3.Row."""
        from app.db.connection import open_connection
        from app.db.migrate import migrate as real_migrate

        pp = _fake_project_paths(tmp_path)("proj_t3")
        real_migrate(pp.db_path)

        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)):
            con = open_connection("proj_t3")
            try:
                assert con.row_factory is sqlite3.Row
            finally:
                con.close()

    def test_does_not_call_migrate(self, tmp_path):
        """open_connection() must not run migrate — that is ProjectInitializer's job."""
        from app.db.connection import open_connection
        from app.db.migrate import migrate as real_migrate

        pp = _fake_project_paths(tmp_path)("proj_t4")
        real_migrate(pp.db_path)  # pre-initialize once

        migrate_calls: list[Path] = []
        with patch("app.db.connection.project_paths", _fake_project_paths(tmp_path)), \
             patch("app.db.connection.migrate", lambda p: migrate_calls.append(p)):
            con = open_connection("proj_t4")
            con.close()

        assert len(migrate_calls) == 0, "open_connection must not call migrate()"


# ---------------------------------------------------------------------------
# 3. DbStore._connect() integration tests (real SQLite, real threading)
# ---------------------------------------------------------------------------

class TestDbStoreConnect:
    """DbStore._connect() must delegate to ProjectInitializer + open_connection."""

    def test_migrate_called_once_across_many_connect_calls(self, tmp_path, monkeypatch):
        """Calling _connect() 20 times for the same project runs migrate() exactly once."""
        _patch_settings(monkeypatch, tmp_path)

        from app.db.store import DbStore
        from app.db.connection import ProjectInitializer

        fresh_init = ProjectInitializer()
        migrate_calls: list[Path] = []

        def recording_migrate(path: Path) -> None:
            # Real migrate creates the directory; mock must too so sqlite3.connect() succeeds.
            path.parent.mkdir(parents=True, exist_ok=True)
            migrate_calls.append(path)

        with patch("app.db.connection.migrate", recording_migrate):
            # Patch store's own imported reference, not just the connection module attribute.
            # store.py does `from .connection import project_initializer` which binds a local
            # name; patching app.db.connection.project_initializer does not affect that binding.
            monkeypatch.setattr("app.db.store.project_initializer", fresh_init)
            store = DbStore()
            project_id = f"proj_{uuid.uuid4().hex[:8]}"
            for _ in range(20):
                con = store._connect(project_id)
                con.close()

        assert len(migrate_calls) == 1, f"Expected 1 migrate call, got {len(migrate_calls)}"

    def test_migrate_not_called_by_open_connection_path(self, tmp_path, monkeypatch):
        """After first _connect(), subsequent _connect() calls skip migrate entirely."""
        _patch_settings(monkeypatch, tmp_path)

        from app.db.store import DbStore
        from app.db.connection import ProjectInitializer
        from app.db.migrate import migrate as real_migrate

        project_id = f"proj_{uuid.uuid4().hex[:8]}"

        # Pre-initialize (real migrate) so DB file exists
        pp = _fake_project_paths(tmp_path)(project_id)
        real_migrate(pp.db_path)

        fresh_init = ProjectInitializer()
        fresh_init.ensure_initialized.__func__  # ensure it's bound

        # Manually mark as already migrated so we can test the fast path
        fresh_init._migrated.add(project_id)

        migrate_calls: list[Path] = []
        with patch("app.db.connection.migrate", lambda p: migrate_calls.append(p)):
            monkeypatch.setattr("app.db.store.project_initializer", fresh_init)
            store = DbStore()
            con = store._connect(project_id)
            con.close()
            con2 = store._connect(project_id)
            con2.close()

        assert len(migrate_calls) == 0, "Fast path must skip migrate entirely"

    def test_concurrent_connect_calls_no_double_migration(self, tmp_path, monkeypatch):
        """10 threads calling _connect() simultaneously migrate the project exactly once."""
        _patch_settings(monkeypatch, tmp_path)

        from app.db.store import DbStore
        from app.db.connection import ProjectInitializer

        fresh_init = ProjectInitializer()
        migrate_calls: list[Path] = []
        # Barrier goes in the worker so all threads race to _connect() simultaneously.
        start_barrier = threading.Barrier(10)

        def counting_migrate(path: Path) -> None:
            from app.db.migrate import migrate as real_migrate
            real_migrate(path)
            migrate_calls.append(path)

        monkeypatch.setattr("app.db.store.project_initializer", fresh_init)
        project_id = f"proj_{uuid.uuid4().hex[:8]}"

        errors: list[Exception] = []

        def connect_and_close():
            try:
                start_barrier.wait()  # all threads start simultaneously
                store = DbStore()
                con = store._connect(project_id)
                con.close()
            except Exception as e:
                errors.append(e)

        # Patch migrate once outside threads to avoid concurrent patch/unpatch races.
        with patch("app.db.connection.migrate", counting_migrate):
            threads = [threading.Thread(target=connect_and_close) for _ in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        assert not errors, f"Unexpected errors: {errors}"
        assert len(migrate_calls) == 1, f"Expected 1 migration, got {len(migrate_calls)}"

    def test_concurrent_writes_succeed_without_sqlite_busy(self, tmp_path, monkeypatch):
        """20 threads writing rows concurrently must all succeed (busy_timeout prevents BUSY error)."""
        _patch_settings(monkeypatch, tmp_path)

        from app.db.store import DbStore
        from app.db.connection import ProjectInitializer
        from app.db.migrate import migrate as real_migrate

        project_id = f"proj_{uuid.uuid4().hex[:8]}"
        pp = _fake_project_paths(tmp_path)(project_id)
        real_migrate(pp.db_path)

        fresh_init = ProjectInitializer()
        fresh_init._migrated.add(project_id)  # already migrated
        monkeypatch.setattr("app.db.store.project_initializer", fresh_init)

        errors: list[Exception] = []
        written_ids: list[str] = []
        lock = threading.Lock()

        def write_row():
            try:
                store = DbStore()
                con = store._connect(project_id)
                try:
                    row_id = uuid.uuid4().hex[:12]
                    with con:
                        con.execute(
                            "INSERT INTO projects (id, owner_id, name, created_at) VALUES (?, ?, ?, ?)",
                            (f"p_{row_id}", "owner", "name", "2024-01-01T00:00:00Z"),
                        )
                    with lock:
                        written_ids.append(row_id)
                finally:
                    con.close()
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=write_row) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Write errors: {errors}"
        assert len(written_ids) == 20, f"Expected 20 writes, got {len(written_ids)}"

        # Verify all rows actually persisted
        con = sqlite3.connect(str(pp.db_path))
        count = con.execute("SELECT COUNT(*) FROM projects WHERE owner_id='owner'").fetchone()[0]
        con.close()
        assert count == 20

    def test_create_project_does_not_bypass_initializer(self, tmp_path, monkeypatch):
        """create_project() must call project_initializer.ensure_initialized(), not migrate() directly."""
        _patch_settings(monkeypatch, tmp_path)

        from app.db.store import DbStore
        from app.db.connection import ProjectInitializer

        fresh_init = ProjectInitializer()
        monkeypatch.setattr("app.db.store.project_initializer", fresh_init)

        ensure_calls: list[str] = []
        original_ensure = fresh_init.ensure_initialized

        def recording_ensure(project_id: str) -> None:
            ensure_calls.append(project_id)
            original_ensure(project_id)

        with patch.object(fresh_init, "ensure_initialized", side_effect=recording_ensure):
            store = DbStore()
            try:
                store.create_project(owner_id="owner1", name="test_project")
            except Exception:
                pass  # project_id isolation check may raise; we only care that ensure was called

        assert len(ensure_calls) >= 1, (
            "create_project() must call project_initializer.ensure_initialized(), not migrate() directly"
        )
