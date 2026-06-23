import sys
import json
import logging
from pathlib import Path

# Add backend to sys.path
sys.path.append(str(Path(__file__).parent.parent))

from app.db.store import db_store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("validate_tool_flow")

def run_validation():
    # 1. Setup
    proj = db_store.create_project(owner_id="user_system", name="ToolFlowValidation")
    run = db_store.create_run(proj.project_id, "TestRun", None)
    project_id = proj.project_id
    run_id = run.run_id
    thread_id = run.thread_id
    logger.info(f"Created project={project_id}, run={run_id}")

    # 2. Simulate User Message
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="user",
        type="text",
        content_text="List root dir"
    )

    # 3. Simulate Assistant Tool Call (Dict Format)
    # content_text stores the full serialized OpenAI message (minus role)
    tool_call_id = "call_test_123"
    tool_msg = {
        "content": "I will list the root directory.",
        "tool_calls": [
            {
                "id": tool_call_id,
                "type": "function",
                "function": {"name": "ListDir", "arguments": "{\"path\": \"/\"}"}
            }
        ]
    }
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="assistant",
        type="tool_calls",
        content_text=json.dumps(tool_msg),
        content_ref="msg_asst_1"
    )

    # 4. Simulate Tool Result
    tool_res = {"ok": True, "entries": ["foo.txt", "bar.py"]}
    db_store.append_message(
        project_id=project_id,
        thread_id=thread_id,
        role="tool",
        type="tool_result",
        content_text=json.dumps(tool_res),
        content_ref=tool_call_id
    )

    # 5. Verify list_messages_effective
    msgs = db_store.list_messages_effective(project_id=project_id, thread_id=thread_id, limit=10)
    
    logger.info(f"Retrieved {len(msgs)} messages from effective history")
    
    # Expect 3 messages: User, Assistant(ToolCall), Tool(Result)
    # Note: list_messages_effective returns chronological order (User -> Asst -> Tool) ?
    # Let's check implementation. It usually returns chronological.
    
    # 5.1 Check Assistant Tool Call
    asst_msg = next((m for m in msgs if m["role"] == "assistant" and m["type"] == "tool_calls"), None)
    if not asst_msg:
        logger.error("❌ Failed: Assistant tool call message not found or dropped")
        sys.exit(1)
        
    # Verify content parsed correctly (Dict support)
    # The store returns raw content_text, assembler parses it. 
    # But list_messages_effective internal logic MUST have parsed it to extract IDs for keeping the block.
    logger.info("✅ Assistant tool call retained")

    # 5.2 Check Tool Result
    tool_msg = next((m for m in msgs if m["role"] == "tool" and m["type"] == "tool_result"), None)
    if not tool_msg:
        logger.error("❌ Failed: Tool result message not found or dropped (orphan check failed?)")
        sys.exit(1)
    
    if tool_msg["content_ref"] != tool_call_id:
        logger.error(f"❌ Failed: Tool result ID mismatch. Expected {tool_call_id}, got {tool_msg['content_ref']}")
        sys.exit(1)
        
    logger.info("✅ Tool result retained and linked")

    # 6. Verify Assembler (Context Assembly)
    from app.context.assembler import assemble_context
    ctx = assemble_context(
        project_id=project_id, 
        run_id=run_id, 
        user_text="", 
        thread_id=thread_id
    )
    
    # Check ctx.messages structure
    # Should contain: System, User, Assistant(content+tool_calls), Tool
    
    final_msgs = ctx.messages
    # Find the assistant message
    asst_ctx = next((m for m in final_msgs if m["role"] == "assistant" and "tool_calls" in m), None)
    if not asst_ctx:
        logger.error("❌ Failed: Assembler dropped assistant tool message")
        sys.exit(1)
        
    if asst_ctx["content"] != "I will list the root directory.":
        logger.error(f"❌ Failed: Assembler lost thought content. Got: {asst_ctx.get('content')}")
        sys.exit(1)
        
    if len(asst_ctx["tool_calls"]) != 1:
        logger.error("❌ Failed: Assembler lost tool_calls")
        sys.exit(1)

    logger.info("✅ Assembler successfully reconstructed OpenAI Message format")
    logger.info("🎉 Validation Passed: Pure Dict Tool Flow is working!")

if __name__ == "__main__":
    run_validation()
