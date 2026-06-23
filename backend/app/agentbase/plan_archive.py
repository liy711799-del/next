"""Archive finished plans to workspace products/guides/."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ..workspace.paths import ensure_workspace_layout, workspace_root

logger = logging.getLogger(__name__)


def _meta_line(key: str, value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return f"> {key}: {text}"


def render_plan_markdown(plan_data: dict[str, Any]) -> str:
    """Render plan JSON (brief + steps + optional summary) as Markdown."""
    title = str(plan_data.get("title") or "未命名计划").strip()
    lines: list[str] = [f"# {title}", ""]

    meta_lines = [
        _meta_line("plan_id", plan_data.get("plan_id")),
        _meta_line("status", plan_data.get("status")),
        _meta_line("created_at", plan_data.get("created_at")),
        _meta_line("confirmed_at", plan_data.get("confirmed_at")),
        _meta_line("finished_at", plan_data.get("finished_at")),
    ]
    meta_lines = [m for m in meta_lines if m]
    if meta_lines:
        lines.extend(meta_lines)
        lines.append("")

    brief = str(plan_data.get("brief") or "").strip()
    lines.append("## 计划说明")
    lines.append("")
    lines.append(brief if brief else "（无）")
    lines.append("")

    steps = plan_data.get("steps") if isinstance(plan_data.get("steps"), list) else []
    lines.append("## 执行路线")
    lines.append("")
    if not steps:
        lines.append("（无步骤）")
        lines.append("")
    else:
        for i, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                continue
            step_title = str(step.get("title") or f"Step {i}").strip()
            step_status = str(step.get("status") or "pending").strip()
            lines.append(f"### {i}. {step_title} — {step_status}")
            step_id = str(step.get("step_id") or "").strip()
            if step_id:
                lines.append(f"- **step_id**: {step_id}")
            lines.append(f"- **status**: {step_status}")
            desc = str(step.get("description") or "").strip()
            if desc:
                lines.append(f"- **description**: {desc}")
            done_criteria = str(step.get("done_criteria") or "").strip()
            if done_criteria:
                lines.append(f"- **done_criteria**: {done_criteria}")
            arts = step.get("artifacts")
            if isinstance(arts, list) and arts:
                art_str = ", ".join(f"`{str(a).strip()}`" for a in arts if str(a).strip())
                if art_str:
                    lines.append(f"- **artifacts**: {art_str}")
            lines.append("")

    summary = str(plan_data.get("summary") or "").strip()
    if summary:
        lines.append("## 收尾总结")
        lines.append("")
        lines.append(summary)
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def plan_archive_rel_path(plan_id: str) -> str:
    """Workspace-relative path for an archived plan file."""
    pid = str(plan_id or "").strip()
    if not pid:
        raise ValueError("plan_id_required")
    return f"products/guides/{pid}.md"


def archive_finished_plan(*, project_id: str, plan_data: dict[str, Any]) -> str:
    """
    Write finished plan to products/guides/{plan_id}.md.
    Returns workspace-relative path (e.g. products/guides/plan_xxx.md).
    """
    plan_id = str(plan_data.get("plan_id") or "").strip()
    if not plan_id:
        raise ValueError("plan_id_required")

    ensure_workspace_layout(project_id)
    rel_path = plan_archive_rel_path(plan_id)
    root = workspace_root(project_id).resolve()
    dest = (root / rel_path).resolve()
    dest.relative_to(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(render_plan_markdown(plan_data), encoding="utf-8")
    logger.info(
        "plan_archived project=%s plan_id=%s path=%s",
        project_id,
        plan_id,
        rel_path,
    )
    return rel_path
