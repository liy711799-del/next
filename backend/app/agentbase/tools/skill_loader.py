"""Shared Skill loading semantics for chat tools and LangGraph phases.

This module performs filesystem resolution and payload construction only.  Callers
decide whether loading is user-visible (the regular UseSkill tool) or internal
(LangGraph phase bootstrap).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...context.skill_index import _read_skill_meta, list_skill_names, resolve_skill_dir


SUBRESOURCE_DIRS = ("workflows", "templates", "checklists", "references")
PLAN_HINT = (
    "已加载 Skill SOP。若当前没有 active plan，下一步必须调用 CreatePlan，"
    "基于该 SOP 拆解细粒度、可验收步骤，等待用户确认后再执行。"
)
PLAN_TRIGGER = {
    "required": True,
    "next_tool": "CreatePlan",
    "instruction": PLAN_HINT,
}


class SkillLoadError(RuntimeError):
    """Stable error raised when a Skill or one of its resources cannot be loaded."""


def _list_resources(base: Path) -> list[str]:
    out: list[str] = []
    for sub in SUBRESOURCE_DIRS:
        directory = base / sub
        if not directory.is_dir():
            continue
        for file_path in sorted(directory.rglob("*")):
            if file_path.is_file():
                out.append(str(file_path.relative_to(base)).replace("\\", "/"))
    return out


def load_skill_payload(
    *, project_id: str, name: str, resource: str | None = None
) -> dict[str, Any]:
    """Load a Skill SOP or scoped resource without publishing UI events."""
    skill_query = str(name or "").strip()
    resource_query = str(resource or "").strip() or None
    skill_dir = resolve_skill_dir(project_id, skill_query)
    if skill_dir is None:
        available = list_skill_names(project_id)
        hint = f" 可用: {', '.join(available)}" if available else ""
        raise SkillLoadError(f"skill_not_found:{skill_query}{hint}")

    skill_md_path = skill_dir / "SKILL.md"
    skill_display_name, _ = _read_skill_meta(skill_md_path)

    if resource_query:
        raw = resource_query.lstrip("/")
        if ".." in raw.split("/"):
            raise SkillLoadError("path_traversal_attempt")
        target = (skill_dir / raw).resolve()
        try:
            target.relative_to(skill_dir.resolve())
        except ValueError as exc:
            raise SkillLoadError("path_traversal_attempt") from exc
        if not target.is_file():
            raise SkillLoadError(f"resource_not_found:{resource_query}")
        try:
            content = target.read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillLoadError(f"read_error:{exc}") from exc
        return {
            "ok": True,
            "tool_name": "UseSkill",
            "skill": skill_display_name,
            "resource": raw,
            "content": content,
        }

    if not skill_md_path.is_file():
        raise SkillLoadError(f"skill_md_missing:{skill_display_name}")
    try:
        content = skill_md_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SkillLoadError(f"read_error:{exc}") from exc
    return {
        "ok": True,
        "tool_name": "UseSkill",
        "skill": skill_display_name,
        "content": content,
        "resources": _list_resources(skill_dir),
        "plan_hint": PLAN_HINT,
        "plan_trigger": dict(PLAN_TRIGGER),
    }
