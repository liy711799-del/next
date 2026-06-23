"""
TDD tests for orphan run recovery (unit tests, no HTTP required).

Fix 1 - store.py: mark_orphan_runs_interrupted()
  Walk all project DBs and flip status='running' → 'interrupted'.

Fix 2 - main.py /stop endpoint: also directly sets status='interrupted'
  so clicking Stop on an orphan run (no live thread) clears it immediately.

Run: conda activate atoms && pytest backend/tests/test_orphan_run_recovery.py -v
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# Helpers to bootstrap a minimal per-project SQLite DB in a temp dir
# ---------------------------------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS threads (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'idle',
    dataset_dir TEXT,
    current_step TEXT,
    pinned_facts_ref TEXT,
    llm_profile_id TEXT,
    cancel_req INTEGER NOT NULL DEFAULT 0,
    cancelled_at TEXT,
    last_event_seq INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _make_project_db(root: Path, project_id: str) -> Path:
    """Create a minimal project directory + DB, return db path."""
    proj_dir = root / "projects" / project_id
    proj_dir.mkdir(parents=True, exist_ok=True)
    db_path = proj_dir / "project.db"
    con = sqlite3.connect(str(db_path))
    con.executescript(_SCHEMA)
    con.execute(
        "INSERT INTO projects (id, owner_id, name, created_at) VALUES (?,?,?,?)",
        (project_id, "owner1", "Test Project", "2024-01-01T00:00:00"),
    )
    con.commit()
    con.close()
    return db_path


def _insert_run(db_path: Path, run_id: str, status: str) -> None:
    con = sqlite3.connect(str(db_path))
    con.execute(
        "INSERT INTO runs (id, project_id, name, status, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (run_id, "proj1", "run", status, "2024-01-01T00:00:00", "2024-01-01T00:00:00"),
    )
    con.commit()
    con.close()


def _get_status(db_path: Path, run_id: str) -> str:
    con = sqlite3.connect(str(db_path))
    row = con.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
    con.close()
    assert row is not None, f"run {run_id} not found"
    return str(row[0])


# ---------------------------------------------------------------------------
# Tests for store.mark_orphan_runs_interrupted()
# ---------------------------------------------------------------------------

class TestMarkOrphanRunsInterrupted:
    """Fix 1: store.mark_orphan_runs_interrupted() flips running→interrupted."""

    def test_running_run_is_marked_interrupted(self, tmp_path):
        """A run with status='running' must become 'interrupted'."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "run_orphan", "running")

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            recovered = store.mark_orphan_runs_interrupted()

        assert recovered >= 1, f"Expected at least 1 recovery, got {recovered}"
        assert _get_status(db_path, "run_orphan") == "interrupted"

    def test_idle_run_is_not_touched(self, tmp_path):
        """A run with status='idle' must remain 'idle'."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "run_idle", "idle")

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            store.mark_orphan_runs_interrupted()

        assert _get_status(db_path, "run_idle") == "idle"

    def test_done_run_is_not_touched(self, tmp_path):
        """A run with status='done' must remain 'done'."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "run_done", "done")

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            store.mark_orphan_runs_interrupted()

        assert _get_status(db_path, "run_done") == "done"

    def test_multiple_projects_all_recovered(self, tmp_path):
        """Orphan runs across multiple project DBs are all recovered."""
        db1 = _make_project_db(tmp_path, "proj_a")
        db2 = _make_project_db(tmp_path, "proj_b")
        _insert_run(db1, "run1", "running")
        _insert_run(db2, "run2", "running")
        _insert_run(db2, "run3", "done")  # should not be touched

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            recovered = store.mark_orphan_runs_interrupted()

        assert recovered == 2
        assert _get_status(db1, "run1") == "interrupted"
        assert _get_status(db2, "run2") == "interrupted"
        assert _get_status(db2, "run3") == "done"

    def test_empty_projects_root_returns_zero(self, tmp_path):
        """If no projects exist, returns 0 without error."""
        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            recovered = store.mark_orphan_runs_interrupted()

        assert recovered == 0

    def test_returns_count_of_recovered_runs(self, tmp_path):
        """Return value is the exact number of runs flipped."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "r1", "running")
        _insert_run(db_path, "r2", "running")
        _insert_run(db_path, "r3", "idle")

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            recovered = store.mark_orphan_runs_interrupted()

        assert recovered == 2


# ---------------------------------------------------------------------------
# Tests for /stop setting status directly (unit-level via store)
# ---------------------------------------------------------------------------

class TestStopSetsInterruptedStatus:
    """/stop must update run status to 'interrupted' regardless of thread state."""

    def test_update_run_step_can_set_interrupted(self, tmp_path):
        """update_run_step with status='interrupted' persists correctly."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "run1", "running")

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings, \
             patch("app.db.router.settings") as mock_router_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            mock_router_settings.atoms_data_root = str(tmp_path)
            mock_router_settings.project_id = None
            store.update_run_step(
                project_id="proj1",
                run_id="run1",
                current_step=None,
                status="interrupted",
            )

        assert _get_status(db_path, "run1") == "interrupted"

    def test_interrupted_status_does_not_affect_cancel_req(self, tmp_path):
        """Setting status='interrupted' does not clear cancel_req (separate concern)."""
        db_path = _make_project_db(tmp_path, "proj1")
        _insert_run(db_path, "run1", "running")

        # Set cancel_req manually
        con = sqlite3.connect(str(db_path))
        con.execute("UPDATE runs SET cancel_req=1 WHERE id='run1'")
        con.commit()
        con.close()

        from app.db.store import DbStore
        store = DbStore()
        with patch("app.db.store.settings") as mock_settings, \
             patch("app.db.router.settings") as mock_router_settings:
            mock_settings.atoms_data_root = str(tmp_path)
            mock_settings.project_id = None
            mock_router_settings.atoms_data_root = str(tmp_path)
            mock_router_settings.project_id = None
            store.update_run_step(
                project_id="proj1",
                run_id="run1",
                current_step=None,
                status="interrupted",
            )

        con = sqlite3.connect(str(db_path))
        row = con.execute("SELECT status, cancel_req FROM runs WHERE id='run1'").fetchone()
        con.close()
        assert row[0] == "interrupted"
        assert row[1] == 1  # cancel_req untouched
