"""list_turns returns the most-recent window (ASC) and supports `before` cursor paging.

Regression for R-FE-P0-001: long runs previously returned the EARLIEST N turns,
hiding the newest conversation. Now the default window is the latest N (chat tail),
and `before` loads older history for upward infinite scroll.
"""
from __future__ import annotations

import pytest

from app.db.store import db_store


@pytest.fixture()
def project_run():
    created = db_store.create_project(owner_id="test_owner", name="list_turns_paging")
    project_id = created.project_id
    run = db_store.create_run(project_id, "run", None)
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run.run_id)
    return project_id, run.run_id, thread_id


def _seed_turns(project_id: str, run_id: str, thread_id: str, count: int) -> list[str]:
    turn_ids: list[str] = []
    for i in range(count):
        tid = f"turn_{i:04d}"
        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="user" if i % 2 == 0 else "assistant",
            kind="input" if i % 2 == 0 else "output",
            turn_id=tid,
            status="done",
        )
        turn_ids.append(tid)

    # Force deterministic, strictly-increasing created_at so ordering is unambiguous.
    con = db_store._connect(project_id)
    try:
        for i, tid in enumerate(turn_ids):
            ts = f"2026-01-01T00:{i // 60:02d}:{i % 60:02d}.000Z"
            con.execute("UPDATE turns SET created_at=?, updated_at=? WHERE id=?", (ts, ts, tid))
        con.commit()
    finally:
        con.close()
    return turn_ids


def test_list_turns_returns_latest_window_asc(project_run):
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 250)

    turns = db_store.list_turns(project_id=project_id, run_id=run_id, limit=200)
    assert len(turns) == 200
    assert [t["id"] for t in turns] == turn_ids[50:250]  # latest 200, ascending
    assert turns[0]["id"] == "turn_0050"
    assert turns[-1]["id"] == "turn_0249"


def test_list_turns_before_cursor_loads_older_page(project_run):
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 250)

    latest = db_store.list_turns(project_id=project_id, run_id=run_id, limit=200)
    cursor = latest[0]["created_at"]  # created_at of turn_0050 (oldest loaded)

    older = db_store.list_turns(project_id=project_id, run_id=run_id, limit=200, before=cursor)
    # Strictly older than cursor: turn_0000..turn_0049 → 50 rows, ascending, no overlap.
    assert [t["id"] for t in older] == turn_ids[0:50]
    assert older[-1]["id"] == "turn_0049"
    assert all(t["created_at"] < cursor for t in older)


def test_list_turns_keyset_cursor_no_loss_on_tied_created_at(project_run):
    """Identical created_at across the page boundary must not drop a turn (keyset cursor)."""
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 6)

    # Force all 6 turns to share the SAME created_at → ordering falls back to id.
    con = db_store._connect(project_id)
    try:
        con.execute("UPDATE turns SET created_at=? WHERE run_id=?", ("2026-01-01T00:00:00.000Z", run_id))
        con.commit()
    finally:
        con.close()

    page1 = db_store.list_turns(project_id=project_id, run_id=run_id, limit=3)
    assert [t["id"] for t in page1] == turn_ids[3:6]  # latest 3 by id, ascending

    oldest = page1[0]  # turn_0003
    page2 = db_store.list_turns(
        project_id=project_id, run_id=run_id, limit=3,
        before=oldest["created_at"], before_id=oldest["id"],
    )
    # Must continue strictly before turn_0003 with no skip/dup despite equal timestamps.
    assert [t["id"] for t in page2] == turn_ids[0:3]
    all_seen = [t["id"] for t in page2] + [t["id"] for t in page1]
    assert all_seen == turn_ids  # full coverage, no loss


def test_list_turns_short_run_returns_all_asc(project_run):
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 5)

    turns = db_store.list_turns(project_id=project_id, run_id=run_id, limit=200)
    assert [t["id"] for t in turns] == turn_ids  # all, ascending


def test_list_turns_limit_500_returns_latest_window_asc(project_run):
    """Chat UI page size: latest 500 turns in ascending order."""
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 600)

    turns = db_store.list_turns(project_id=project_id, run_id=run_id, limit=500)
    assert len(turns) == 500
    assert [t["id"] for t in turns] == turn_ids[100:600]
    assert turns[0]["id"] == "turn_0100"
    assert turns[-1]["id"] == "turn_0599"


def test_list_turns_limit_500_before_keyset_loads_older_page(project_run):
    project_id, run_id, thread_id = project_run
    turn_ids = _seed_turns(project_id, run_id, thread_id, 600)

    latest = db_store.list_turns(project_id=project_id, run_id=run_id, limit=500)
    oldest = latest[0]
    older = db_store.list_turns(
        project_id=project_id,
        run_id=run_id,
        limit=500,
        before=oldest["created_at"],
        before_id=oldest["id"],
    )
    assert [t["id"] for t in older] == turn_ids[0:100]
    assert older[-1]["id"] == "turn_0099"
    latest_ids = {t["id"] for t in latest}
    assert latest_ids.isdisjoint({t["id"] for t in older})


def test_list_turns_can_exclude_orchestration_internal_turns(project_run):
    project_id, run_id, thread_id = project_run
    db_store.create_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        role="user",
        kind="user_input",
        turn_id="turn_visible_user",
        status="done",
    )
    db_store.create_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        role="user",
        kind="orchestration_input",
        turn_id="turn_internal_user",
        status="done",
    )
    db_store.create_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        role="assistant",
        kind="orchestration_response",
        turn_id="turn_internal_assistant",
        anchor_turn_id="turn_internal_user",
        status="done",
    )

    public_turns = db_store.list_turns(
        project_id=project_id,
        run_id=run_id,
        include_internal=False,
    )
    internal_turns = db_store.list_turns(
        project_id=project_id,
        run_id=run_id,
        include_internal=True,
    )

    assert [turn["id"] for turn in public_turns] == ["turn_visible_user"]
    assert {turn["id"] for turn in internal_turns} == {
        "turn_visible_user",
        "turn_internal_user",
        "turn_internal_assistant",
    }
