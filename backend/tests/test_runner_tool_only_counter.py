"""
Unit: tool-only counter derived from durable parts survives approval suspend/resume.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.runner import _count_tool_calls_since_last_text  # noqa: E402


@patch("app.agentbase.runner.db_store")
def test_count_tool_calls_since_last_text(mock_store):
    user_turn_id = "u1"
    asst1 = "a1"
    mock_store.list_turns.return_value = [
        {"id": user_turn_id, "role": "user", "parts": []},
        {
            "id": asst1,
            "role": "assistant",
            "parts": [
                {"part_seq": 1, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
                {"part_seq": 2, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
            ],
        },
    ]
    mock_store.list_parts.return_value = [
        {"part_seq": 1, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
        {"part_seq": 2, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
    ]

    n = _count_tool_calls_since_last_text(
        project_id="proj_x",
        run_id="run_x",
        user_turn_id=user_turn_id,
    )
    assert n == 2


@patch("app.agentbase.runner.db_store")
def test_count_resets_after_text_part(mock_store):
    user_turn_id = "u1"
    asst1 = "a1"
    mock_store.list_turns.return_value = [
        {"id": user_turn_id, "role": "user"},
        {"id": asst1, "role": "assistant"},
    ]
    mock_store.list_parts.return_value = [
        {"part_seq": 1, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
        {"part_seq": 2, "type": "text", "content_text": "阶段总结"},
        {"part_seq": 3, "type": "tool_call", "state_json": json.dumps({"status": "done"})},
    ]

    n = _count_tool_calls_since_last_text(
        project_id="proj_x",
        run_id="run_x",
        user_turn_id=user_turn_id,
    )
    assert n == 1
