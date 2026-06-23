"""图节点工厂。

- agent 类节点（env_setup + phase1..7 + phase9）：调用 ctx.agent_runner 在同一 run 上
  驱动对应 phase 的 ATOMS agent，产出沿用现有 SSE 契约（前端零改动）。
- Phase 8 拆成 submit / await / collect 三节点：
  - submit：先驱动 workflow-packager agent 打包当前层 → 再由 bridge 代码提交 job（流程控制代码化）。
  - await：interrupt() 挂起 + 落盘，等外部 resume 回填 job 产物。
  - collect：bridge 收集产物 → 写 last_layer_metrics / last_layer_passed → 进 decision_gate。
- handle_fail：统一失败/超时落点。
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.types import interrupt

from .context import PHASE_SKILL_MAP, OrchestrationContext

# 各 agent phase 完成后写入 artifact_paths 的约定键 → 相对路径。
# 图只关心"指针存在"，内容由 node 内 agent 按 skill 落盘。
PHASE_ARTIFACTS: dict[str, dict[str, str]] = {
    "phase1_data": {
        "data_profile_report": "products/reports/data_profile_report.md",
        "data_split_plan": "products/reports/data_split_plan.md",
    },
    "phase2_deep": {
        "baseline_report": "products/reports/baseline_report.md",
    },
    "phase3_fe": {
        "fe_report": "products/reports/fe_report.md",
    },
    "phase4_model": {
        "model_selection_report": "products/reports/model_selection_report.md",
    },
    "phase5_plan": {
        "experiment_plan_json": "products/experiments/experiment_plan.json",
        "experiment_plan_md": "products/experiments/experiment_plan.md",
    },
    "phase9_deliver": {
        "training_report": "products/reports/training_report.md",
        "test_report": "products/reports/test_report.md",
        "model_dir": "products/models/model_v1/",
    },
}


def _phase_instruction(phase: str, desc: str, state: dict[str, Any]) -> str:
    skill, label = PHASE_SKILL_MAP.get(phase, (phase, phase))
    layer = int(state.get("current_layer") or 1)
    base = f"执行 {label}：UseSkill('{skill}') 完成本阶段产出物。"
    if phase in ("phase6_train", "phase7_eval", "phase8_submit"):
        base += f" 仅处理 Layer {layer}。"
    return base


def make_agent_phase_node(ctx: OrchestrationContext, phase: str):
    """构造一个 agent 类 phase 节点。"""
    skill, _label = PHASE_SKILL_MAP.get(phase, (phase, phase))

    async def node(state: dict[str, Any]) -> dict[str, Any]:
        project_id = str(state["project_id"])
        run_id = str(state["run_id"])
        thread_id = str(state["thread_id"])
        desc = str(state.get("task_desc") or "")

        ctx.emit_progress(
            project_id=project_id, run_id=run_id, kind="pipeline_phase_started",
            payload={"phase": phase, "layer": state.get("current_layer")},
        )

        result = await ctx.agent_runner(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            phase=phase,
            skill=skill,
            instruction=_phase_instruction(phase, desc, state),
            state=state,
            auto_confirm=bool(state.get("auto_confirm", True)),
        )

        updates: dict[str, Any] = {"current_phase": phase}
        if phase in ("phase6_train", "phase7_eval"):
            updates["current_sub_phase"] = "train" if phase == "phase6_train" else "eval"

        if not result.ok:
            updates.update(status="failed", termination_reason=f"{phase} 执行失败: {result.error}")
            return updates

        # 写入约定产物指针 + agent 实际回填的 artifacts。
        artifacts = dict(PHASE_ARTIFACTS.get(phase, {}))
        artifacts.update(result.artifacts or {})
        if artifacts:
            updates["artifact_paths"] = artifacts

        # Phase 5：尝试从 experiment_plan 读取 total_layers。
        if phase == "phase5_plan":
            total = _read_total_layers(project_id, artifacts.get("experiment_plan_json"))
            if total > 0:
                updates["total_layers"] = total

        ctx.emit_progress(
            project_id=project_id, run_id=run_id, kind="pipeline_phase_finished",
            payload={"phase": phase, "ok": True},
        )
        return updates

    return node


def make_phase8_submit_node(ctx: OrchestrationContext):
    """Phase 8 提交：打包当前层（agent）→ bridge 代码提交 job。幂等。"""

    async def node(state: dict[str, Any]) -> dict[str, Any]:
        project_id = str(state["project_id"])
        run_id = str(state["run_id"])
        thread_id = str(state["thread_id"])
        layer = int(state.get("current_layer") or 1)

        # 幂等：已提交过本层 job 则跳过（resume 重入保护）。
        if state.get("job_id"):
            return {"current_sub_phase": "await"}

        ctx.emit_progress(
            project_id=project_id, run_id=run_id, kind="pipeline_phase_started",
            payload={"phase": "phase8_submit", "layer": layer},
        )

        # 1) 驱动 workflow-packager agent 打包当前层（只打包，不提交）。
        result = await ctx.agent_runner(
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            phase="phase8_submit",
            skill="workflow-packager",
            instruction=_phase_instruction("phase8_submit", str(state.get("task_desc") or ""), state)
            + "本节点只负责【打包】当前层为 LaunchPad workflow package（workflow.yaml + scripts/），"
            f"并把 package 目录的相对路径以 artifact_paths['layer_{layer}_workflow_dir'] 形式记录；"
            "实际提交执行由编排层代码负责，你不要调用 TriggerWorkflow。",
            state=state,
            auto_confirm=bool(state.get("auto_confirm", True)),
        )
        updates: dict[str, Any] = {"current_phase": "phase8_submit", "current_sub_phase": "submit"}
        if result.artifacts:
            updates["artifact_paths"] = dict(result.artifacts)
        if not result.ok:
            updates.update(status="failed", termination_reason=f"phase8 打包失败: {result.error}")
            return updates

        # 2) bridge 代码提交 job。
        try:
            merged = {**state, **updates, "artifact_paths": {**(state.get("artifact_paths") or {}), **(updates.get("artifact_paths") or {})}}
            submitted = await ctx.launchpad.submit(project_id=project_id, run_id=run_id, state=merged)
        except Exception as exc:  # noqa: BLE001
            updates.update(status="failed", termination_reason=f"phase8 提交失败: {exc}")
            return updates

        job_id = str(submitted.get("job_id") or "")
        if not job_id:
            updates.update(status="failed", termination_reason="phase8 提交未返回 job_id")
            return updates

        updates.update(
            job_id=job_id,
            job_status=str(submitted.get("status") or "SUBMITTED"),
            submitted_at=time.time(),
            current_sub_phase="await",
        )
        ctx.emit_progress(
            project_id=project_id, run_id=run_id, kind="pipeline_job_submitted",
            payload={"layer": layer, "job_id": job_id, "prefect_url": submitted.get("prefect_url")},
        )
        return updates

    return node


def make_phase8_await_node(ctx: OrchestrationContext):
    """Phase 8 等待：interrupt 挂起，等外部 resume 回填 job 终态产物。"""

    async def node(state: dict[str, Any]) -> dict[str, Any]:
        # 幂等：已拿到 job 产物则不再挂起。
        if state.get("job_results"):
            return {"current_sub_phase": "collect"}

        job_id = str(state.get("job_id") or "")
        ctx.emit_progress(
            project_id=str(state["project_id"]), run_id=str(state["run_id"]),
            kind="pipeline_awaiting_job", payload={"job_id": job_id, "layer": state.get("current_layer")},
        )
        # 挂起：state 落盘，进程可释放。外部监控发现 job 终态后 resume 回填 artifacts。
        resumed = interrupt({"awaiting_job": job_id, "layer": state.get("current_layer")})
        return {"job_results": resumed or {}, "current_sub_phase": "collect"}

    return node


def make_phase8_collect_node(ctx: OrchestrationContext):
    """Phase 8 收集：bridge 汇总产物 → 写 last_layer_metrics / last_layer_passed。"""

    async def node(state: dict[str, Any]) -> dict[str, Any]:
        project_id = str(state["project_id"])
        run_id = str(state["run_id"])
        job_id = str(state.get("job_id") or "")

        try:
            collected = await ctx.launchpad.collect(
                project_id=project_id, run_id=run_id, job_id=job_id, state=state
            )
        except Exception as exc:  # noqa: BLE001
            return {"status": "failed", "termination_reason": f"phase8 收集失败: {exc}"}

        # 优先用 resume 回填的产物（含真实 metrics/passed），否则用 bridge.collect。
        job_results = dict(state.get("job_results") or {})
        metrics = dict(job_results.get("metrics") or collected.get("metrics") or {})
        if "best_config" not in metrics and job_results.get("best_config"):
            metrics["best_config"] = job_results["best_config"]

        passed = job_results.get("passed")
        if passed is None:
            passed = collected.get("passed")
        if passed is None:
            passed = bool(collected.get("succeeded"))

        ctx.emit_progress(
            project_id=project_id, run_id=run_id, kind="pipeline_layer_collected",
            payload={"layer": state.get("current_layer"), "passed": bool(passed)},
        )
        return {
            "current_sub_phase": "collect",
            "last_layer_metrics": metrics,
            "last_layer_passed": bool(passed),
            "job_status": str(collected.get("status") or ""),
        }

    return node


def handle_fail_node(state: dict[str, Any]) -> dict[str, Any]:
    """失败/超时统一落点：标记 terminated（若上游已置 failed 则沿用）。"""
    if state.get("status") in ("failed", "terminated"):
        return {}
    return {"status": "terminated", "termination_reason": state.get("termination_reason") or "未知失败"}


def finalize_node(state: dict[str, Any]) -> dict[str, Any]:
    """Phase 9 后的收尾：标记 completed。"""
    if state.get("status") in ("failed", "terminated"):
        return {}
    return {"status": "completed", "current_phase": "phase9_deliver"}


def _read_total_layers(project_id: str, plan_rel_path: str | None) -> int:
    if not plan_rel_path:
        return 0
    try:
        import json
        from ..workspace.paths import workspace_root
        p = workspace_root(project_id) / plan_rel_path
        if not p.exists():
            return 0
        data = json.loads(p.read_text(encoding="utf-8"))
        strat = data.get("experiment_strategy") or {}
        layers = strat.get("layers") or data.get("layers") or []
        return len(layers) if isinstance(layers, list) else 0
    except Exception:
        return 0
