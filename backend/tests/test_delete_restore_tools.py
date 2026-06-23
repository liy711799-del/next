from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.registry import assert_system_tools_have_parallel_metadata, system_tools
from app.agentbase.tools.runtime import ApprovalSuspended, ToolCall, tool_runtime
from app.db.store import db_store

from tests.audit.conftest import mk_project_and_run


@pytest.fixture(autouse=True)
def _patch_resolve_path(tmp_path: Path, monkeypatch):
    def _resolve(project_id: str, input_path: str) -> Path:
        root = tmp_path / "workspace"
        return root / str(input_path).lstrip("/")

    monkeypatch.setattr("app.workspace.jail.resolve_path", _resolve)
    monkeypatch.setattr("app.workspace.trash.resolve_path", _resolve)


def _workspace_root(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


def _approve_tool(
    project_id: str,
    run_id: str,
    *,
    tool_name: str,
    args: dict,
    preview: dict | None = None,
) -> dict:
    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    approval_id = f"appr_{uuid.uuid4().hex[:10]}"
    tool_call_id = f"tc_{uuid.uuid4().hex[:10]}"
    db_store.create_tool_approval_request(
        project_id=project_id,
        approval_id=approval_id,
        run_id=run_id,
        thread_id=thread_id,
        assistant_message_id=None,
        tool_call_id=tool_call_id,
        tool_name=tool_name,
        arguments=args,
        preview=preview or {"tool_name": tool_name, **args},
    )
    return tool_runtime.execute_approval_decision(
        project_id=project_id,
        run_id=run_id,
        approval_id=approval_id,
        decision="APPROVED",
    )


def _setup_trash(ws: Path, *, original_path: str, trash_name: str, content: str = "hello") -> str:
    trash_dir = ws / "archive" / "trash"
    trash_dir.mkdir(parents=True, exist_ok=True)
    trash_file = trash_dir / trash_name
    trash_file.write_text(content, encoding="utf-8")
    meta_dir = trash_dir / ".meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.joinpath(f"{trash_name}.json").write_text(
        json.dumps({"original_path": original_path, "deleted_at": "2026-01-01T00:00:00Z"}),
        encoding="utf-8",
    )
    return f"/archive/trash/{trash_name}"


def test_registry_has_trash_tools():
    names = {t["function"]["name"] for t in system_tools()}
    assert {"DeleteFile", "RestoreFile", "PermanentDeleteFile"} <= names
    assert_system_tools_have_parallel_metadata()


def test_delete_file_propose_suspends(tmp_path: Path):
    project_id, run_id, _ = mk_project_and_run(name_prefix="delete_propose")
    ws = _workspace_root(tmp_path)
    src = ws / "lab" / "foo.md"
    src.parent.mkdir(parents=True)
    src.write_text("x", encoding="utf-8")

    with pytest.raises(ApprovalSuspended) as exc:
        tool_runtime.execute(
            project_id=project_id,
            run_id=run_id,
            call=ToolCall(tool_call_id="tc1", name="DeleteFile", arguments={"path": "lab/foo.md"}),
        )
    assert exc.value.tool_name == "DeleteFile"
    assert src.exists()


def test_delete_file_approved_moves_to_trash(tmp_path: Path):
    project_id, run_id, _ = mk_project_and_run(name_prefix="delete_approve")
    ws = _workspace_root(tmp_path)
    src = ws / "lab" / "foo.md"
    src.parent.mkdir(parents=True)
    src.write_text("x", encoding="utf-8")

    result = _approve_tool(
        project_id,
        run_id,
        tool_name="DeleteFile",
        args={"path": "lab/foo.md"},
    )
    assert result.get("ok") is True
    assert result.get("trash_path", "").startswith("archive/trash/")
    assert not src.exists()


def test_restore_file_approved(tmp_path: Path):
    project_id, run_id, _ = mk_project_and_run(name_prefix="restore_approve")
    ws = _workspace_root(tmp_path)
    trash_path = _setup_trash(
        ws,
        original_path="/products/report.md",
        trash_name="1000_abcd12_report.md",
    )

    result = _approve_tool(
        project_id,
        run_id,
        tool_name="RestoreFile",
        args={"path": trash_path},
    )
    assert result.get("ok") is True
    assert result.get("restored_path") == "/products/report.md"
    assert (ws / "products" / "report.md").read_text(encoding="utf-8") == "hello"


def test_permanent_delete_file_approved(tmp_path: Path):
    project_id, run_id, _ = mk_project_and_run(name_prefix="perm_delete")
    ws = _workspace_root(tmp_path)
    trash_path = _setup_trash(
        ws,
        original_path="/products/report.md",
        trash_name="1000_abcd12_report.md",
    )

    result = _approve_tool(
        project_id,
        run_id,
        tool_name="PermanentDeleteFile",
        args={"path": trash_path},
    )
    assert result.get("ok") is True
    assert not (ws / "archive" / "trash" / "1000_abcd12_report.md").exists()


def test_delete_file_rejected_leaves_file(tmp_path: Path):
    project_id, run_id, _ = mk_project_and_run(name_prefix="delete_reject")
    ws = _workspace_root(tmp_path)
    src = ws / "lab" / "foo.md"
    src.parent.mkdir(parents=True)
    src.write_text("x", encoding="utf-8")

    thread_id = db_store.get_thread_id(project_id=project_id, run_id=run_id)
    approval_id = f"appr_{uuid.uuid4().hex[:10]}"
    db_store.create_tool_approval_request(
        project_id=project_id,
        approval_id=approval_id,
        run_id=run_id,
        thread_id=thread_id,
        assistant_message_id=None,
        tool_call_id=f"tc_{uuid.uuid4().hex[:10]}",
        tool_name="DeleteFile",
        arguments={"path": "lab/foo.md"},
        preview={"tool_name": "DeleteFile", "path": "/lab/foo.md"},
    )
    result = tool_runtime.execute_approval_decision(
        project_id=project_id,
        run_id=run_id,
        approval_id=approval_id,
        decision="REJECTED",
    )
    assert result.get("ok") is False
    assert result.get("error_type") == "UserRejected"
    assert src.exists()
