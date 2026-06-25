from __future__ import annotations

from typing import Any


def _tool_schema(
    *,
    name: str,
    description: str,
    parameters: dict[str, Any],
    parallel_safe: bool = False,
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
            # Phase 1: single source of truth for safe batching.
            "x_parallel_safe": bool(parallel_safe),
        },
    }

# 系统工具
def system_tools() -> list[dict[str, Any]]:
    """
    OpenAI-compatible tool schemas (Phase 1).
    Keep this list fixed at the system/kernel level; projects cannot add tools here.
    """
    return [
        _tool_schema(
            name="CompactContext",
            description="系统工具：对历史对话做 append-only 的 compact（写入 conversation_summary + context_compact_marker），以控制上下文长度。一般由 runner 自动触发，模型不应主动频繁调用。",
            parameters={
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "触发原因（可选，主要用于审计/日志）"},
                },
                "required": [],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="ListDir",
            description="List entries under a directory in the project workspace. '/' means workspace root (not the machine filesystem root).",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative directory. Use '/' for root. Never use host paths like /Users/...."},
                    "ignore_globs": {"type": "array", "items": {"type": "string"}, "description": "Glob patterns to ignore."},
                },
                "required": [],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="ReadFile",
            description=(
                    "Read a UTF-8 text file in the workspace. path must be workspace-relative (e.g. input/raw/note.md); do not use machine paths like /Users/.... "
                    "The path string must match the on-disk filename exactly (Unicode, full-width brackets, no extra spaces inside the name). "
                    "If unsure, list the directory with Bash or ListDir first, then copy the exact name. "
                    "Binary formats (.xlsx, .xls, .docx, .pdf, images, etc.) are not supported — "
                    "for documents (PDF/Word/Excel/PPT/CSV) use ReadDocument; for images use AnalyzeImage. "
                    "Content is subject to an internal max_chars budget (~24 000 chars). "
                    "If the result contains is_truncated=true, the budget was hit: "
                    "increasing limit= will NOT show more content. "
                    "Instead use offset= to page forward, or Bash to process the file."
                ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative file path; never a host absolute path."},
                    "offset": {"type": "integer", "description": "Start line number (1-based). Use to page forward when content was truncated."},
                    "limit": {"type": "integer", "description": "Max number of lines to read. Does NOT override the max_chars budget."},
                },
                "required": ["path"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="UseSkill",
            description=(
                "加载/回看一个已在【项目外脑索引】中列出的 Skill：返回其 SKILL.md 正文与子资源清单，"
                "用于据此构建细粒度 Plan，或在执行中回看具体 workflow/template/checklist。传 resource 可加载某个"
                "子资源（如 'workflows/01-x.md'）。这是读取 atoms/skills/ 的**唯一且可重复**的方式——不要用 ReadFile 读 atoms/skills/。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Skill 名称（外脑索引里的 name，或其目录名）。",
                    },
                    "resource": {
                        "type": "string",
                        "description": (
                            "可选，该 Skill 目录下的子资源相对路径，如 "
                            "'workflows/01-x.md'/'checklists/y.md'/'references/z.md'；"
                            "缺省返回 SKILL.md 正文+子资源清单。"
                        ),
                    },
                },
                "required": ["name"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="UseMemory",
            description=(
                "读取/浏览项目外脑经验库 atoms/memory/：默认返回文件清单与各文件条目标题；"
                "传 path 读取某个 .md 全文；传 skill 优先读取 <skill>_lessons.md。"
                "query 仅做标题级子串过滤（非语义检索）。"
                "这是读取 atoms/memory/ 的**唯一且可重复**的方式——不要用 ReadFile/Grep 读 atoms/memory/。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "memory 文件名，如 observations.md 或 data-analysis_lessons.md。",
                    },
                    "skill": {
                        "type": "string",
                        "description": "Skill 名称；优先读取 <skill>_lessons.md。",
                    },
                    "query": {
                        "type": "string",
                        "description": "可选，对条目标题做轻量子串过滤（非全文语义检索）。",
                    },
                },
                "required": [],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="WriteMemory",
            description=(
                "向 atoms/memory/ 结构化追加 Lesson 或 Fact 条目（自动去重、统一格式）。"
                "lesson 用于可复用任务经验；fact 用于业务事实/观察。"
                "禁止写入任务进度、临时结论或一次性日志。"
                "不会自动修改 atoms/skills/ 或 atoms/knowledge/。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": ["lesson", "fact"],
                        "description": "条目类型：lesson（经验）或 fact（事实）。",
                    },
                    "target": {
                        "type": "string",
                        "description": "目标文件名，如 observations.md 或 data-analysis_lessons.md。",
                    },
                    "title": {"type": "string", "description": "条目标题（用于去重）。"},
                    "fields": {
                        "type": "object",
                        "description": (
                            "结构化字段。lesson 至少含 Context/Trigger/Action/Validation/Reuse Hint；"
                            "fact 至少含 Statement/Evidence/Scope/Last Verified。"
                        ),
                    },
                    "source": {
                        "type": "string",
                        "description": "可选，来源证据摘要（plan 步骤、工具输出等）。",
                    },
                },
                "required": ["kind", "target", "title", "fields"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="ReadDocument",
            description=(
                "把 PDF / Word(docx) / Excel(xlsx) / PPT(pptx) / CSV / HTML 等文档读成 Markdown 供阅读"
                "与分析（基于 markitdown）。纯文本/代码文件请用 ReadFile；图片用 AnalyzeImage；"
                "扫描/图片型 PDF（本工具提取为空时）改用 AnalyzeImage 逐页识别。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "workspace 相对路径的文档文件；禁止本机绝对路径或 URL。"},
                    "max_chars": {"type": "integer", "description": "可选，限制返回 Markdown 的最大字符数（默认走系统预算，过长会截断）。"},
                },
                "required": ["path"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="WriteFile",
            description="Propose writing (overwriting) a UTF-8 text file. The change will be stashed and requires manual user approval to be physically applied to the disk.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative path; never a host path like /Users/...."},
                    "content": {"type": "string", "description": "Full file content to write."},
                },
                "required": ["path", "content"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="SearchReplace",
            description="Propose editing an existing file by providing a unified diff patch (hunks with @@ and +/- lines). This is the preferred way to modify files. The change will be stashed and requires manual user approval.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative target file; never a host absolute path."},
                    "diff": {
                        "type": "string",
                        "description": "Unified diff hunks that apply to the target file. Must include at least one @@ hunk header and use standard diff line prefixes: ' ' for context, '-' for removals, '+' for additions. File headers (---/+++) are optional.",
                    },
                },
                "required": ["path", "diff"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="DeleteFile",
            description=(
                "Propose soft-deleting a file or directory: move to archive/trash/ with unique "
                "renaming and .meta metadata (same as UI delete). Requires user approval. "
                "Do NOT use Bash rm or mv to archive/trash/ instead."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Workspace-relative path to soft-delete (e.g. lab/foo.md).",
                    },
                },
                "required": ["path"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="RestoreFile",
            description=(
                "Propose restoring a file from archive/trash/ to its original path (from .meta). "
                "path must be a trash item path from ListDir('archive/trash'). Requires approval."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Trash item path, e.g. /archive/trash/1718_abcd12_report.md",
                    },
                },
                "required": ["path"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="PermanentDeleteFile",
            description=(
                "Propose permanently deleting a file/directory in archive/trash/ (physical remove). "
                "Use only when the user explicitly asks to permanently delete or empty trash. "
                "Requires approval. Do NOT use Bash rm."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Trash item path under archive/trash/.",
                    },
                },
                "required": ["path"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="Bash",
            description=(
                "Propose executing a bash command (stateless). Use 'python -c' ONLY for simple one-liners. For complex logic, nested quotes, or file paths containing special characters (spaces, Chinese punctuation like '、', or full-width spaces '　'), you MUST use WriteFile to create a script and then run it. When using file paths, use raw characters directly; NEVER use Unicode escapes (like \\u3000). Paths must match actual filenames from ListDir/ls exactly—do not invent extra spaces around CJK text (a common cause of Errno 2). The command will be stashed and requires manual user approval."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run."},
                    "timeout_s": {"type": "number", "description": "Timeout in seconds (optional)."},
                },
                "required": ["command"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="Glob",
            description=(
                "Find files by name/path glob across the workspace tree (read-only; complement to Grep). "
                "Use this to discover files (e.g. '**/*.csv', 'input/**/*.json', '*.md') instead of "
                "recursive ListDir or Bash find. Returns workspace-relative paths, sorted, capped "
                "(large result sets are truncated). For searching file CONTENT use Grep; for a single "
                "directory's structure use ListDir."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern, e.g. '**/*.csv', 'input/**/*.json', '*.md'. Matches against workspace-relative paths."},
                    "path": {"type": "string", "description": "Workspace-relative base directory to search under. Use '/' for root (default)."},
                },
                "required": ["pattern"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="Grep",
            description=(
                "Search file CONTENT by regex under a workspace directory (paths are workspace-relative). "
                "To find files by name/path use Glob instead. Bounded for safety: per-file size limit, "
                "line-length and per-match timeout, file-count and overall wall-clock caps — results may "
                "come back with truncated/timed_out/skipped_large flags. If so, narrow `path` (or pre-filter "
                "with Glob), or use Bash for very large files."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative directory; '/' means workspace root."},
                    "pattern": {"type": "string", "description": "Regex pattern (content match)."},
                    "recursive": {"type": "boolean", "description": "Whether to search recursively."},
                },
                "required": ["pattern"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="GenerateImage",
            description=(
                "图像生成与编辑（wan2.7-image）：文生图、多图参考编辑、组图输出。"
                "**输出路径硬性要求**：path/paths 必须是 workspace 根相对路径，且以 lab/diagrams/ 开头、.png 结尾；"
                "禁止 products/reports/、禁止 ../../lab/diagrams/（那是报告内引用路径，不是工具参数）。"
                "文生插图：prompt + path（单张，如 lab/diagrams/foo.png）。"
                "编辑：images + prompt + path。多张：n>1 或 enable_sequential=true 时用 paths[]。"
                "size：wan2.7-image 仅支持 1K/2K（默认 2K）或自定义宽*高（单边 768–2048）；不支持 4K。"
                "横版信息图可用 2688*1536（16:9）。精确结构图优先 Mermaid；生成后用 AnalyzeImage 验收。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": (
                            "图像描述或编辑指令，≤5000 字符。若提供 images，请写成局部编辑指令："
                            "说明要改什么、保留什么，避免把参考图重新描述成一张新图。"
                        ),
                    },
                    "path": {
                        "type": "string",
                        "description": (
                            "单张输出（n=1 且非组图时必填）：workspace 根相对路径，必须以 lab/diagrams/ 开头、"
                            ".png 结尾（例 lab/diagrams/weiqiao-alumina_pfd.png）。"
                            "禁止 products/reports/ 或与报告同目录；报告内引用用 ../../lab/diagrams/...。"
                        ),
                    },
                    "paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "多张输出时每张的目标路径；每项须 lab/diagrams/*.png（workspace 根相对，"
                            "禁止 products/reports/ 或 ../../ 前缀），长度与 n 或实际返回张数一致。"
                        ),
                    },
                    "images": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "可选，0-9 张输入图 workspace 相对路径，用于编辑/参考；顺序对应 prompt 中的图1/图2。"
                            "提供 images 时工具会按“保留原图，只做指定修改”的编辑模式调用。"
                        ),
                    },
                    "size": {
                        "type": "string",
                        "description": (
                            "可选，默认 2K。wan2.7-image 预设仅 1K 或 2K（不支持 4K）。"
                            "自定义格式为 宽*高（星号连接），单边≥768，总像素 768²–2048²，宽高比 1:8–8:1。"
                            "横版海报/信息图推荐 2688*1536（16:9）；竖版 1536*2688（9:16）。"
                        ),
                    },
                    "n": {
                        "type": "integer",
                        "description": "生成张数。非组图 1-4（默认 1）；组图模式 1-12。",
                    },
                    "enable_sequential": {
                        "type": "boolean",
                        "description": "组图模式（多张叙事连贯图）。默认 false。",
                    },
                    "thinking_mode": {
                        "type": "boolean",
                        "description": "文生图思考模式（无输入图且非组图时），提升质量但更慢。默认 true。",
                    },
                    "watermark": {
                        "type": "boolean",
                        "description": "是否添加「AI生成」水印。默认 false。",
                    },
                    "seed": {"type": "integer", "description": "可选，随机种子 [0,2147483647]。"},
                },
                "required": ["prompt"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="AnalyzeImage",
            description=(
                "Vision/OCR for workspace images (path + required task-specific prompt). "
                "Use for screenshots, charts, diagrams, scanned PDF pages, and post-render QA of "
                "lab/diagrams/ (GenerateImage or matplotlib). Auto-resizes if over API limits. "
                'Do not use vague prompts (e.g. "describe this image").'
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Workspace-relative image path; never a host absolute path."},
                    "prompt": {
                        "type": "string",
                        "description": (
                            "Required. Concrete task—never empty or generic. Chart QA (incl. CJK): "
                            "transcribe title/axes/legend; flag □, garbled, or missing glyphs; include "
                            'expected label strings when known. E.g. "Chart QA: … expected title: …" '
                            'or "OCR to markdown" or "Extract error text from screenshot".'
                        ),
                    },
                },
                "required": ["path", "prompt"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="WebSearch",
            description=(
                "通过带联网搜索的 LLM 检索实时网络信息，为行业分析、业务调研、工业机理建模等专业"
                "场景补充模型自身知识之外的外部资料——例如行业最新动态与趋势、政策法规、市场与竞品"
                "数据、技术标准/规范、工艺与机理资料、企业及产品信息等。适用于超出训练截止日期或训练"
                "语料未覆盖的事实性问题。返回 content（带 [ref_N] 角标的概要）与 sources（结构化来源"
                "列表：标题+URL+站点），请基于 sources 自行核对与引用，不要把 content 当作定论。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "自然语言检索问题，建议聚焦专业信息（行业动态、政策标准、市场/竞品数据、技术与机理资料等）。中文检索最稳定。"},
                    "forced_search": {"type": "boolean", "description": "即使模型认为无需联网也强制搜索。默认 true。"},
                    "search_strategy": {"type": "string", "enum": ["turbo", "max"], "description": "turbo = 快速（默认，适合一般查询）；max = 多源交叉验证、更全面，适合行业研究/报告类深度调研，但更慢。"},
                    "freshness": {"type": "integer", "enum": [7, 30, 180, 365], "description": "仅检索最近 N 天的内容，适合追踪近期行业/政策动态。仅在 search_strategy=turbo 时生效。"},
                },
                "required": ["query"],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="CreatePlan",
            description=(
                "创建复杂任务或 Skill SOP 的执行计划；UseSkill 返回 plan_trigger 时应优先调用本工具。"
                "创建新计划或进行大规模重规划（Re-plan）。调用此工具会重置计划确认状态，触发人工审批。"
                "重规划时请在 steps 中包含已标记为 done 的步骤以继承进度。\n"
                "计划质量要求（务必满足）：步骤须 **细粒度且原子**（一步=一个可独立执行、可独立验收的动作）、"
                "**可执行**（对应明确的工具动作与产出，写清做什么/用什么输入/产出到哪；禁止『分析一下』『研究研究』这类空话）、"
                "**可验收**（每步必须给出 done_criteria，以物理证据判定完成）、**逻辑有序**（按真实依赖排序，前一步产物是后一步输入）。\n"
                "**反粗粒度（常见失败）**：禁止把整项任务压成 2–3 个笼统步骤（如『分析数据并生成报告』『完成建模』）。"
                "Skill SOP 含多个 workflow 时，尽量按 workflow 逐条映射为独立步骤，不要合并为『执行 SOP』。"
                "复杂/Skill 任务通常 5–12 步；简单任务 3–5 步。宁可多拆 1–2 步，也不要把探索、处理、验证塞进同一步。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "计划标题：一句话概括任务目标与交付物。"},
                    "brief": {
                        "type": "string",
                        "description": (
                            "计划摘要（Markdown 短文档，≥280字，给用户确认前阅读）。至少 2 个任务相关的 ## 小节、"
                            "段间空行、专业克制语气；自然讲清任务、理由（若需多步）、主要交付路径。"
                            "禁止问卷式标题（要解决什么/为什么这样做/与下方步骤）、禁止一段话堆砌、"
                            "禁止第N步清单、禁止官话套话；执行细节放 steps，非 FinishPlan 的 summary。"
                        ),
                    },
                    "replan_reason": {"type": "string", "description": "重规划原因（仅在覆盖现有计划时提供）"},
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string", "description": "步骤标题：单一动宾短语，只描述这一步的一个动作（如『采样 input/raw/foo.csv 前 20 行写入 lab/data/sample.csv』）。禁止『分析并生成报告』这类多动作合并标题。"},
                                "status": {
                                    "type": "string",
                                    "enum": ["pending", "running", "done"],
                                    "description": "步骤状态（可选，默认为 pending；继承进度时可设为 done）",
                                },
                                "description": {"type": "string", "description": "步骤描述（推荐）：要做什么、用哪些工具/输入、依赖哪一步的产物。"},
                                "done_criteria": {"type": "string", "description": "完成标准（每步必填）：以可验证的物理证据表述（如『lab/extracted/entities.json 存在且含 entity_id/name 字段』『Bash 退出码 0 且 stdout 含 N 行』），禁止『已完成』『分析好了』。"},
                                "artifacts": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "预计产物路径列表（涉及产出的步骤应列出，如 lab/extracted/entities.json）。",
                                },
                            },
                            "required": ["title"],
                        },
                        "description": "计划步骤列表，按执行依赖顺序排列。偏细不偏粗：一步只做一件事；复杂任务宁可 8–12 步，也不要 3 步概括全流程。",
                    },
                },
                "required": ["title", "brief", "steps"],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="UpdatePlan",
            description="运营性更新：标记进度或精化当前步骤细节。禁止用于重构计划结构。",
            parameters={
                "type": "object",
                "properties": {
                    "plan_id": {"type": "string", "description": "计划 ID（可选）"},
                    "step_id": {"type": "string", "description": "要更新的步骤 ID（可选）"},
                    "current_step_index": {"type": "integer", "description": "要定位的步骤索引（可选；仅在无法获取 step_id 时使用）"},
                    "status": {
                        "type": "string",
                        "enum": ["pending", "running", "done"],
                        "description": "步骤状态（可选）。若计划未确认且你想立即开始，请传 confirm=true。",
                    },
                    "done_criteria": {"type": "string", "description": "精化步骤的完成标准（可选）：以可验证的物理证据表述（如『文件 X 存在且含字段 a/b/c』『命令退出码 0 且输出 >=N 行』），而非『已完成』这类主观判断。"},
                    "artifacts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "精化步骤的预计产物列表（可选）",
                    },
                    "brief": {
                        "type": "string",
                        "description": (
                            "更新计划摘要（可选，Markdown）：质量要求同 CreatePlan.brief（≥280字、"
                            "≥2 个 ## 小节、段间空行、专业文档形态）。用户要求修改计划概述时使用。"
                        ),
                    },
                    "confirm": {"type": "boolean", "description": "确认开始执行（可选；仅在计划尚未确认时使用）"},
                    "advance": {
                        "type": "boolean",
                        "description": "原子推进（可选）：将当前步标记为 done，并推进到下一步（标记为 running）。",
                    },
                    "add_step": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string", "description": "新步骤标题：用动宾短语描述具体动作，不要含糊。"},
                            "description": {"type": "string", "description": "新步骤描述（推荐）：要做什么、用哪些工具/输入、依赖哪一步的产物。"},
                            "done_criteria": {"type": "string", "description": "完成标准（强烈建议填写）：以可验证的物理证据表述（如『文件 X 存在且含字段 a/b/c』『命令退出码 0 且输出 >=N 行』），而非『已完成』这类主观判断。"},
                            "artifacts": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "预计产物路径列表（涉及产出的步骤应列出，如 lab/extracted/entities.json）。",
                            },
                        },
                        "description": "追加一个新步骤（可选）",
                    },
                },
                "required": [],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="CheckPlan",
            description="读取当前 active plan 的完整状态（steps/status/current_step_index/confirmed_at 等）。默认读取当前 run 的 active plan；可选传 plan_id 校验一致性。",
            parameters={
                "type": "object",
                "properties": {
                    "plan_id": {"type": "string", "description": "计划 ID（可选；提供时会校验与当前 active plan 一致）"},
                },
                "required": [],
            },
            parallel_safe=True,
        ),
        _tool_schema(
            name="FinishPlan",
            description="结束并卸载当前计划（默认完成；也可取消）。",
            parameters={
                "type": "object",
                "properties": {
                    "plan_id": {"type": "string", "description": "计划 ID（可选；缺省则完成当前 active plan）"},
                    "summary": {"type": "string", "description": "任务完成总结（可选）"},
                    "cancel": {"type": "boolean", "description": "是否取消计划（可选；true 时将 status 置为 cancelled，并卸载该 plan）"},
                },
                "required": [],
            },
            parallel_safe=False,
        ),
        _tool_schema(
            name="TriggerWorkflow",
            description=(
                "将 Workflow Package 提交到 LaunchPad 执行，同步等待完成后返回结果。"
                "要求 workflow_dir 下存在 workflow.yaml（含 tasks: 字段）。"
                "workflow.yaml 中每个 task 的 script: 可以是短文件名（如 extract.py，对应 workflow_dir/scripts/extract.py）"
                "或相对 workspace 根目录的路径（如 lab/scripts/extract.py）。"
                "若 workflow 需要 reference 文件，通过 reference_dir 指定其所在目录，无需手动复制文件。"
                "执行完成返回 {status, tasks, outputs}；执行失败返回 {status: FAILED, error}。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "workflow_dir": {
                        "type": "string",
                        "description": "Workflow Package 目录路径（相对 workspace 根目录），如 'lab/workflows/mes_casting'。必须包含 workflow.yaml。",
                    },
                    "inputs": {
                        "type": "object",
                        "description": (
                            "各 task 的运行时输入，格式为 {task_name: {input_key: value}}。"
                            "如 {\"extract\": {\"input_file\": \"input/raw/data.csv\"}}。"
                            "仅需为入口 task（无上游依赖）提供；中间 task 的输入由上游输出自动衔接。"
                        ),
                    },
                    "reference_dir": {
                        "type": "string",
                        "description": (
                            "reference 文件目录路径（相对 workspace 根目录，可选）。"
                            "如 'lab/knowledge/reference'。该目录下所有文件会自动打入 package，"
                            "脚本内通过 package://scripts/reference/xxx 引用。"
                            "未指定时，使用 workflow_dir/scripts/reference/（若存在）。"
                        ),
                    },
                },
                "required": ["workflow_dir"],
            },
            parallel_safe=False,
        ),
    ]


def assert_system_tools_have_parallel_metadata() -> None:
    """Invariant: every tool schema exposes x_parallel_safe for runner batching."""
    for t in system_tools():
        fn = t.get("function") if isinstance(t, dict) else None
        if not isinstance(fn, dict) or "x_parallel_safe" not in fn:
            name = fn.get("name") if isinstance(fn, dict) else None
            raise AssertionError(f"tool missing x_parallel_safe: {name!r}")

