import sys
import os
import json
import uuid
from typing import Any, Iterator

# Add backend to path
sys.path.append(os.path.join(os.getcwd(), "backend"))

from app.db.store import db_store
from app.agentbase.runner import run_chat_turn
from app.agentbase.tools.runtime import ToolCall

class MockLLM:
    def __init__(self, profile):
        self.profile = profile
        self.step = 0

    def chat_stream(self, *, run_id, audit, messages, tools, on_event=None, check_cancel=None) -> Iterator[str]:
        self.step += 1
        if self.step == 1:
            # First turn: Thinking + Text + Tool Call
            if on_event:
                on_event({"kind": "llm_thinking_delta", "delta": "I am thinking..."})
            yield "I will list the directory first. "
            # Return tool call
            return {
                "content": "I will list the directory first. ",
                "thinking": "I am thinking...",
                "tool_calls": [{
                    "id": "tc_list_dir",
                    "type": "function",
                    "name": "ListDir",
                    "arguments": {"path": "/"}
                }]
            }
        elif self.step == 2:
            # Second turn: Text (Response to tool result)
            yield "I see the files. Success!"
            return {
                "content": "I see the files. Success!",
                "tool_calls": []
            }

def test_interleaved_events():
    project_id = "proj_test_interleave"
    # Setup test project/run
    try:
        db_store.create_project(owner_id="user_system", name="Test Project")
    except Exception as e:
        print(f"Note: Project creation exception (might already exist): {e}")
    
    # Force project existence in this project's DB if it's missing
    # (db_store._connect uses project_paths which depends on project_id)
    # The store expects the project row to exist in project.db
    import sqlite3
    from app.db.router import project_paths
    from app.db.migrate import migrate
    from app.workspace.paths import workspace_root
    pp = project_paths(project_id)
    migrate(pp.db_path)
    
    # Ensure workspace directory exists for tools to work
    ws_path = workspace_root(project_id)
    ws_path.mkdir(parents=True, exist_ok=True)
    
    con = sqlite3.connect(str(pp.db_path))
    con.execute("INSERT OR IGNORE INTO projects (id, name, created_at) VALUES (?, ?, '2026-01-12T00:00:00Z')", (project_id, "Test Project"))
    con.commit()
    con.close()
    
    run_info = db_store.create_run(project_id, "Test Run", None)
    run_id = run_info.run_id
    thread_id = run_info.thread_id

    print(f"Testing interleaved events for run_id: {run_id}")

    # Run chat turn with mocked LLM factory
    run_chat_turn(
        project_id=project_id,
        run_id=run_id,
        thread_id=thread_id,
        user_turn_id="turn_user_1",
        user_text="List files please",
        llm_factory=lambda profile: MockLLM(profile)
    )

    # Verify events
    events = db_store.list_events(project_id=project_id, run_id=run_id)
    
    print("\nEvent Sequence:")
    found_thinking = False
    found_text_before_tool = False
    found_tool_start = False
    found_tool_result = False
    found_text_after_tool = False
    
    assistant_msg_id = None

    for ev in events:
        kind = ev["kind"]
        payload = ev["payload"]
        seq = ev["seq"]
        msg_id = payload.get("message_id")
        
        if kind == "chat_message_begin":
            assistant_msg_id = msg_id
            print(f"{seq}: {kind} (msg_id: {msg_id})")
        elif kind == "llm_thinking_delta":
            found_thinking = True
            print(f"{seq}: {kind}")
        elif kind == "chat_message_delta":
            delta = payload.get("delta", "")
            if not found_tool_start:
                found_text_before_tool = True
            elif found_tool_result:
                found_text_after_tool = True
            safe_delta = delta.replace('\n', '\\n')
            print(f"{seq}: {kind} ('{safe_delta}')")
        elif kind == "tool_call_started":
            found_tool_start = True
            print(f"{seq}: {kind} ({payload.get('tool_name')})")
        elif kind == "tool_call_result":
            found_tool_result = True
            print(f"{seq}: {kind}")
        elif kind == "chat_message_end":
            print(f"{seq}: {kind}")

    # Assertions
    assert assistant_msg_id is not None, "Missing assistant_message_id"
    assert found_thinking, "Thinking delta not found"
    assert found_text_before_tool, "Text before tool not found"
    assert found_tool_start, "Tool start not found"
    assert found_tool_result, "Tool result not found"
    assert found_text_after_tool, "Text after tool (interleaved) not found"
    
    print("\nSUCCESS: All interleaved events verified in correct order!")

if __name__ == "__main__":
    test_interleaved_events()
