"""
Tests for plan archive on FinishPlan (products/guides/{plan_id}.md).
"""
from __future__ import annotations

import json
import time

from app.agentbase.plan_archive import (
    archive_finished_plan,
    plan_archive_rel_path,
    render_plan_markdown,
)
from app.agentbase.tools.runtime import ToolCall, ToolRuntime
from app.db.store import db_store
from app.workspace.paths import ensure_workspace_layout, workspace_root

SAMPLE_BRIEF = """## 背景
用户需要从原始 CSV 提取实体。

## 目标
生成可复用的 lab/extracted/entities.json。
"""


def _new_project_and_run() -> tuple[str, str]:
    project_id = db_store.create_project(
        owner_id="user_test",
        name=f"test_plan_archive_{int(time.time())}",
    ).project_id
    created = db_store.create_run(project_id=project_id, name="test_run", dataset_dir=None)
    ensure_workspace_layout(project_id)
    return project_id, created.run_id


def _sample_plan_data(*, plan_id: str = "plan_test123456") -> dict:
    return {
        "plan_id": plan_id,
        "title": "实体提取计划",
        "brief": SAMPLE_BRIEF,
        "status": "finished",
        "created_at": "2026-01-01T00:00:00Z",
        "confirmed_at": "2026-01-01T00:05:00Z",
        "finished_at": "2026-01-01T01:00:00Z",
        "summary": "提取完成，实体表已校验。",
        "steps": [
            {
                "step_id": "step_aaa",
                "title": "采样验证",
                "status": "done",
                "description": "读取 CSV 前 20 行",
                "done_criteria": "lab/sample.csv 存在",
                "artifacts": ["lab/sample.csv"],
            },
            {
                "step_id": "step_bbb",
                "title": "全量提取",
                "status": "done",
                "done_criteria": "lab/extracted/entities.json 含 entity_id",
                "artifacts": ["lab/extracted/entities.json"],
            },
        ],
    }


def test_render_plan_markdown_includes_summary() -> None:
    md = render_plan_markdown(_sample_plan_data())
    assert "# 实体提取计划" in md
    assert "## 计划说明" in md
    assert "## 背景" in md
    assert "## 执行路线" in md
    assert "采样验证" in md
    assert "done_criteria" in md or "**done_criteria**" in md
    assert "## 收尾总结" in md
    assert "提取完成" in md


def test_plan_archive_rel_path_uses_plan_id() -> None:
    assert plan_archive_rel_path("plan_abc") == "products/guides/plan_abc.md"


def test_archive_finished_plan_writes_file() -> None:
    project_id, _run_id = _new_project_and_run()
    plan_data = _sample_plan_data(plan_id="plan_archive001")
    rel = archive_finished_plan(project_id=project_id, plan_data=plan_data)
    assert rel == "products/guides/plan_archive001.md"
    dest = workspace_root(project_id) / rel
    assert dest.exists()
    content = dest.read_text(encoding="utf-8")
    assert "实体提取计划" in content
    assert SAMPLE_BRIEF.strip() in content


def test_archived_content_includes_brief_and_steps() -> None:
    project_id, _run_id = _new_project_and_run()
    plan_data = _sample_plan_data(plan_id="plan_archive002")
    rel = archive_finished_plan(project_id=project_id, plan_data=plan_data)
    content = (workspace_root(project_id) / rel).read_text(encoding="utf-8")
    assert "## 计划说明" in content
    assert "全量提取" in content
    assert "step_bbb" in content
    assert "lab/extracted/entities.json" in content


def test_finish_plan_cancel_does_not_archive() -> None:
    project_id, run_id = _new_project_and_run()
    plan_data = _sample_plan_data(plan_id="plan_cancel001")
    plan_data["status"] = "active"
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan_data, ensure_ascii=False),
    )

    rt = ToolRuntime()
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="FinishPlan",
            arguments={"cancel": True},
        ),
        assistant_message_id="asst_cancel",
    )
    assert result.get("ok") is True
    assert "archived_path" not in result
    dest = workspace_root(project_id) / "products/guides/plan_cancel001.md"
    assert not dest.exists()


def test_archive_returns_path_in_result() -> None:
    project_id, run_id = _new_project_and_run()
    plan_data = _sample_plan_data(plan_id="plan_finish003")
    plan_data["status"] = "active"
    plan_data.pop("summary", None)
    db_store.update_run_step(
        project_id=project_id,
        run_id=run_id,
        current_step=json.dumps(plan_data, ensure_ascii=False),
    )

    rt = ToolRuntime()
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id=f"tc_{int(time.time())}",
            name="FinishPlan",
            arguments={"summary": "done"},
        ),
        assistant_message_id="asst_finish",
    )
    assert result.get("ok") is True
    assert result.get("archived_path") == "products/guides/plan_finish003.md"
    dest = workspace_root(project_id) / result["archived_path"]
    assert dest.exists()
