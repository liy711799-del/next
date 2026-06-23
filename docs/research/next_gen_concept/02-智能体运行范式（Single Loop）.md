# 02-智能体运行范式（Single Loop）

## 1. 核心设计：单主循环 (Single Loop)
放弃复杂的多层 ReAct 或 Agent 编排，回归**单一主循环**。NEXT 的默认执行者是单一 **Mission Owner Agent**：它在一个连续任务上下文中维护目标、计划、证据和产物，而不是把任务交给不可解释的 Agent 群。

*   **Logic**: 模型在一个持续的上下文中运行，通过“思考 -> 动作 -> 观察”不断推进任务。
*   **Benefits**: 状态透明、易于调试、减少上下文传递损耗。
*   **Boundary**: Agent loop 负责探索、建模、修复、编排；确定性批处理应下沉为 Workflow Package。

### 1.1 关键补充：Context 即 State（上下文即状态）

> 第一性原理：LLM 不是状态机，**单主循环要成立，必须把“状态/事实/资产”外置**，否则对话必然退化为单轮、或靠硬编码“把所有东西塞进 prompt”。  
> 奥卡姆剃刀：不要引入复杂 Memory Graph；用 **SQLite + Artifacts** 作为统一事实源即可覆盖大多数工业建模场景。

在 ATOMS 中，“持续的上下文”不是指把所有历史塞进 LLM，而是指：每一轮都能从事实源重建出“足够推进下一步”的上下文投影（详见 `docs/next_gen_implementation/13-Context管理机制（SQLite+动态装载）.md`）。

---

## 1.2 单主循环的工程化契约（可恢复/可回放）

> 单主循环不是“while True 里写一堆 if”，而是一组**必须落盘的输入/输出契约**：  
> - 输入：用户新消息 + 事实源投影（PinnedFacts/StateSummary/HistoryWindow）  
> - 输出：消息/事件/产物（messages/events/artifacts）  
> - 任何时候崩溃/重启都能靠事实源恢复。

建议采用如下状态机（最小但足够）：

```mermaid
flowchart TD
Idle[Idle] --> NewTurn[NewTurn]
NewTurn --> IntentGate[IntentGate]
IntentGate -->|chat| ChatTurn[ChatTurn]
IntentGate -->|modeling| ModelingTurn[ModelingTurn]
ModelingTurn -->|need_info| WaitingHuman[WaitingHuman]
WaitingHuman -->|hitl_response| ModelingTurn
ChatTurn --> Commit[Commit]
ModelingTurn --> Commit
Commit --> DecideContinue[DecideContinue]
DecideContinue -->|continue| NewTurn
DecideContinue -->|stop| Done[Done]
```

其中每个节点的关键要求是：**写入 events.seq**，保证可回放与可继续。

## 2. 任务管理：显式外化的 PlanState

模型通过 Plan 工具维护任务进度。Plan 不只是展示给用户的进度条，更是模型的“运行时导航系统”。

*   **原则**：Plan 用于防漂移与可接力，而不是流程仪式。
*   **抗干扰**：在长流程建模中，通过 `CheckPlan` / `UpdatePlan` 对齐当前步骤，防止模型在复杂中间过程（如数据治理、实体提取、Workflow 修复）中跑偏。
*   **证据闭环**：步骤完成必须有文件、命令输出、工具结果、审批记录或 Workflow 结果支撑。

### 2.1 重要：Plan 必须持久化，而不是只存在 LLM 的短期记忆

> 工业建模的“计划”不是聊天记录，它是可交付、可复盘、可继续的工程资产。

在 ATOMS NEXT 中，任务状态至少包含三层：

- **PlanState（运行态导航）**：`runs.current_step` 中的 active plan、current_step_index、confirmed_at、done_criteria。
- **Transcript（对话事实）**：`turns/parts` 中的 user、assistant、tool_call、tool result 与 control notice。
- **EvidenceLog（证据层）**：工具调用结果、命令输出、审批记录、产物路径、Workflow 结果。

关键策略：**Plan 用于执行收敛，PinnedFacts/ATOMS 用于口径稳定，EvidenceLog 用于完成判定**；三者都必须可恢复。

### 2.2 Plan 的轻重分级

Plan 应按任务复杂度分级，而不是机械套用：

- 简单问答：无需 Plan。
- 明确小修改：轻量步骤或隐式执行即可。
- 多文件、多阶段、工业建模任务：必须显式 CreatePlan。
- 用户确认后：Plan 驱动连续执行。
- 当前步骤完成：UpdatePlan 必须基于证据，而不是基于模型自信。

## 3. 搜索驱动 (Search-First)
不预设完美的 RAG，而是模拟人类工程师的搜索行为。

*   **渐进式理解**：先用 `Glob` 看全貌 -> 用 `LS` 看细节 -> 用 `Grep` 定位关键字 -> 最后 `Read` 核心内容。
*   **策略性探索**：模型具备“搜索策略”，知道什么时候该扩大搜索范围，什么时候该深挖文件内容。

## 4. Skills 注入：按需加载的“建模手册”
主循环不包含任何业务 SOP。当任务进入特定阶段（如“反推算子”）时，模型通过 `load_skill` 动态加载对应的 Skills。

### 4.1 Skills 自动激发（状态驱动，而不是写死流程）

奥卡姆版本的自动激发只需要 3 个信号：

- **PinnedFacts**：单位系统/ID policy/关键口径（HITL 确认后写入）
- **StateSummary**：当前 artifacts 最新版本清单 + 最近错误
- **UserGoal**：用户明确要求的 deliverables

技能选择必须落盘为事件（`events(kind=skill_selected)`），并写入简短可读摘要到 `messages(type=event)`，保证可回放与可解释。

## 5. 可审计的执行过程
所有的 Thought 和 Action 必须记录。
*   **Thought**: 必须包含对“当前状态”的判断和“下一步动作”的理由。
*   **Action**: 严禁执行无法解释、无法还原的黑盒代码。

### 5.0 稳定可靠优先于炫技自治

Single Loop 的目标不是无限自治，而是稳定收敛：

- 遇到审批、风险、歧义时停下。
- 不在无授权时改写任务方向。
- 不因工具失败而编造结果。
- 不把自动化做成用户不可理解的黑箱。
- 做完留下证据、产物和可复用经验。

### 5.1 事件化落盘：把 Think/Act/Observe 变成事实源

推荐把审计拆成三层：

- **events（回放层）**：最关键的可回放步骤（run 内 seq 单调递增）
- **tool_calls（执行层）**：工具输入/输出引用、耗时、错误
- **artifacts（资产层）**：大内容与版本化产物（manifest + lineage）

### 5.2 Context 注入：每回合都从事实源重建上下文

单主循环的“持续上下文”依赖一个固定管道（ContextAssembler + Budgeter）：

- 注入顺序（硬约束）：
  1. **PinnedFacts**（不可裁剪）
  2. **RunStateSummary**（可裁剪低重要度项）
  3. **HistoryWindow + ConversationSummary**（可滑窗/可摘要）
  4. **UserInput**（不可裁剪）
- 细节按需读取：当需要表头/字段/某个产物全文时，走 `artifact_get/fs_read`，不要把全文常驻上下文。

### 5.3 深度思考模型（profile.extra_body + 响应 reasoning）的定位

- **定位**：提升“策略选择/问题拆解”的质量，而不是把推理过程展示给用户。是否启用由 `LLM_PROFILES_JSON` 中该 profile 的 `extra_body` 决定（透传至 provider），运行时不再通过 `/input` 开关切换。
- **落盘**：`reasoning_content` 默认只进审计（events/llm_calls），并与当轮 `events.seq` / `llm_call_id` 绑定，保证可追溯与可回放。

#### 5.3.1 展示策略（对齐 Cursor：默认折叠，可展开）

- **默认展示**（主体验）：
  - “推理摘要 + 下一步动作/问题”（1-5 行）
  - 必须可执行、可验证、可继续推进（尤其是 HITL 的问题要清晰）
- **可展开**（调试/复盘体验）：
  - 同一条 assistant 消息下提供“思考过程（可展开）”
  - 展开后展示原始 `reasoning_content`（可滚动），并标注对应 `llm_call_id` / `events.seq`

> 这样做的好处：既保留深度思考对工程调试的价值，又不会把默认交互变成噪音。

#### 5.3.2 三条硬规则（避免“思考过程”反噬上下文机制）

1. **思考过程不是事实源**：`reasoning_content` 不自动进入 PinnedFacts；只有用户确认/HITL 答复/验收产物通过，才把结论升级为事实并落盘。
2. **必须可引用**：任何可展开的 thinking 都必须能回指到 `llm_call_id` 与 `events.seq`，否则不可审计、不可复盘。
3. **展示可控**：主 UI 默认折叠思考块；需要时在消息内展开查看，避免界面噪音与潜在敏感信息暴露。

