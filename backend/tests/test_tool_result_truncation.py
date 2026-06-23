import json
import sys
import uuid
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.db.store import db_store  # noqa: E402


def _mk_project_and_run() -> tuple[str, str]:
    proj = db_store.create_project(owner_id="user_test", name=f"test_tool_trunc_{uuid.uuid4().hex[:8]}")
    created = db_store.create_run(project_id=proj.project_id, name="run", dataset_dir=None)
    return proj.project_id, created.thread_id


def test_list_messages_effective_truncates_huge_tool_result():
    project_id, thread_id = _mk_project_and_run()

    tc_id = f"tc_{uuid.uuid4().hex[:8]}"
    tool_calls_api = [{"id": tc_id, "type": "function", "function": {"name": "ReadFile", "arguments": json.dumps({"path": "/x"})}}]
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="assistant",
        type="tool_calls",
        content_text=json.dumps(tool_calls_api, ensure_ascii=False),
        content_ref="msg_x",
    )

    huge = "X" * 120_000
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="tool",
        type="tool_result",
        content_text=huge,
        content_ref=tc_id,
    )

    rows = db_store.list_messages_effective(project_id=project_id, thread_id=thread_id, limit=50)
    tool_rows = [r for r in rows if r.get("type") == "tool_result"]
    assert len(tool_rows) == 1
    content = tool_rows[0].get("content_text") or ""
    assert isinstance(content, str)
    assert "[TRUNCATED tool_result:" in content
    assert len(content) < len(huge)

