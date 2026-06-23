"""
Tests for plan brief field on CreatePlan / UpdatePlan.
"""
from __future__ import annotations

import json
import time

import pytest

from app.agentbase.plan_brief import validate_plan_brief
from app.agentbase.tools.runtime import ToolCall, ToolRuntime
from app.db.store import db_store
from app.workspace.paths import ensure_workspace_layout

SAMPLE_BRIEF = """\
## 任务与现状

你希望在 `input/raw/entities.csv` 里抽出设备、产线等实体，供后续建模使用。目前 workspace 尚无可复用的结构化实体表，字段命名需先抽样核对，结果须落盘为 JSON 而非仅在对话中描述。

## 方法与交付

将分阶段读取源表、校验字段并写入工作区。抽样结果写入 `lab/data/sample.csv` 供人工核对列映射；全量提取结果写入 `lab/extracted/entities.json`，每条记录含 `entity_id` 与 `name`，供下游 Skill 直接引用。具体执行顺序见下方待办。
"""

UPDATED_BRIEF = """\
## 范围变更

你更新了提取范围，需将 `input/raw/entities.csv` 中新增的「区域」字段一并写入同一份实体表，避免建模阶段回头改数据。列含义须重新抽样确认后再做全量提取，并保证与既有实体 ID 规则兼容。

## 方法与交付

全量提取并校验 JSON 是否含 `region` 字段，同时核对必填字段完整性。核心交付仍为 `lab/extracted/entities.json`，打开后每条记录应含 `entity_id`、`name` 与 `region`，供下游 Skill 直接引用。执行顺序见下方待办，brief 不逐步展开。
"""

STUB_BRIEF = """用户需要预研。完成报告。按 SOP 执行。"""

WALL_BRIEF = """\
围绕乙二醇（EG）制造工艺展开深度调研，覆盖合成气草酸酯路线（煤制 EG）与环氧乙烷水合路线（石油/页岩气制 EG）两大主流工艺。调研将遵循「矛盾驱动」的思路：先并行检索 6 个方向（工艺路线、操作参数、英文学术、能耗成本、AI 优化、催化剂设备），整理可审计来源；随后识别该工艺 2–3 个核心矛盾，以此矛盾为骨架展开实体追踪、操作单元分析、推演场景与战略框架。报告强调参数设定依据、偏离后果与 AI 可量化收益。最终交付物为 `products/reports/ethylene-glycol_process_report.md`（含 PFD 示意图、数据图表，全文引用标注来源）。
"""

NO_BLANK_LINE_BRIEF = """\
## 调研范围
围绕乙二醇（EG）两大主流路线开展工艺深度调研：煤制草酸酯路线与环氧乙烷水合路线。需覆盖操作参数、能耗成本、催化剂与设备、可审计英文文献来源，为后续矛盾识别与报告撰写提供可追溯素材与参数对照基线。
## 方法与交付
采用「矛盾驱动」框架：先并行检索六类资料并落盘引用，再提炼 2–3 个核心工艺矛盾（如转化率 vs 催化剂寿命），据此展开实体追踪与推演场景。报告侧重参数设定依据、偏离后果与 AI 可量化收益；交付 `products/reports/ethylene-glycol_process_report.md`，含 PFD、数据图表与全文来源标注。
"""

QUESTIONNAIRE_BRIEF = """## 要解决什么
用户要对某企业进行行业预研，目前缺少系统性报告，无法支撑售前拜访与方案对齐。需形成一份可引用的预研文档，覆盖公司画像、行业定位与竞争格局等核心维度。

## 为什么这样做
预研信息分散在官网、研报和新闻中，需要联网检索并落盘可追溯来源，单靠对话无法交付 `products/reports/acme_presearch_report.md`。多步检索、整理与落盘是完成可审计报告的必要条件。

## 你会得到什么
- `products/reports/acme_presearch_report.md`：含图表与引用标注的完整预研报告
- `lab/knowledge/sources.md`：可追溯来源清单
"""

STEP_ENUM_BRIEF = """\
## 任务说明

本次任务是从 `input/raw/entities.csv` 提取设备、产线等实体并写入可复用 JSON，供后续建模 Skill 直接引用。字段名需要先抽样核对，不能只在对话里描述结果，须落盘可追溯的中间产物与最终实体表，并保证下游可直接消费。

## 交付物

第 1 步会抽样源表并写入 `lab/data/sample.csv` 供人工核对列映射；第 2 步会全量生成 `lab/extracted/entities.json` 并检查 entity_id、name 等必填字段是否齐全。交付物路径见上，逐步细节以 steps 为准，brief 不展开操作细节。
"""


def _new_project_and_run() -> tuple[str, str]:
    project_id = db_store.create_project(
        owner_id="user_test",
        name=f"test_plan_brief_{int(time.time())}",
    ).project_id
    created = db_store.create_run(project_id=project_id, name="test_run", dataset_dir=None)
    ensure_workspace_layout(project_id)
    return project_id, created.run_id


def _create_plan_args(*, with_brief: bool = True, brief: str | None = None) -> dict:
    args: dict = {
        "title": "Demo Plan",
        "steps": [{"title": "Step 1", "done_criteria": "file exists"}],
    }
    if with_brief:
        args["brief"] = brief if brief is not None else SAMPLE_BRIEF
    return args


def test_validate_plan_brief_accepts_structured_markdown() -> None:
    assert validate_plan_brief(SAMPLE_BRIEF) is None


def test_validate_plan_brief_rejects_too_short() -> None:
    err = validate_plan_brief(STUB_BRIEF)
    assert err is not None
    assert "plan_brief_too_short" in err


def test_validate_plan_brief_rejects_wall_of_text() -> None:
    err = validate_plan_brief(WALL_BRIEF)
    assert err is not None
    assert "plan_brief_needs_sections" in err


def test_validate_plan_brief_rejects_no_blank_lines() -> None:
    err = validate_plan_brief(NO_BLANK_LINE_BRIEF)
    assert err is not None
    assert "plan_brief_needs_paragraphs" in err


def test_validate_plan_brief_rejects_questionnaire_template() -> None:
    err = validate_plan_brief(QUESTIONNAIRE_BRIEF)
    assert err is not None
    assert "plan_brief_questionnaire_template" in err


def test_validate_plan_brief_rejects_step_enumeration() -> None:
    err = validate_plan_brief(STEP_ENUM_BRIEF)
    assert err is not None
    assert "plan_brief_step_enumeration" in err


def test_create_plan_persists_brief() -> None:
    project_id, run_id = _new_project_and_run()
    rt = ToolRuntime()
    call = ToolCall(
        tool_call_id=f"tc_{int(time.time())}",
        name="CreatePlan",
        arguments=_create_plan_args(),
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=call,
        assistant_message_id="asst_1",
    )
    assert result.get("ok") is True

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan = json.loads(run_rec["current_step"])
    assert plan.get("brief") == SAMPLE_BRIEF.strip()
    assert "## 方法与交付" in plan.get("brief", "")
    assert "entities.json" in plan.get("brief", "")


def test_create_plan_requires_brief() -> None:
    project_id, run_id = _new_project_and_run()
    rt = ToolRuntime()
    call = ToolCall(
        tool_call_id=f"tc_{int(time.time())}",
        name="CreatePlan",
        arguments=_create_plan_args(with_brief=False),
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=call,
        assistant_message_id="asst_1",
    )
    assert result.get("ok") is False
    assert "brief_is_required" in str(result.get("error_message") or "")


def test_create_plan_rejects_wall_brief() -> None:
    project_id, run_id = _new_project_and_run()
    rt = ToolRuntime()
    call = ToolCall(
        tool_call_id=f"tc_{int(time.time())}",
        name="CreatePlan",
        arguments=_create_plan_args(brief=WALL_BRIEF),
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=call,
        assistant_message_id="asst_1",
    )
    assert result.get("ok") is False
    assert "plan_brief_needs_sections" in str(result.get("error_message") or "")


def test_create_plan_rejects_questionnaire_brief() -> None:
    project_id, run_id = _new_project_and_run()
    rt = ToolRuntime()
    call = ToolCall(
        tool_call_id=f"tc_{int(time.time())}",
        name="CreatePlan",
        arguments=_create_plan_args(brief=QUESTIONNAIRE_BRIEF),
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=call,
        assistant_message_id="asst_1",
    )
    assert result.get("ok") is False
    assert "plan_brief_questionnaire_template" in str(result.get("error_message") or "")


def test_update_plan_can_change_brief() -> None:
    project_id, run_id = _new_project_and_run()
    rt = ToolRuntime()

    create_call = ToolCall(
        tool_call_id=f"tc_create_{int(time.time())}",
        name="CreatePlan",
        arguments=_create_plan_args(),
    )
    rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=create_call,
        assistant_message_id="asst_1",
    )

    update_call = ToolCall(
        tool_call_id=f"tc_update_{int(time.time())}",
        name="UpdatePlan",
        arguments={"brief": UPDATED_BRIEF},
    )
    result = rt.execute(
        project_id=project_id,
        run_id=run_id,
        call=update_call,
        assistant_message_id="asst_2",
    )
    assert result.get("ok") is True

    run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
    plan = json.loads(run_rec["current_step"])
    assert plan.get("brief") == UPDATED_BRIEF.strip()
    assert "region" in plan.get("brief", "")
