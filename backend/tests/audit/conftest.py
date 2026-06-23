"""Shared helpers for agent security audit tests."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.db.store import db_store  # noqa: E402
from app.workspace.paths import ensure_workspace_layout  # noqa: E402


def mk_project_and_run(*, name_prefix: str = "audit") -> tuple[str, str, str]:
    proj = db_store.create_project(
        owner_id="audit_user",
        name=f"{name_prefix}_{uuid.uuid4().hex[:8]}",
    )
    created = db_store.create_run(project_id=proj.project_id, name="run", dataset_dir=None)
    try:
        db_store.set_run_llm_profile(
            project_id=proj.project_id,
            run_id=created.run_id,
            llm_profile_id=None,
        )
    except Exception:
        pass
    ensure_workspace_layout(proj.project_id)
    return proj.project_id, created.run_id, created.thread_id


def seed_user_assistant_turns(
    *,
    project_id: str,
    run_id: str,
    thread_id: str,
    n_pairs: int,
    chars_per_msg: int = 4000,
) -> None:
    """Seed turns/parts history (assembler canonical source)."""
    for i in range(n_pairs):
        user_turn_id = f"turn_u_{uuid.uuid4().hex[:10]}"
        asst_turn_id = f"turn_a_{uuid.uuid4().hex[:10]}"
        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="user",
            kind="user_input",
            turn_id=user_turn_id,
            status="done",
        )
        db_store.create_part(
            project_id=project_id,
            turn_id=user_turn_id,
            part_seq=1,
            type="text",
            content_text=f"user_{i}_" + ("x" * chars_per_msg),
        )
        db_store.create_turn(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            role="assistant",
            kind="assistant_response",
            turn_id=asst_turn_id,
            anchor_turn_id=user_turn_id,
            status="done",
        )
        db_store.create_part(
            project_id=project_id,
            turn_id=asst_turn_id,
            part_seq=1,
            type="text",
            content_text=f"assistant_{i}_" + ("y" * chars_per_msg),
        )
