"""Helpers for plan completion wrap-up summaries (FinishPlan)."""
from __future__ import annotations

from typing import Any


def aggregate_plan_artifacts(plan_data: dict[str, Any]) -> list[str]:
    """Collect unique artifact paths from all plan steps."""
    steps = plan_data.get("steps") if isinstance(plan_data.get("steps"), list) else []
    seen: set[str] = set()
    out: list[str] = []
    for st in steps:
        if not isinstance(st, dict):
            continue
        arts = st.get("artifacts")
        if not isinstance(arts, list):
            continue
        for raw in arts:
            path = str(raw).strip()
            if path and path not in seen:
                seen.add(path)
                out.append(path)
    return out


def append_archive_footer(text: str, archived_path: str | None) -> str:
    """Append a clickable @workspace path footer when a plan was archived."""
    ap = (archived_path or "").strip().lstrip("/")
    if not ap:
        return text
    mention = f"@{ap}"
    if mention in text or ap in text:
        return text
    footer = f"\n\n执行完的计划已归档至 {mention}"
    return text.rstrip() + footer


def build_fallback_summary_text(
    *,
    title: str,
    summary: str,
    artifacts: list[str],
    archived_path: str | None = None,
) -> str:
    """Deterministic user-visible summary when wrap-up LLM yields no content."""
    lines: list[str] = []
    if title.strip():
        lines.append(f"## 计划已完成：{title.strip()}")
    else:
        lines.append("## 计划已完成")

    if summary.strip():
        lines.append("")
        lines.append(summary.strip())

    if artifacts:
        lines.append("")
        lines.append("### 交付物")
        for path in artifacts:
            lines.append(f"- @{path}")

    if not summary.strip() and not artifacts:
        lines.append("")
        lines.append("本计划所有步骤已完成。请在工作区查看产出文件。")

    return append_archive_footer("\n".join(lines), archived_path)


def build_plan_wrapup_instruction(
    *,
    title: str,
    summary: str,
    artifacts: list[str],
    archived_path: str | None = None,
) -> str:
    """System instruction for the post-FinishPlan wrap-up LLM call."""
    base = (
        "计划已结束（FinishPlan 成功）。请用简洁中文给出最终总结："
        "1) 产出了哪些交付物（每条必须用 @完整相对路径 或 [显示名](完整相对路径) 标注，禁止只写文件名）；"
        "2) 关键结论；3) 如需后续可一句话提示用户。"
        "本次回复禁止调用任何工具，只输出文本。"
    )
    ctx: list[str] = []
    if title.strip():
        ctx.append(f"计划标题：{title.strip()}")
    if summary.strip():
        ctx.append(f"模型提交的 summary：{summary.strip()}")
    if artifacts:
        ctx.append("各步骤 artifacts：" + "、".join(artifacts))
    ap = (archived_path or "").strip().lstrip("/")
    if ap:
        ctx.append(f"计划归档路径：{ap}（系统会在总结末尾自动追加可点击 @ 路径，无需重复书写）")
    if not ctx:
        return base
    return base + "\n\n参考信息：\n" + "\n".join(ctx)


def build_wrapup_control_notice_text(
    *,
    artifacts: list[str],
    archived_path: str | None = None,
) -> str:
    """Short notice when both LLM wrap-up and template text could not be shown."""
    if artifacts:
        preview = "、".join(f"@{p}" for p in artifacts[:8])
        suffix = "" if len(artifacts) <= 8 else f" 等共 {len(artifacts)} 项"
        body = f"计划已完成。自动总结生成失败，请查看产出：{preview}{suffix}"
    else:
        body = "计划已完成。自动总结生成失败，请在工作区查看产物。"
    return append_archive_footer(body, archived_path)
