"""
Regression: approval-resume guard must not auto-resume a stale task once the
user has moved on (newer user turn in DB or a queued user input). This is the
single-point defense against the "repeated Bash" loop seen in run_4cf9dfa6.
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.main import _resume_anchor_is_current  # noqa: E402


def test_resume_when_anchor_is_latest_user_and_no_pending():
    # Normal multi-step approval: user has not interjected -> resume.
    user_turns = [{"id": "u1"}, {"id": "u2"}]
    assert _resume_anchor_is_current(
        resume_user_turn_id="u2",
        user_turns=user_turns,
        pending_items=[],
    ) is True


def test_no_resume_when_newer_user_turn_exists():
    # User sent a newer message that is already in DB -> stale anchor, skip.
    user_turns = [{"id": "u1"}, {"id": "u2"}]
    assert _resume_anchor_is_current(
        resume_user_turn_id="u1",
        user_turns=user_turns,
        pending_items=[],
    ) is False


def test_no_resume_when_pending_input_queued():
    # Newer user message still queued (not yet persisted) -> skip.
    assert _resume_anchor_is_current(
        resume_user_turn_id="u1",
        user_turns=[{"id": "u1"}],
        pending_items=[{"kind": "input", "user_turn_id": "u2"}],
    ) is False


def test_pending_retry_only_does_not_block_resume():
    # A queued retry (not a fresh user input) should not block resume.
    assert _resume_anchor_is_current(
        resume_user_turn_id="u1",
        user_turns=[{"id": "u1"}],
        pending_items=[{"kind": "retry", "user_turn_id": "u1"}],
    ) is True


def test_no_resume_when_anchor_missing():
    assert _resume_anchor_is_current(
        resume_user_turn_id="",
        user_turns=[{"id": "u1"}],
        pending_items=[],
    ) is False


def test_resume_when_no_user_turns_recorded():
    # Defensive: empty user_turns must not falsely block a valid anchor.
    assert _resume_anchor_is_current(
        resume_user_turn_id="u1",
        user_turns=[],
        pending_items=[],
    ) is True
