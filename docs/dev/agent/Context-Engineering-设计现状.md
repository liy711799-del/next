# Context Engineering 设计现状文档

> **文档版本**: v1.0  
> **调研日期**: 2025-01-XX  
> **代码版本**: Phase 3 (DB-first, filesystem-aware)

## 目录

1. [概述](#概述)
2. [用户输入流程](#用户输入流程)
3. [系统自动注入机制](#系统自动注入机制)
4. [渐进式加载机制](#渐进式加载机制)
5. [Context 组装流程](#context-组装流程)
6. [送达 LLM Client 的最终内容](#送达-llm-client-的最终内容)
7. [Compact 机制详解](#compact-机制详解)
8. [关键配置参数](#关键配置参数)
9. [数据流图](#数据流图)

---

## 概述

ATOMS 的 Context Engineering 机制采用 **Phase 3 架构**（DB-first, filesystem-aware），核心设计原则：

- **单一事实源（Single Source of Truth）**：所有状态存储在 DB 中，文件系统作为补充
- **Append-only 历史**：消息历史只增不减，通过 marker 机制实现"虚拟截断"
- **Tool-block 原子性**：工具调用序列（tool_calls + tool_result）必须作为整体保留或丢弃
- **渐进式加载**：通过 compact marker 实现历史消息的"虚拟截断"，避免每次都加载全部历史

### 层级关系说明

**重要澄清**：层级关系如下，**不是**"每个对话是一个 run"：

```
Project (项目/工作空间)
  └─ Run (运行实例)
      └─ Thread (对话线程) ← 目前 1:1 对应 Run，但设计上可扩展为 1:N
          └─ Messages (消息历史)
```

**具体说明**：

1. **Project**：项目/工作空间级别
   - 每个项目有独立的数据库：`${ATOMS_DATA_ROOT}/projects/{project_id}/project.db`
   - 包含项目级别的配置和文件系统工作空间
   - **可以理解为"Session"**（用户的一个工作会话）

2. **Run**：运行实例级别
   - 每个 run 属于一个 project
   - 包含运行级别的状态：
     - `current_step`: Active Plan（JSON）
     - `llm_profile_id`: 使用的 LLM 配置
     - `status`: 运行状态（idle/running/finished）
     - `last_event_seq`: 事件序列号（用于 SSE 重放）
   - **一个 run 可以包含多轮对话**（多次用户输入和助手回复）

3. **Thread**：对话线程级别
   - 每个 thread 属于一个 run
   - **目前实现**：每个 run 创建时自动创建一个默认 thread（`thread_id = f"thr_{run_id}"`）
   - **设计意图**：未来可以支持一个 run 有多个 thread（例如：主对话 + 后台任务对话）
   - 所有消息（messages）存储在 thread 级别

4. **Messages**：消息历史
   - 存储在 thread 下
   - 包含用户输入、助手回复、工具调用、工具结果等

**当前实际使用**：
- 用户创建一个 Project（可以理解为开始一个 Session）
- 在 Project 下创建多个 Run（不同的任务/实验）
- 每个 Run 有一个默认 Thread（1:1 关系）
- 在同一个 Run 中可以进行多轮对话（多次调用 `/input` API）

**示例**：
```
Project: "数据分析项目"
  ├─ Run: "数据清洗任务" (run_001)
  │   └─ Thread: thr_run_001
│       ├─ Message: user: "帮我清洗数据"
│       ├─ Message: assistant: "好的，我来..."
│       ├─ Message: user: "再帮我做个分析"
│       └─ Message: assistant: "分析如下..."
  │
  └─ Run: "模型训练任务" (run_002)
      └─ Thread: thr_run_002
          └─ Message: user: "训练一个模型"
```

---

## 用户输入流程

### 1. 输入入口

用户输入通过 REST API 进入系统：

```
POST /api/projects/{project_id}/runs/{run_id}/input
Body: { "text": "用户输入文本" }
```

**代码位置**: `backend/app/main.py:266-300`

### 2. 持久化时机

**关键设计**：用户消息在调用 `assemble_context` **之前**就已经持久化到 DB。

```python
# main.py:283
rec = db_store.append_message(
    project_id=project_id,
    thread_id=thread_id,
    role="user",
    type="text",
    content_text=text
)
user_message_id = str(rec.get("id") or f"msg_{uuid.uuid4().hex[:16]}")

# 然后才调用 runner
run_chat_turn(
    project_id=project_id,
    run_id=run_id,
    thread_id=thread_id,
    user_message_id=user_message_id,
    user_text=text,
    ...
)
```

**原因**：确保 `assemble_context` 中的 `list_messages_effective` 能够包含最新的用户输入。

### 3. 存储结构

用户消息存储在 `messages` 表中：

- `role`: `"user"`
- `type`: `"text"`
- `content_text`: 用户输入的原始文本
- `thread_id`: 关联的 thread ID（每个 run 有一个默认 thread）

---

## 系统自动注入机制

系统会在每轮对话中自动注入以下内容到 system prompt：

### 1. 基础 System Prompt

**来源**: `backend/app/context/prompts.py:get_system_prompt()`

**组装机制** (`prompt_assembler.py` + `prompt_modules.py`):
- 使用 **模块化组装架构**：`PromptAssembler` 通过 `PromptModule` 接口组合多个模块
- 核心模块列表（按顺序）：
  1. `CoreIdentityModule` - 核心身份与原则
  2. `EnvironmentModule` - 环境信息（动态生成：当前时间、操作系统）
  3. `ExecutionParadigmModule` - 事实源与执行范式
  4. `PlanProtocolModule` - Plan 执行算法
  5. `ToolProtocolModule` - 工具使用守则
  6. `CodingStandardsModule` - 代码交付标准
  7. `PythonExecutionProtocolModule` - Python 执行守则

**内容结构**：
1. **核心身份与原则** (CORE_IDENTITY)
   - ATOMS 智能全要素建模专家身份
   - 第一性原理、奥卡姆剃刀、长期主义等原则
   - 中文优先的沟通风格
   - **行动导向**：授权期静默、极简意图、节点总结

2. **环境信息** (EnvironmentModule)
   - **动态生成**：每次调用时实时获取当前时间和操作系统信息
   - 当前时间：`datetime.now().strftime("%Y-%m-%d %H:%M:%S")`
   - 操作系统：`platform.system() platform.release() platform.machine()`
   - 工作目录提示：使用相对路径
   - **引用说明**：`@` 符号仅为前端 UI 装饰器，工具调用时必须剥离

3. **事实源与执行范式** (EXECUTION_PARADIGM)
   - Plan 事实源：`run.current_step`（每个 run 最多只有 1 个 active plan）
   - 上下文事实源：`messages`（当对话过长时系统会自动 Compact）
   - **单主循环 (Single-Turn Execution)**：一轮对话应尽可能通过多个 `tool_calls` 推进任务
   - **执行完整性**：连贯执行模式的标准序列：确认位置 (CheckPlan) -> 宣告启动 (UpdatePlan:running) -> 连贯执行 (Tools) -> 验证并宣告完成 (UpdatePlan:done)

4. **Plan 执行算法** (PLAN_PROTOCOL)
   - **计划即共识地图**：单一真理原则、推进优先、意图显式化、状态感知、状态晋升
   - **授权、确认与连贯执行**：授权归属、引导确认、连贯执行、证据驱动
   - **执行禁令**：三不原则（不查不改、不测不进、不空不终）、禁止跳步
   - **技能引用协议**：静态知识锁、记忆检索优先、手册优先
   - **进度同步**：仅在节点同步

5. **工具使用守则** (TOOL_PROTOCOL)
   - **搜索三部曲**：`ListDir`(查结构) -> `Grep`(定位置) -> `ReadFile`(读内容)
   - **数据源头**：原始数据在 `input/raw` 目录下，禁止写入或更改
   - **写入路径约束**：允许写入 `lab/`, `products/`, `archive/`, `atoms/`，以及根目录的 `ATOMS.md`
   - **修改策略**：
     1. **优先 SearchReplace(diff)**：使用 unified diff hunks，系统优先复用 `git apply`，失败时降级到内置模糊匹配
     2. **降级 WriteFile**：若 `SearchReplace` 连续失败 2 次以上，降级为 `WriteFile`
   - **探索退出条件**：连续 2 次工具调用无进展或 2 步返回 content 为空，必须停止
   - **大文件采样**：优先使用 `limit/offset` 读取表头和样本行
   - **严禁复读**：禁止对同一 Thread 内未发生变更的静态参考文件进行重复读取
   - **修改前必读**：修改文件（SearchReplace）前必须先 ReadFile 获取最新内容
   - **按需读取 (Lazy Loading)**：对于参考类文件，一旦读取过且未发生变更，禁止在同一 session 内重复调用读取工具

6. **代码交付标准** (CODING_STANDARDS)
   - **完整性**：禁止生成 `// ... rest of code` 这种省略号（diff 除外）
   - **依赖管理**：引入新依赖时，必须检查并同步 `pyproject.toml` 或 `uv.lock`
   - **安全性**：不输出硬编码密钥，危险操作必须显式确认
   - **质量**：修改后主动运行 linter，若引入错误必须自动修复（最多 3 次）

7. **Python 执行守则** (PYTHON_EXECUTION_PROTOCOL)
   - **统一使用项目环境**：系统通过项目根目录的虚拟环境运行
   - **执行脚本 (首选)**：`python solutions/xxx.py`，对于复杂逻辑必须先用 `WriteFile` 写入脚本再执行
   - **简短测试**：`python -c "..."` 仅用于单行无嵌套或极简逻辑，内部 Python 字符串优先使用单引号
   - **原始路径协议**：引用文件路径时，必须直接使用原始字符，严禁使用 Unicode 转义
   - **常用依赖已预装**：`pandas`, `numpy`, `matplotlib`, `seaborn`, `openpyxl`, `python-docx`, `PyYAML`, `chardet` 以及所有标准库
   - **禁止包管理操作**：严禁执行 `pip install` 或 `uv` 相关包管理命令

**注意**：`OPERATIONAL_PHASES` 已在 Phase 3.1 废弃，改为动态 Skill 加载机制（详见 `Skills-System-Architecture.md`）

### 2. 项目宪法 (ATOMS.md)

**来源**: 支持多个路径，按优先级查找：
1. `workspace/{project_id}/ATOMS.md` (新路径，推荐)
2. `workspace/{project_id}/atoms/atoms.md` (迁移后的路径)
3. `workspace/{project_id}/.atoms/atoms.md` (旧路径，向后兼容)

**加载逻辑** (`assembler.py:34-53`):
```python
atoms_md = ""
atoms_source = None
try:
    root = workspace_root(project_id)
    p_new = root / "ATOMS.md"
    p_legacy = root / "atoms" / "atoms.md"
    p_legacy_dot = root / ".atoms" / "atoms.md"
    
    if p_new.exists():
        atoms_md = p_new.read_text(encoding="utf-8")
        atoms_source = "ATOMS.md"
    elif p_legacy.exists():
        atoms_md = p_legacy.read_text(encoding="utf-8")
        atoms_source = "atoms/atoms.md"
    elif p_legacy_dot.exists():
        atoms_md = p_legacy_dot.read_text(encoding="utf-8")
        atoms_source = ".atoms/atoms.md"
except Exception:
    atoms_md = ""
```

**注入位置**: 如果存在，只注入锚点引用，不注入完整内容（Phase 2 设计）：
```python
if atoms_md.strip():
    # Phase 2: Natural language anchor instead of full content
    anchor = "【项目宪法在 ATOMS.md。如需规则细节，请 ReadFile('ATOMS.md')。】"
    sys_content = sys_content + "\n\n" + anchor + "\n"
```

**设计意图**：避免完整内容占用过多 token，模型需要时主动调用 `ReadFile('ATOMS.md')` 读取。

### 3. Active Plan Summary

**来源**: `runs.current_step` (JSON 字符串)

**提取逻辑** (`assembler.py:121-144`):
```python
run_rec = db_store.get_run(project_id=project_id, run_id=run_id)
current_step_json = run_rec.get("current_step")
if isinstance(current_step_json, str) and current_step_json.strip():
    plan_data = json.loads(current_step_json)
    if isinstance(plan_data, dict) and plan_data.get("status") == "active":
        plan_id = plan_data.get("plan_id")
        plan_title = plan_data.get("title") or "未命名计划"
        plan_status = plan_data.get("status")
        steps = plan_data.get("steps") or []
        curr_idx = plan_data.get("current_step_index", 0)
        
        curr_step_title = "未知步骤"
        if 0 <= curr_idx < len(steps):
            curr_step_title = steps[curr_idx].get("title") or "无标题步骤"
        
        state += f"【运行态-活跃计划】\n"
        state += f"- Plan ID: {plan_id}\n"
        state += f"- Title: {plan_title} ({plan_status})\n"
        state += f"- Progress: Step {curr_idx + 1}/{len(steps)}: {curr_step_title}\n"
        state += f"【指令引导】检测到活跃计划。请优先使用 CheckPlan(plan_id='{plan_id}') 确认状态或 UpdatePlan(plan_id='{plan_id}', ...) 推进进度。除非用户明确要求放弃当前计划或重新开始，否则不要调用 CreatePlan。\n\n"
```

**注入格式** (详细版，包含进度信息):
```
【运行态-活跃计划】
- Plan ID: {plan_id}
- Title: {plan_title} ({plan_status})
- Progress: Step {curr_idx + 1}/{len(steps)}: {curr_step_title}
【指令引导】检测到活跃计划。请优先使用 CheckPlan(plan_id='{plan_id}') 确认状态或 UpdatePlan(plan_id='{plan_id}', ...) 推进进度。除非用户明确要求放弃当前计划或重新开始，否则不要调用 CreatePlan。
```

**设计意图**：
- 注入最小但足够的信息：Plan ID、标题、当前步骤进度
- 明确指令引导：优先使用 `CheckPlan` 确认状态，或 `UpdatePlan` 推进进度
- 防止误操作：除非用户明确要求，否则不要调用 `CreatePlan`
- 避免完整 plan 占用过多 token，模型需要完整信息时调用 `CheckPlan`

### 4. Conversation Summary

**来源**: 最新的 `conversation_summary` 类型消息

**加载逻辑** (`assembler.py:191-201`):
```python
summ = db_store.get_latest_conversation_summary(project_id=project_id, thread_id=thread_id)
raw = (summ or {}).get("content_text")
if isinstance(raw, str) and raw.strip():
    obj = json.loads(raw)
    if isinstance(obj, dict) and isinstance(obj.get("narrative"), str):
        narrative = str(obj.get("narrative")).strip()
        state = state + "【Conversation Summary（append-only）】\n" + narrative + "\n"
```

**内容结构** (v5.2 格式):
- `narrative`: Markdown 格式的叙述性总结
  - `### IntentInvariant`: 用户意图不变式
  - `### CurrentState`: 当前状态（ActivePlan）
  - `### Pointers`: 指针（Plan ID、证据路径等）
  - `### NextAction`: 下一步行动建议
- `user_intent_invariant`: 用户意图不变式（纯文本）
- `evidence_paths`: 关键文件路径列表
- `plan_pointer`: Plan 指针（指向 active plan）
- `important_refs`: 重要引用列表

**设计意图**：当历史对话被 compact 后，通过 summary 保留关键信息。

---

## 渐进式加载机制

### 1. Effective History 概念

**核心函数**: `db_store.list_messages_effective()`

**设计目标**:
- 支持 marker-aware 截断：如果存在 compact marker，只加载 marker 之后的消息
- 保证 tool-block 原子性：tool_calls + tool_result 必须整体保留或丢弃
- 过滤非历史类型：排除 `thinking`、`tool_trace`、`conversation_summary`、`context_compact_marker`

### 2. Superseded 消息过滤

**用途**：支持 retry 机制，当用户重新生成回复时，旧回复被标记为 superseded

**实现** (`store.py:537, 549`):
```sql
AND NOT (role = 'assistant' AND type = 'text' AND superseded_by IS NOT NULL AND superseded_by != '')
```

**效果**：
- 被 superseded 的 assistant 文本消息不会出现在 effective history 中
- 但 tool_calls 和 tool_result 消息不受影响（因为它们不是文本回复）
- 保证历史的一致性：只显示最新的 assistant 回复

### 3. Marker-Aware 截断

**Marker 结构** (`runtime.py:1132-1148`):
```json
{
  "cutoff_created_at": "2025-01-XX...",
  "cutoff_message_id": "msg_xxx",
  "kept_turns": 12,
  "kept_msgs": 45,
  "kept_chars": 80000,
  "dropped_msgs": 200,
  "dropped_chars_est": 100000,
  "params_snapshot": {...},
  "summary_message_id": "msg_yyy",
  "created_at": "2025-01-XX..."
}
```

**查询逻辑** (`store.py:531-542`):
```sql
SELECT ... FROM messages
WHERE thread_id = ? AND created_at > ?  -- 严格大于 cutoff_created_at
  AND NOT (role = 'assistant' AND type = 'text' AND superseded_by IS NOT NULL)
ORDER BY created_at DESC
LIMIT ?
```

**关键设计**：
- 使用 `created_at > cutoff_created_at`（严格大于），确保 cutoff 点之后的消息被包含
- 排除被 superseded 的 assistant 消息（retry 机制）

### 4. Tool-Block 原子性

**问题**：如果 limit 截断发生在 tool_calls 和 tool_result 之间，会导致：
- LLM 看到不完整的工具调用序列
- OpenAI API 返回 400 错误（违反 tool message 约束）

**解决方案** (`store.py:568-621`):
1. **分段构建**：将消息序列分解为"原子段"（tool blocks 或单条消息）
2. **整体保留/丢弃**：从后往前取段，直到达到 limit
3. **原子性优先**：即使单个 tool block 超过 limit，也要整体保留

**算法流程**:
```
1. 扫描消息序列，识别 tool_calls 消息
2. 对于每个 tool_calls，检查后续是否有匹配的 tool_result 消息
3. 如果完整，将 tool_calls + tool_result* 作为一个 segment
4. 如果不完整（被截断），丢弃整个 block
5. 从后往前取 segments，直到达到 limit
```

### 5. 历史消息过滤

**过滤规则** (`assembler.py:47-81`):
- 跳过 `type == "thinking"` 的消息（内部思考过程）
- 跳过 `type == "tool_trace"` 的消息（工具执行跟踪，用于 UI hydration）
- 处理 `type == "tool_calls"` 的消息：转换为 OpenAI 格式
- 处理 `type == "tool_result"` 的消息：转换为 `role="tool"` 格式
- 只保留 `type == "text"` 且 `role in ("user", "assistant")` 的对话消息

### 6. 用户输入兜底机制

**问题**：如果 effective history 因为 cutoff 错过了最新的用户输入怎么办？

**解决方案** (`assembler.py:83-96`):
```python
# 检查最近 12 条消息中是否有完全匹配的 user_text
tail_has_exact = False
for m in reversed(history_msgs[-12:]):
    if m.get("role") == "user" and str(m.get("content") or "").strip() == ut:
        tail_has_exact = True
        break
if not tail_has_exact:
    history_msgs.append({"role": "user", "content": ut})
```

**设计意图**：确保 LLM 一定能看到用户的最新输入，即使因为 marker 截断或并发问题导致遗漏。

---

## Context 组装流程

### 1. 调用入口

**位置**: `runner.py:79`

```python
assembled = assemble_context(
    project_id=project_id,
    run_id=run_id,
    user_text=user_text,
    thread_id=thread_id
)
```

### 2. 组装步骤

**完整流程** (`assembler.py:18-286`):

1. **加载项目宪法** (L1)
   ```python
   atoms_md = read_file(workspace_root(project_id) / ".atoms" / "atoms.md")
   ```

2. **加载有效历史**
   ```python
   rows = db_store.list_messages_effective(
       project_id=project_id,
       thread_id=thread_id,
       limit=settings.context_history_limit  # 默认 50
   )
   ```

3. **转换消息格式** (`assembler.py:59-101`)
   - **过滤非历史类型**：跳过 `type == "thinking"` 和 `type == "tool_trace"` 的消息
   - **处理 tool_calls 消息** (`type == "tool_calls"`, `role == "assistant"`):
     - 支持新格式：`{"content": "...", "tool_calls": [...]}`
     - 支持旧格式：`[...]` (legacy)
     - 转换为 OpenAI 格式：`{"role": "assistant", "content": "...", "tool_calls": [...]}`
   - **处理 tool_result 消息** (`type == "tool_result"`, `role == "tool"`):
     - 从 `content_ref` 获取 `tool_call_id`
     - 转换为 OpenAI 格式：`{"role": "tool", "tool_call_id": "...", "content": "..."}`
   - **处理对话消息** (`type == "text"`, `role in ("user", "assistant")`):
     - 转换为 OpenAI 格式：`{"role": role, "content": content}`
     - 跳过空内容的消息

4. **提取运行状态**
   - Active Plan Summary（从 `runs.current_step`）
   - Conversation Summary（从最新 `conversation_summary` 消息）

5. **构建 Context 组装**（如果触发条件满足）

6. **拼接 System Prompt** (`assembler.py:222-231`)
   ```python
   sys_content = get_system_prompt()  # 通过 PromptAssembler 组装基础模块
   atoms_anchor_injected = False
   if atoms_md.strip():
       # Phase 2: Natural language anchor instead of full content
       anchor = "【项目宪法在 ATOMS.md。如需规则细节，请 ReadFile('ATOMS.md')。】"
       sys_content = sys_content + "\n\n" + anchor + "\n"
       atoms_anchor_injected = True
   
   if state:
       sys_content = sys_content + "\n\n" + state.strip() + "\n"
   ```
   
   **拼接顺序**：
   1. 基础 System Prompt（通过 `PromptAssembler` 组装的所有模块）
   2. 项目宪法锚点（如果存在 `ATOMS.md`）
   3. 运行态信息（Active Plan + Conversation Summary）

7. **构建消息列表** (`assembler.py:233-236`)
   ```python
   sys_msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_content}]
   # IMPORTANT: caller already persisted current user message into DB before invoking the runner.
   # Do NOT append user_text again here, otherwise the LLM will see duplicate user turns.
   messages = sys_msgs + history2_sanitized
   ```
   
   **关键设计**：
   - 调用者（`runner.py`）在调用 `assemble_context` **之前**已经将用户消息持久化到 DB
   - 因此 `assemble_context` **不再**追加 `user_text`，避免重复
   - `history2_sanitized` 已经包含了最新的用户消息（通过 `list_messages_effective` 获取）

8. **Tool Sequence 清理** (`_sanitize_tool_sequences`)
   
   **目的**：确保 OpenAI API 的 tool message 约束得到满足
   - `role=tool` 必须紧跟在包含对应 `tool_call_id` 的 `assistant` 消息之后
   - `assistant` 消息的 `tool_calls` 必须立即跟随对应的 `tool` 消息
   
   **算法实现** (`assembler.py:158-218`):
   ```python
   def _sanitize_tool_sequences(msgs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
       out: list[dict[str, Any]] = []
       dropped = {"orphan_tool": 0, "orphan_tool_calls": 0, "dropped_tool_after_calls": 0}
       i = 0
       while i < len(msgs):
           m = msgs[i]
           # 情况1: assistant 消息包含 tool_calls
           if m.get("role") == "assistant" and isinstance(m.get("tool_calls"), list) and m.get("tool_calls"):
               tc_ids = [x.get("id") for x in m["tool_calls"] if isinstance(x, dict) and x.get("id")]
               k = len(tc_ids)
               ok = True
               if k == 0:
                   ok = False
               else:
                   # 检查后续是否有完整的 tool 消息序列
                   for j in range(k):
                       idx = i + 1 + j
                       if idx >= len(msgs):
                           ok = False
                           break
                       tm = msgs[idx]
                       if tm.get("role") != "tool":
                           ok = False
                           break
                       if tm.get("tool_call_id") != tc_ids[j]:
                           ok = False
                           break
               if not ok:
                   # 不完整的 tool_calls block，丢弃整个 block
                   dropped["orphan_tool_calls"] += 1
                   # 同时丢弃后续的 orphaned tool 消息
                   j = i + 1
                   while j < len(msgs) and msgs[j].get("role") == "tool":
                       dropped["dropped_tool_after_calls"] += 1
                       j += 1
                   i = j
                   continue
               # 完整的 block，整体保留
               out.append(m)
               for j in range(k):
                   out.append(msgs[i + 1 + j])
               i = i + 1 + k
               continue
           
           # 情况2: tool 消息没有前置的 assistant tool_calls
           if m.get("role") == "tool":
               prev = out[-1] if out else None
               ok = False
               if isinstance(prev, dict) and prev.get("role") == "assistant" and isinstance(prev.get("tool_calls"), list):
                   ids = [x.get("id") for x in prev.get("tool_calls") if isinstance(x, dict)]
                   ok = m.get("tool_call_id") in ids
               if not ok:
                   # orphaned tool 消息，丢弃
                   dropped["orphan_tool"] += 1
                   i += 1
                   continue
           out.append(m)
           i += 1
       return out, dropped
   ```
   
   **清理规则**:
   - **情况1**：如果 `assistant` 消息有 `tool_calls`，但后续没有完整的 `tool` 消息序列（数量不匹配、顺序不对、或消息类型不对），丢弃整个 block，并同时丢弃后续的 orphaned `tool` 消息
   - **情况2**：如果 `tool` 消息没有前置的 `assistant tool_calls`（或 `tool_call_id` 不匹配），丢弃该 `tool` 消息
   - **统计信息**：返回丢弃统计 `{"orphan_tool": count, "orphan_tool_calls": count, "dropped_tool_after_calls": count}`
   
   **关键设计**：
   - **原子性保证**：tool_calls + tool_result 必须整体保留或丢弃，不能部分保留
   - **避免 API 错误**：即使因为 limit 截断导致 tool block 不完整，也要整体丢弃，避免 OpenAI API 返回 400 错误
   - **向后兼容**：支持历史消息中可能存在的格式不一致情况

### 3. 返回结构

```python
@dataclass(frozen=True)
class AssembledContext:
    messages: list[dict[str, Any]]  # OpenAI messages 格式
    context_manifest: dict[str, Any]  # 元数据
```

**context_manifest** 包含 (`assembler.py:238-245`):
- `history_count`: 历史消息数量（清理前）
- `history_limit`: 使用的 limit
- `atoms_md_loaded`: 是否加载了 atoms.md
- `atoms_source`: atoms.md 的来源路径（`"ATOMS.md"` / `"atoms/atoms.md"` / `".atoms/atoms.md"`）
- `atoms_anchor_injected`: 是否注入了项目宪法锚点
- `sanitize_dropped`: 清理时丢弃的统计 `{"orphan_tool": count, "orphan_tool_calls": count, "dropped_tool_after_calls": count}`

---

## 送达 LLM Client 的最终内容

### 1. 工具循环中的 Messages 动态更新

**重要**：在工具循环中，`messages` 数组是**动态增长**的，不是每次重新组装。

**初始状态** (`runner.py:103`):
```python
messages: list[dict[str, Any]] = list(assembled.messages)  # 从 assemble_context 获取
tools = system_tools()
```

**工具循环** (`runner.py:109-358`):
```python
for _step in range(max_steps):  # 最多 8 步
    resp = llm.chat(messages=messages, tools=tools)
    
    if tool_calls:
        # 1. 将 assistant 的 tool_calls 追加到 messages（用于下一轮 LLM 调用）
        messages.append({
            "role": "assistant",
            "content": content,
            "tool_calls": tool_calls_api
        })
        
        # 2. 持久化到 DB（用于历史回放）
        db_store.append_message(role="assistant", type="tool_calls", ...)
        
        # 3. 执行每个工具
        for tc in tool_calls:
            result = tool_runtime.execute(...)
            
            # 4. 将 tool result 追加到 messages（用于下一轮 LLM 调用）
            messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "content": tool_content
            })
            
            # 5. 持久化到 DB（用于历史回放）
            db_store.append_message(role="tool", type="tool_result", ...)
        
        # 6. 继续循环，下一轮 LLM 调用会看到 tool_calls + tool_result
        continue
    
    # 如果没有 tool_calls，生成最终回复（使用 streaming）
    if not tool_calls:
        for part in llm.chat_stream(messages=messages, tools=None):
            # 流式输出
        break
```

**设计意图**：
- 工具循环中的 messages 只增不减，保持完整的工具调用序列
- 每次 LLM 调用都能看到之前的工具调用和结果
- 最终回复时禁用 tools（`tools=None`），强制生成文本回复

### 2. Messages 数组结构

每轮对话送达 LLM 的 `messages` 数组包含：

```python
[
    {
        "role": "system",
        "content": "系统提示词（包含所有注入内容）\n\n【项目宪法 atoms.md】\n...\n\n【Active Plan Summary】\n...\n\n【Conversation Summary】\n...\n\n【User Command Hint】\n..."
    },
    {
        "role": "user",
        "content": "历史用户消息 1"
    },
    {
        "role": "assistant",
        "content": "历史助手回复 1"
    },
    {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "tc_xxx",
                "type": "function",
                "function": {
                    "name": "ListDir",
                    "arguments": "{\"path\": \"/\"}"
                }
            }
        ]
    },
    {
        "role": "tool",
        "tool_call_id": "tc_xxx",
        "content": "{\"ok\": true, \"entries\": [...]}"
    },
    {
        "role": "user",
        "content": "最新用户输入"
    }
]
```

### 2. Tools 数组

**来源**: `agentbase/tools/registry.py:system_tools()`

**包含工具**:
- `CompactContext`: 上下文压缩工具（系统自动调用）
- `ListDir`: 列出目录
- `ReadFile`: 读取文件
- `WriteFile`: 写入文件（需审批）
- `SearchReplace`: 搜索替换（unified diff，需审批）
- `Bash`: 执行命令（需审批）
- `Grep`: 搜索文本
- `CreatePlan`: 创建计划
- `UpdatePlan`: 更新计划
- `CheckPlan`: 检查计划
- `FinishPlan`: 结束计划

**传递方式**: 作为 `llm.chat()` 的 `tools` 参数传递

### 3. 调用示例

**代码位置**: `runner.py:132-137`

```python
resp = llm.chat(
    run_id=run_id,
    audit=_NoopAudit(),
    messages=messages,  # 组装好的消息数组
    tools=tools,  # 工具定义数组
)
```

**LLM Client 实现** (`llm/client.py:65-120`):
- 使用 OpenAI SDK
- 调用 `chat.completions.create()`
- 返回 `content` 和 `tool_calls`

---

## Compact 机制详解

### 1. 触发条件

**自动触发** (`runner.py:111-126`):
```python
compacted = 0
assembled = assemble_context(...)
trigger_tokens = _compact_trigger_tokens()
while _assembled_tokens(list(assembled.messages)) > int(trigger_tokens):
    if compacted >= int(settings.compact_max_per_turn):
        break
    compacted += 1
    tool_runtime.execute(
        call=ToolCall(name="CompactContext", arguments={"reason": f"assembled_tokens>{int(trigger_tokens)}"})
    )
    assembled = assemble_context(...)  # 重新组装
```

**触发阈值**: 
- **基于 token 数**：`COMPACT_TRIGGER_TOKENS` (默认 90,000 tokens)

**限制**: 每轮最多 compact 1 次（`compact_max_per_turn = 1`）

### 2. Compact 流程

**核心逻辑** (`runtime.py:721-1184`):

#### 2.1 加载完整历史
```python
all_rows = db_store.list_messages(project_id=project_id, thread_id=thread_id, limit=5000)
# 过滤掉 thinking, tool_trace, conversation_summary, context_compact_marker
```

#### 2.2 确定保留范围

**策略**:
1. **按轮次保留** (`compact_keep_turns`, 默认 12 轮)
   - 识别用户轮次边界（`role="user"`, `type="text"`）
   - 保留最后 N 轮

2. **按 token 数限制** (`compact_keep_max_tokens`, 默认 40,000 tokens)
   - 如果保留的轮次总 token 数超过限制，逐步减少轮次

3. **Tool-block 对齐**
   - 确保 cutoff 点不在 tool block 内部
   - 如果落在 tool_result 上，向前移动到 tool_calls

#### 2.3 生成 Summary

**输入**:
- `dropped_history_excerpt`: 被丢弃的历史（格式化文本，最多 24,000 字符）
- `previous_summary_narrative`: 之前的 summary narrative（如果有）
- `active_plan_summary`: 当前 active plan 摘要

**LLM 调用** (`runtime.py:1071-1090`):
```python
res = llm.structured_json(
    messages=[
        {"role": "system", "content": "压缩器系统提示"},
        {"role": "user", "content": json.dumps({...})}
    ]
)
```

**输出格式** (v5.2):
```json
{
  "narrative": "Markdown 格式的叙述...",
  "user_intent_invariant": "用户意图不变式",
  "evidence_paths": ["/path1", "/path2"],
  "plan_pointer": {
    "plan_id": "...",
    "status": "active",
    "current_step_index": 0,
    "instruction": "Use CheckPlan"
  },
  "important_refs": ["ref1", "ref2"]
}
```

**Fallback**: 如果 LLM 未配置，使用确定性方法生成最小 summary

#### 2.4 提取证据路径

**确定性提取** (`runtime.py:880-946`):
- 从 tool_calls 中提取 `path` 参数
- 从 tool_result 中提取 `path` 和 `hits[].path`
- 去重并限制最多 20 条

#### 2.5 写入 Marker

**Marker 内容**:
- `cutoff_created_at`: 最后一个被丢弃消息的 `created_at`（不是第一个保留消息的）
- `cutoff_message_id`: 对应的 message ID
- `kept_turns`, `kept_msgs`: 保留统计
- `dropped_msgs`: 丢弃统计
- `params_snapshot`: 触发时的参数快照
- `summary_message_id`: 关联的 summary 消息 ID

**关键设计** (`runtime.py:1112-1127`):
```python
# 使用 last_dropped.created_at 而不是 first_kept.created_at
# 因为 list_messages_effective 使用 created_at > cutoff_created_at（严格大于）
# 如果使用 first_kept.created_at，会导致第一个保留消息被排除（off-by-one）
last_dropped = convo[cutoff_idx - 1]
cutoff_created_at = last_dropped.get("created_at")
```

### 3. Compact 后的效果

**下次 `list_messages_effective` 调用时**:
- 读取最新的 `context_compact_marker`
- 使用 `cutoff_created_at` 作为查询条件
- 只返回 `created_at > cutoff_created_at` 的消息
- 同时注入 `conversation_summary` 到 system prompt

**结果**:
- 历史消息数量大幅减少（只保留最近 N 轮）
- 关键信息通过 summary 保留
- 证据路径可用于后续 RAG 或文件加载

---

## 关键配置参数

### Context 相关

| 参数 | 环境变量 | 默认值 | 说明 |
|------|---------|--------|------|
| `context_history_limit` | `CONTEXT_HISTORY_LIMIT` | 50 | 有效历史消息数量限制 |

### Compact 相关

| 参数 | 环境变量 | 默认值 | 说明 |
|------|---------|--------|------|
| `compact_trigger_tokens` | `COMPACT_TRIGGER_TOKENS` | 90,000 | 触发 compact 的 token 数阈值 |
| `compact_target_tokens` | `COMPACT_TARGET_TOKENS` | 60,000 | compact 后的目标 token 数 |
| `compact_keep_turns` | `COMPACT_KEEP_TURNS` | 12 | 保留的对话轮次数 |
| `compact_keep_max_tokens` | `COMPACT_KEEP_MAX_TOKENS` | 40,000 | 保留内容的最大 token 数 |
| `compact_max_per_turn` | `COMPACT_MAX_PER_TURN` | 1 | 每轮最多 compact 次数 |

**注意**：系统已彻底移除基于字符数的压缩逻辑，完全采用 token 数进行长度治理。

### LLM 相关

| 参数 | 环境变量 | 默认值 | 说明 |
|------|---------|--------|------|
| `llm_temperature` | `LLM_TEMPERATURE` | 0.2 | 对话温度 |
| `llm_temperature_structured` | `LLM_TEMPERATURE_STRUCTURED` | 0.0 | 结构化输出温度 |
| `llm_max_tokens` | `LLM_MAX_TOKENS` | 512 | 最大生成 token 数 |
| `llm_timeout_s` | `LLM_TIMEOUT_S` | 60.0 | LLM 调用超时（秒） |

---

## 数据流图

### 完整数据流

```
用户输入
  ↓
POST /api/projects/{id}/runs/{id}/input
  ↓
db_store.append_message(role="user", type="text", ...)
  ↓
run_chat_turn()
  ↓
assemble_context()
  ├─→ 加载 atoms.md (文件系统)
  ├─→ list_messages_effective() (DB, marker-aware)
  │     ├─→ 读取 context_compact_marker
  │     ├─→ 查询 created_at > cutoff_created_at
  │     └─→ 应用 tool-block 原子性过滤
  ├─→ 提取 Active Plan 指针 (runs.current_step)
  ├─→ 提取 Conversation Summary (messages 表)
  └─→ 构建 system prompt
  ↓
检查 token 数 > compact_trigger_tokens?
  ├─→ 是: 调用 CompactContext
  │     ├─→ 加载完整历史 (limit=5000)
  │     ├─→ 确定保留范围 (keep_turns + keep_max_tokens)
  │     ├─→ 生成 summary (LLM structured_json)
  │     ├─→ 写入 conversation_summary 消息
  │     └─→ 写入 context_compact_marker 消息
  │     ↓
  │  重新 assemble_context()
  └─→ 否: 继续
  ↓
构建 messages 数组
  ├─→ system message (包含：系统 Prompt + ATOMS.md 锚点 + Active Plan 指针 + Conversation Summary)
  └─→ history messages (从 effective history)
  ↓
llm.chat(messages=messages, tools=tools)
  ↓
LLM 响应
  ├─→ content: 文本回复
  └─→ tool_calls: 工具调用列表
```

### 消息类型流转

```
用户输入 (type="text", role="user")
  ↓
持久化到 messages 表
  ↓
assemble_context() 读取
  ↓
转换为 OpenAI message 格式
  ↓
送达 LLM
  ↓
LLM 返回 tool_calls
  ↓
持久化 tool_calls (type="tool_calls", role="assistant")
  ↓
执行工具
  ↓
持久化 tool_result (type="tool_result", role="tool")
  ↓
下一轮 LLM 调用时，tool_calls + tool_result 作为历史被包含
```

### Compact 前后对比

**Compact 前**:
```
messages 表:
  - msg_001: user: "问题1"
  - msg_002: assistant: "回答1"
  - msg_003: user: "问题2"
  - msg_004: assistant: "回答2"
  ...
  - msg_200: user: "问题100"
  - msg_201: assistant: "回答100"

list_messages_effective() 返回: 200+ 条消息
```

**Compact 后**:
```
messages 表:
  - msg_001: user: "问题1"  (被标记为丢弃)
  ...
  - msg_180: user: "问题90"  (被标记为丢弃)
  - msg_181: assistant: "回答90"  (被标记为丢弃)
  - msg_182: conversation_summary: {...}  (新增)
  - msg_183: context_compact_marker: {cutoff_created_at: "msg_181.created_at"}  (新增)
  - msg_184: user: "问题91"  (保留)
  ...
  - msg_201: assistant: "回答100"  (保留)

list_messages_effective() 返回:
  - 只返回 created_at > msg_181.created_at 的消息
  - 同时注入 conversation_summary 到 system prompt
  - 结果: ~20 条消息 + summary
```

---

## 总结

ATOMS 的 Context Engineering 机制实现了：

1. **分层注入**：System Prompt → 项目宪法锚点 → Active Plan 指针 → Conversation Summary → 历史对话
2. **渐进式加载**：通过 marker 机制实现"虚拟截断"，避免每次都加载全部历史
3. **原子性保证**：Tool-block 必须整体保留或丢弃，避免不完整的工具调用序列
4. **智能压缩**：当上下文过长时自动触发 compact，通过 LLM 生成 summary 保留关键信息
5. **兜底机制**：确保用户最新输入一定被包含，即使因为并发或截断导致遗漏

这种设计在保证上下文完整性的同时，有效控制了 token 消耗，支持长对话场景。
