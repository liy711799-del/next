"""
Regression: anchor user_turn_id must not drop assistant continuations (resume / approval).
"""
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.context.assembler import assemble_context, _turns_for_anchor  # noqa: E402


def test_turns_for_anchor_includes_assistant_after_user():
    turns = [
        {"id": "u1", "role": "user", "parts": []},
        {"id": "a1", "role": "assistant", "parts": []},
        {"id": "a2", "role": "assistant", "parts": []},
        {"id": "u2", "role": "user", "parts": []},
    ]
    out = _turns_for_anchor(turns, "u1")
    assert [t["id"] for t in out] == ["u1", "a1", "a2"]


def test_turns_for_anchor_unknown_returns_full():
    turns = [{"id": "u1", "role": "user", "parts": []}]
    assert _turns_for_anchor(turns, "missing") == turns


@patch("app.context.assembler.workspace_root", lambda _pid: Path("/__nonexistent_atoms_test__"))
@patch("app.context.assembler.db_store")
def test_assemble_includes_assistant_history_when_anchor_is_user(mock_store):
    mock_store.get_run.return_value = {}
    mock_store.get_latest_conversation_summary.return_value = None
    mock_store.list_turns_with_parts.return_value = [
        {
            "id": "u1",
            "role": "user",
            "parts": [{"type": "text", "content_text": "analyze"}],
        },
        {
            "id": "a1",
            "role": "assistant",
            "parts": [{"type": "text", "content_text": "already tried list_dir"}],
        },
    ]

    ctx = assemble_context(
        project_id="proj_x",
        run_id="run_x",
        user_text="",
        thread_id="th_x",
        user_message_id="u1",
    )
    non_system = [m for m in ctx.messages if m.get("role") != "system"]
    assert len(non_system) >= 2
    assert non_system[0]["role"] == "user"
    assert non_system[1]["role"] == "assistant"
    assert "list_dir" in non_system[1].get("content", "") or "already" in non_system[1].get("content", "")
