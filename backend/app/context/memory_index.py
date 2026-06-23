"""
Memory 索引与路径解析（Tier-0 标题级索引 + UseMemory/WriteMemory 共用逻辑）。

设计约束（克制升级）：
- 只扫描 ## Lesson: / ## Fact: 标题，不把正文注入 system prompt。
- 不做语义检索；query 仅做标题级子串过滤。
- jail：仅允许 atoms/memory/ 下扁平 .md 文件。
"""
from __future__ import annotations

import re
from pathlib import Path

from ..workspace.paths import workspace_root

MEMORY_REL_PREFIX = "atoms/memory/"
MAX_TITLES_PER_FILE = 5
MEMORY_INDEX_CHAR_BUDGET = 1500

_ENTRY_HEADING_RE = re.compile(r"^##\s+(Lesson|Fact):\s+(.+?)\s*$", re.MULTILINE)

_LESSON_REQUIRED = ("Context", "Trigger", "Action", "Validation", "Reuse Hint")
_FACT_REQUIRED = ("Statement", "Evidence", "Scope", "Last Verified")
_LESSON_OPTIONAL = ("Symptom", "Root Cause", "Fix")
_LESSON_FIELD_ORDER = ("Context", "Trigger", "Symptom", "Root Cause", "Action", "Fix", "Validation", "Reuse Hint")
_FACT_FIELD_ORDER = ("Statement", "Evidence", "Scope", "Last Verified")


def _memory_dir(project_id: str) -> Path | None:
    try:
        root = workspace_root(project_id)
    except Exception:
        return None
    d = root / "atoms" / "memory"
    return d if d.is_dir() else None


def validate_memory_filename(target: str) -> str:
    """校验 target 为扁平 .md 文件名；非法则抛 ValueError。"""
    name = (target or "").strip()
    if not name:
        raise ValueError("empty_target")
    if "/" in name or "\\" in name or ".." in name:
        raise ValueError("path_traversal")
    if not name.lower().endswith(".md"):
        raise ValueError("not_md")
    if name.lower() == "readme.md":
        raise ValueError("readme_reserved")
    return name


def resolve_memory_path(project_id: str, path: str) -> Path | None:
    """解析 atoms/memory/ 内文件绝对路径；不存在返回 None。"""
    try:
        filename = validate_memory_filename(path)
    except ValueError:
        return None
    mem_dir = _memory_dir(project_id)
    if mem_dir is None:
        return None
    target = (mem_dir / filename).resolve()
    try:
        target.relative_to(mem_dir.resolve())
    except ValueError:
        return None
    return target if target.is_file() else None


def lessons_filename_for_skill(skill: str) -> str:
    return f"{(skill or '').strip()}_lessons.md"


def resolve_memory_by_skill(project_id: str, skill: str) -> tuple[Path | None, str]:
    """按 skill 名解析对应 *_lessons.md；返回 (path_or_none, expected_filename)。"""
    query = (skill or "").strip()
    if not query:
        return None, ""
    expected = lessons_filename_for_skill(query)
    mem_dir = _memory_dir(project_id)
    if mem_dir is None:
        return None, expected
    target = mem_dir / expected
    return (target if target.is_file() else None), expected


def scan_entry_titles(file_path: Path, *, max_titles: int = MAX_TITLES_PER_FILE) -> list[str]:
    """扫描文件中的 Lesson/Fact 条目标题（不含 ## 前缀）。"""
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError:
        return []
    titles: list[str] = []
    for m in _ENTRY_HEADING_RE.finditer(text):
        kind, title = m.group(1), m.group(2).strip()
        titles.append(f"{kind}: {title}")
        if len(titles) >= max_titles:
            break
    return titles


def list_memory_files(project_id: str) -> list[dict]:
    """列出 memory 目录下各 .md 文件及其条目标题。"""
    mem_dir = _memory_dir(project_id)
    if mem_dir is None:
        return []
    out: list[dict] = []
    for f in sorted(mem_dir.glob("*.md")):
        if f.name.lower() == "readme.md":
            continue
        titles = scan_entry_titles(f)
        out.append(
            {
                "filename": f.name,
                "rel_path": f"{MEMORY_REL_PREFIX}{f.name}",
                "titles": titles,
            }
        )
    return out


def filter_titles_by_query(titles: list[str], query: str) -> list[str]:
    """轻量标题过滤（子串匹配，大小写不敏感）。"""
    q = (query or "").strip().lower()
    if not q:
        return list(titles)
    return [t for t in titles if q in t.lower()]


def render_memory_index_lines(memory_dir: Path, *, budget: int = MEMORY_INDEX_CHAR_BUDGET) -> list[str]:
    """生成带条目标题的 memory 索引行，受字符预算约束。"""
    lines: list[str] = []
    used = 0
    truncated = False
    for f in sorted(memory_dir.glob("*.md")):
        if f.name.lower() == "readme.md":
            continue
        titles = scan_entry_titles(f)
        if titles:
            title_part = "; ".join(titles)
            line = f"- {MEMORY_REL_PREFIX}{f.name}: {title_part}"
        else:
            line = f"- {MEMORY_REL_PREFIX}{f.name}"
        if used + len(line) + 1 > budget and lines:
            truncated = True
            break
        lines.append(line)
        used += len(line) + 1
    if truncated:
        lines.append("（memory 索引已截断；用 UseMemory 读取详情）")
    return lines


def entry_heading_exists(content: str, kind: str, title: str) -> bool:
    """检查文件中是否已有同标题条目。"""
    needle = f"## {kind.capitalize()}: {title.strip()}"
    return needle in content


def _format_fields_block(fields: dict, order: tuple[str, ...]) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for key in order:
        if key in fields and str(fields[key]).strip():
            lines.append(f"- {key}: {str(fields[key]).strip()}")
            seen.add(key)
    for key, val in fields.items():
        if key in seen or not str(val).strip():
            continue
        lines.append(f"- {key}: {str(val).strip()}")
    return lines


def format_lesson_block(*, title: str, fields: dict, source: str | None = None) -> str:
    body_lines = _format_fields_block(fields, _LESSON_FIELD_ORDER)
    if source and str(source).strip():
        body_lines.append(f"- Source: {str(source).strip()}")
    return "## Lesson: " + title.strip() + "\n" + "\n".join(body_lines) + "\n"


def format_fact_block(*, title: str, fields: dict, source: str | None = None) -> str:
    body_lines = _format_fields_block(fields, _FACT_FIELD_ORDER)
    if source and str(source).strip():
        body_lines.append(f"- Source: {str(source).strip()}")
    return "## Fact: " + title.strip() + "\n" + "\n".join(body_lines) + "\n"


def validate_lesson_fields(fields: dict) -> list[str]:
    missing = [k for k in _LESSON_REQUIRED if not str((fields or {}).get(k) or "").strip()]
    return missing


def validate_fact_fields(fields: dict) -> list[str]:
    missing = [k for k in _FACT_REQUIRED if not str((fields or {}).get(k) or "").strip()]
    return missing


def promote_hint_for_lesson(fields: dict) -> str | None:
    """具备条件-动作-结果三元组时提示晋升 Skill。"""
    trigger = str((fields or {}).get("Trigger") or "").strip()
    action = str((fields or {}).get("Action") or "").strip()
    validation = str((fields or {}).get("Validation") or "").strip()
    if trigger and action and validation:
        return (
            "本 Lesson 含 Trigger-Action-Validation 三元组，具备跨任务复用潜力。"
            "可在最终回复中**提议**将其晋升到 atoms/skills/（如补充 checklist 条目），勿自动修改 Skill。"
        )
    return None
