"""
Skill 懒加载 Tier-0 索引（落地 docs/research/next_gen_concept/03 §5「启动只加载索引」）。

把项目 atoms/skills 各 SKILL.md 的 frontmatter `name + description` 与 atoms/memory 文件清单
组装成一个紧凑「外脑索引」块，由 assembler 注入 system prompt。设计哲学约束（10-NEXT 小而美）：
- §10.4 这是 Kernel「组装上下文」职责；§10.8 每轮从外化状态（skills 目录）重建。
- §10.11 只放 name+description 指针，**绝不注入 SKILL.md 正文**（不堆叠 prompt）。
- §10.2 系统只提供「有哪些 skill」的事实边界，选不选由模型判断（不在此做任何路由）。
"""
from __future__ import annotations

import threading
from pathlib import Path

import yaml

from ..workspace.paths import workspace_root
from .memory_index import MEMORY_REL_PREFIX, render_memory_index_lines

# 模块级轻量内存缓存：project_id -> (signature, rendered_str)。纯内存、无磁盘快照（§10.1 少即是稳）。
_CACHE: dict[str, tuple[tuple, str]] = {}
_CACHE_LOCK = threading.Lock()


def _parse_frontmatter(text: str) -> dict:
    """解析首个 ---...--- YAML frontmatter；失败返回空 dict（绝不读正文）。"""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end]
    try:
        data = yaml.safe_load(block)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def resolve_skill_dir(project_id: str, name: str) -> Path | None:
    """按 frontmatter name 或目录名解析 skill 目录；供 UseSkill 工具使用。"""
    query = (name or "").strip()
    if not query:
        return None
    try:
        root = workspace_root(project_id)
    except Exception:
        return None
    skills_dir = root / "atoms" / "skills"
    if not skills_dir.is_dir():
        return None

    by_dir: dict[str, Path] = {}
    by_name: dict[str, Path] = {}
    for md in skills_dir.glob("*/SKILL.md"):
        skill_name, _ = _read_skill_meta(md)
        skill_dir = md.parent
        by_dir[skill_dir.name] = skill_dir
        by_name[skill_name] = skill_dir

    if query in by_name:
        return by_name[query]
    if query in by_dir:
        return by_dir[query]
    return _resolve_nested_training_skill_dir(skills_dir, query)


def _resolve_nested_training_skill_dir(skills_dir: Path, query: str) -> Path | None:
    """嵌套回退：training/*/SKILL.md 子 skill（不进 Tier-0 索引，但可供 UseSkill 按 name 加载）。"""
    training_dir = skills_dir / "training"
    if not training_dir.is_dir():
        return None
    for md in training_dir.glob("*/SKILL.md"):
        skill_name, _ = _read_skill_meta(md)
        skill_dir = md.parent
        if query in (skill_name, skill_dir.name):
            return skill_dir
    return None


def _iter_nested_training_skill_names(skills_dir: Path) -> set[str]:
    training_dir = skills_dir / "training"
    if not training_dir.is_dir():
        return set()
    names: set[str] = set()
    for md in training_dir.glob("*/SKILL.md"):
        n, _ = _read_skill_meta(md)
        names.add(n)
    return names


def list_skill_names(project_id: str) -> list[str]:
    """列出项目可用 skill 的 frontmatter name（顶层 + training 嵌套，去重排序）。"""
    try:
        root = workspace_root(project_id)
    except Exception:
        return []
    skills_dir = root / "atoms" / "skills"
    if not skills_dir.is_dir():
        return []
    names: set[str] = set()
    for md in skills_dir.glob("*/SKILL.md"):
        n, _ = _read_skill_meta(md)
        names.add(n)
    names.update(_iter_nested_training_skill_names(skills_dir))
    return sorted(names)


def _read_skill_meta(skill_md) -> tuple[str, str]:
    """返回 (name, description)，缺失用目录名兜底。只读文件头部，绝不加载正文进 prompt。"""
    fallback_name = skill_md.parent.name
    try:
        # 只读前 4KB 足够覆盖 frontmatter，避免大文件全量读盘。
        head = skill_md.read_text(encoding="utf-8")[:4096]
    except OSError:
        return fallback_name, ""
    fm = _parse_frontmatter(head)
    name = str(fm.get("name") or fallback_name).strip()
    desc = str(fm.get("description") or "").strip()
    return name, desc


def _signature(skills_dir, memory_dir) -> tuple:
    """目录内各文件 (相对名, mtime_ns, size) 的签名，用于缓存失效判断。"""
    sig: list[tuple] = []
    if skills_dir.is_dir():
        for md in sorted(skills_dir.glob("*/SKILL.md")):
            try:
                st = md.stat()
                sig.append((md.parent.name, st.st_mtime_ns, st.st_size))
            except OSError:
                continue
    if memory_dir.is_dir():
        for f in sorted(memory_dir.glob("*.md")):
            if f.name.lower() == "readme.md":
                continue
            try:
                st = f.stat()
                sig.append(("mem:" + f.name, st.st_mtime_ns, st.st_size))
            except OSError:
                continue
    return tuple(sig)


def _render(skills_dir, memory_dir) -> str:
    skills: list[tuple[str, str]] = []
    if skills_dir.is_dir():
        for md in sorted(skills_dir.glob("*/SKILL.md")):
            name, desc = _read_skill_meta(md)
            skills.append((name, desc))

    if not skills:
        # 无技能则不注入任何东西（§10.11 prompt 越短越好）。
        return ""

    memory_lines: list[str] = []
    if memory_dir.is_dir():
        memory_lines = render_memory_index_lines(memory_dir)

    lines: list[str] = []
    lines.append("## 项目外脑索引（开工前必读 · 仅索引，按需加载）")
    lines.append(
        "开工前必须先扫本索引，判断是否有匹配 Skill 与相关 memory 标题；"
        "Skill 匹配时先 UseSkill(name)，其结果会触发 CreatePlan 提示；"
        "memory 标题相关时先 UseMemory(path/skill)，明确无关才跳过。"
    )
    lines.append("<skills>  # SOP 入口：UseSkill(name)；加载后按 tool result 的 plan_trigger 创建计划")
    for name, desc in skills:
        lines.append(f"- {name}: {desc}" if desc else f"- {name}")
    lines.append("</skills>")
    if memory_lines:
        lines.append(
            f"<memory>  # 已沉淀经验（仅标题索引）；读取用 UseMemory，写入用 WriteMemory；勿用 ReadFile/Grep 读 {MEMORY_REL_PREFIX}"
        )
        lines.extend(memory_lines)
        lines.append("</memory>")
    lines.append("（atoms/knowledge/ 为工程师维护的领域知识，需要时按需 ReadFile。是否匹配、是否加载由你判断。）")
    return "\n".join(lines)


def build_skill_index(project_id: str) -> str:
    """构建项目外脑索引块（带轻量缓存）。无技能时返回 ""。"""
    try:
        root = workspace_root(project_id)
    except Exception:
        return ""
    skills_dir = root / "atoms" / "skills"
    memory_dir = root / "atoms" / "memory"

    sig = _signature(skills_dir, memory_dir)
    with _CACHE_LOCK:
        cached = _CACHE.get(project_id)
        if cached is not None and cached[0] == sig:
            return cached[1]
    rendered = _render(skills_dir, memory_dir)
    with _CACHE_LOCK:
        _CACHE[project_id] = (sig, rendered)
    return rendered
