# ATOMS-Next：产品交互与 UI 升级计划（Crystal Flow）

> 目标：把当前“偏纯 Chat 的工具”升级为 **可严肃使用** 的工业级全要素建模交互系统。  
> 方法：遵循第一性原理与奥卡姆剃刀，并贯彻“**复杂交给 LLM，简单留给系统**”的内核哲学。

---

## 0. 设计哲学与非目标

### 0.1 核心设计哲学（复用现有框架）

- **Single Loop**：系统只维护一个稳定主循环（Runner + Tools + Events），不引入复杂编排引擎。参考：[docs/next_gen_concept/02-智能体运行范式（Single Loop）.md](../next_gen_concept/02-智能体运行范式（Single Loop）.md) 与后端实现：[backend/app/agentbase/runner.py](../../backend/app/agentbase/runner.py)。
- **工具原子化**：系统工具集保持固定、正交、少量（List/Read/Grep/Write/Patch），复杂工作流由 LLM 组合完成。参考：[docs/atoms_core/02-通用工具体系设计.md](./02-通用工具体系设计.md) 与实现：[backend/app/agentbase/tools/registry.py](../../backend/app/agentbase/tools/registry.py)、[backend/app/agentbase/tools/runtime.py](../../backend/app/agentbase/tools/runtime.py)。
- **文档即代码**：业务规则与 SOP 不硬编码进 Python，而是外化到 `.atoms/*` 与 `docs/*`。当前已具备项目宪法注入（L1）：[backend/app/context/assembler.py](../../backend/app/context/assembler.py)、模板：[backend/app/workspace/atoms_template/atoms.md](../../backend/app/workspace/atoms_template/atoms.md)。
- **Lazy Loading**：Skills/Knowledge 不全量灌进 Prompt，而是“索引→路由→按需加载”。参考：[docs/atoms_core/04-Skills与Prompt工程.md](./04-Skills与Prompt工程.md)、[docs/next_gen_concept/05-知识分层与动态加载卸载（RAG+Context）.md](../next_gen_concept/05-知识分层与动态加载卸载（RAG+Context）.md)。
- **HITL 是产品的一部分**：写盘/改盘属于“可审计的提议”，默认需要人批准；不是打补丁，而是工业级边界。参考：[docs/atoms_core/08-HITL与工具审批机制.md](./08-HITL与工具审批机制.md) 与现状 API：[backend/app/main.py](../../backend/app/main.py)。

### 0.2 非目标（避免平庸的功能堆砌）

- 不做“万能工作流引擎 / DAG 编排器”替代 LLM：DAG 是产物，不是系统控制流。
- 不做“自动全量 RAG”：知识/上下文的选择权优先交给 LLM 与用户（可视化 + 可控），系统只提供低摩擦的检索与注入通道。
- 不引入大量新工具：优先用现有工具 + 更好的 UI 交互把 LLM 的能力释放出来。

---

## 1. 核心交互模型：Crystal Flow

### 1.1 三域空间（最小但足够）

- **左：Context Shelf（输入/上下文货架）**  
  负责“可选择的原始输入”（数据、先验知识、图片、链接、历史产物）。
- **中：Reasoning Engine（对话与行动流 + 全要素运行终端）**  
  负责“人-LLM 多轮交互 + Tool 调用轨迹 + 产物卡片化 + 代码执行/运行终端”。
- **右：Asset Lattice（资产晶格/注册表）**  
  负责“全要素产物的结构化沉淀与溯源”（Entity/Tool/DAG/Model/Report）。

### 1.1.1 呼吸式三域布局（Breathing Three-Domain Layout）

**核心原则**：三域应该是**平铺常驻**，而非浮层抽屉。布局具有“呼吸感”，能根据用户意图和 LLM 活动自动调整。

#### 布局行为

- **平铺而非浮层**：
  - 使用 Flex/Grid 布局实现三栏等高平铺，无重叠。
  - 三栏之间通过**微弱的背光 (Backglow)** 和不同的**模糊饱和度**区分，而非硬边线。
  - 背景采用动态粒子背景（呼应 "Atoms" 概念），营造深度感。

- **智能宽度变换**：
  - **无按钮开关**：通过双击间隔线、或点击栏头部的图标实现“折叠/展开”。
  - **折叠状态**：不消失，而是收缩为 **32px 的窄边视觉锚点**（仅显示图标/缩略状态）。
  - **意图感知布局**：根据 SSE 事件自动调整。例如：
    - 用户点击 Analyze → 左侧收缩，中间和右侧扩张。
    - LLM 开始执行代码 → 中间扩张，左右收缩。
    - 新资产产生 → 右侧闪烁并扩张，吸引视觉。

- **Context Shelf 的呼吸**：
  - 默认状态：适度宽度（~280px），显示完整文件树。
  - 聚焦中场时：自动收缩为窄条（~48px），仅显示文件类型图标。
  - Hover 或 LLM 需要读取文件时：平滑展开回完整宽度。
  - 支持拖拽：直接将货架上的“原材料”拖入中场，瞬间转化为 LLM 的 Working Memory。

- **Asset Lattice 的呼吸**：
  - 默认状态：适度宽度（~320px），显示资产卡片网格。
  - 无资产时：收缩为窄条（~48px），显示“等待结晶”提示。
  - 新资产产生时：闪烁并扩张，展示新资产。
  - 支持点击资产卡片 → 中域高亮生成来源消息（双向溯源）。

### 1.1.2 全要素运行终端（Execution Surface）

**核心概念**：中域（Reasoning Engine）不再仅仅是 Chat，而是 **Chat + Execution Surface** 的结合体。

#### 设计理念

参考 Manus 和 Cursor 的设计，Execution Surface 是一个**“行动画布”**，而非枯燥的黑底白字终端：

- **Tab 联动或 Split 视图**：
  - 默认显示 Chat（对话流）。
  - 当 LLM 开始编写代码、运行 Python、或抓取网页时，中域自动切换（或左右平分）出 **Surface 面板**。
  - 用户也可手动切换：Chat / Surface / Split（左右分屏）。

- **Surface 的内容形态**：
  - **代码生成**：流式展示生成的代码块，支持语法高亮和折叠。
  - **执行日志**：实时滚动且格式化后的日志（非原始 terminal output，而是结构化展示）。
  - **Mini-Browser**：当 LLM 执行网页抓取时，显示可交互的浏览器视图。
  - **可视化图表**：当 LLM 生成图表时，直接嵌入 Surface 展示。

- **状态结晶**：
  - 当 Surface 中的代码运行成功并产生结果，该结果会被“结晶”并推向右域（Asset Lattice）。
  - 用户可以从 Surface 中一键“Crystallize”某个输出，将其转化为资产。

#### 实现策略

- **后端事件驱动**：
  - 新增 SSE 事件：`execution_started`、`execution_output`、`execution_finished`。
  - 当检测到 `tool_call` 涉及代码执行（如 `RunPython`、`RunShell`），自动触发 Surface 显示。

- **前端组件**：
  - `ExecutionSurface` 组件：统一的 Surface 容器，内部根据内容类型渲染不同视图。
  - `CodeBlock`：流式代码生成展示。
  - `TerminalView`：格式化的执行日志视图。
  - `BrowserView`：Mini-Browser 组件（可选，Stage 2+）。

### 1.1.3 美学设计原则（The Aesthetic Move）

**目标**：卓越简约美，而非堆砌功能的乏味产品。

- **无界场 (Borderless Field)**：
  - 三栏之间无硬边线，通过**微弱的背光**和**不同的模糊饱和度**区分。
  - 背景采用动态粒子背景，营造“原子运动”的视觉隐喻。

- **玻璃态深度 (Depth of Field)**：
  - 使用 `backdrop-blur-2xl` 和半透明背景，营造层次感。
  - 不同深度的元素有不同的模糊程度和饱和度。

- **Center-Stage 焦点切换**：
  - 在中域内部，Chat 和 Surface 之间采用**“翻转卡片”或“滑动门”**效果。
  - 当 LLM 在“想”时，显示 Chat；当 LLM 在“做”时，自动滑动到 Surface。

- **动画原则**：
  - 所有布局变化使用 Framer Motion 驱动，确保流畅（duration: 0.3-0.4s，ease: [0.16, 1, 0.3, 1]）。
  - 避免生硬跳变，所有状态变化都有过渡动画。

### 1.2 动态计划岛（Dynamic Plan Island）

计划不是预设流程，而是 **LLM 基于任务即时生成、实时更新、完成后消散** 的“前额叶”。

- **生成**：当 LLM 判断需要 3+ 步（或用户明确“做一件复杂事”）时，创建 Plan。
- **更新**：每次 Tool 执行/关键结论产生后，LLM 更新 Plan（步骤状态/描述/新增步骤）。
- **消散**：任务完成 → Plan 变为简短任务报告锚点 → UI 自动收起/消失 → 等待下一任务重生。

> 现状提示：后端目前没有自动 hooks/skills loader（模板里也写了“尚未集成”），因此本计划会把它们作为“系统简单化的增强”，而不是复杂编排系统。

### 1.3 统一交互原语（所有场景都能承载）

我们用极少的交互原语覆盖尽可能多的场景：

- **Select（选择）**：多选输入源/资产，形成“本轮上下文集合”。
- **Reference（引用）**：在输入框 `@` 引用文件/资产/消息片段；或拖拽引用。
- **Inspect（查看）**：点击卡片/节点展开预览与关键元数据（摘要、血缘、版本、生成来源）。
- **Propose/Approve（提议/批准）**：所有写盘/改盘都走提议与审批，UI 内联 diff。
- **Crystallize（结晶）**：把对话中的重要结果结构化落盘为资产，并进入右侧晶格可追溯管理。

---

## 2. 现状基座（我们要“站在现有正确的东西上”）

### 2.1 已具备的关键能力（可直接复用）

- **Runner + Tool Loop**：工具循环（最多 8 步）+ 最终答复流式输出：[backend/app/agentbase/runner.py](../../backend/app/agentbase/runner.py)。
- **SSE 事件驱动**：前端已消费 `chat_message_*`、`tool_call_*`、`tool_approval_*` 等事件，具备“行动流可视化”基础：[frontend/src/pages/ChatPage.tsx](../../frontend/src/pages/ChatPage.tsx)。
- **Path Jail + 写盘白名单 + HITL**：路径监狱与写盘允许前缀（`.atoms/`、`extracted/` 等）+ 审批机制：[backend/app/agentbase/tools/runtime.py](../../backend/app/agentbase/tools/runtime.py)。
- **L1 宪法注入 + Budgeter**：将 `.atoms/atoms.md` 注入 system prompt，且有可解释预算策略：[backend/app/context/assembler.py](../../backend/app/context/assembler.py)、[backend/app/context/budgeter.py](../../backend/app/context/budgeter.py)。
- **Thinking Delta / ToolCall Delta**：LLM 侧已经能流式上报 reasoning 与 tool_call 增量（可用于更细腻的 UI）：[backend/app/llm/client.py](../../backend/app/llm/client.py)。

### 2.2 当前缺口（与哲学一致的“最小系统增强”）

- **Skills：仅有模板，没有 Router/Loader**  
  模板声明“后端尚未实现技能自动加载器”：见 [backend/app/workspace/atoms_template/skills/industrial-modeling/SKILL.md](../../backend/app/workspace/atoms_template/skills/industrial-modeling/SKILL.md) 与设计：[docs/atoms_core/04-Skills与Prompt工程.md](./04-Skills与Prompt工程.md)。
- **Hooks：仅有模板，没有生命周期触发**  
  模板声明“尚未集成 hooks 自动触发”：见 [backend/app/workspace/atoms_template/hooks/session_start.py](../../backend/app/workspace/atoms_template/hooks/session_start.py) 与设计：[docs/atoms_core/03-神经反射Hooks设计.md](./03-神经反射Hooks设计.md)。
- **Plan：目前是“LLM 心里有”，系统/前端没有统一对象**  
  需要把 Plan 从“隐式”升级为“显式、事件驱动、可消散”的一等公民。
- **Assets：前端有文件树，但缺少“资产注册表/血缘”作为产品中枢**  
  需要把“文件”提升为“资产”（类型、版本、血缘、状态）。

---

## 3. 四阶段详细升级计划（可无限扩展但不堆砌）

> 四阶段原则：每一阶段都必须形成 **可独立交付** 的用户价值闭环，并保持系统复杂度低。

### Stage 1：交互骨架与上下文场（Context Field MVP）

**目标**：把“文件 + 对话 + 工具轨迹”统一成一个可控上下文场；让用户直觉地“选中→引用→查看→执行”。

**前端交付（重构为平铺布局）**
- **呼吸式三域布局**：
  - 废弃 Drawer/浮层模式，实现 `FlexibleLayoutContainer`，支持左/中/右三栏平铺。
  - 支持拖拽边界改变宽度，双击边界可折叠。
  - Context Shelf 支持“图标化”缩略状态（折叠后显示文件类型图标，Hover 浮现完整路径）。
  - 智能宽度动画：根据 SSE 事件（如 `tool_call_started`）自动调整各栏比例，过程流畅无跳变。

- **Context Shelf（左侧）**：
  - 文件树多选 + 拖拽支持。
  - 底部浮动 Action Bar（仅在选中文件时浮现）：`Analyze / AddToContext / ExtractSchema`。
  - 支持折叠为窄条（~48px），显示图标锚点。

- **Reasoning Engine（中间）**：
  - Chat 对话流（现有功能）。
  - `@` 引用与补全（Files/Assets/History）：
    - `@` 弹出全域选择器（优先 Files；Assets/History 第二层）。
    - 引用落入输入框为 chips（可移除、可排序）。
  - 对话内“产物卡片化”最小集：
    - Tool call 不再只是 pill：默认语义摘要 + 展开 JSON；审批则内联 diff。
  - **Execution Surface 占位**（Stage 1.5）：
    - 预留 Surface 容器和 Tab 切换结构。
    - 暂不实现完整 Surface，但布局已支持。

- **Asset Lattice（右侧，Stage 1 占位）**：
  - 占位面板，显示“等待结晶”提示。
  - 支持折叠为窄条（~48px）。

**后端交付（最小）**
- Context Field（DB-first）：
  - 新增 `context_fields` 和 `context_field_audit` 表。
  - `GET /context_field` 和 `PATCH /context_field` API。
  - SSE 事件：`context_field_updated`。
- 文件只读接口：
  - `files/tree`、`files/content` 已存在；补齐 `files/search`（可选，或前端在树上过滤）。

**验收用例**
- 用户多选 3 个文件 → 点击 Analyze → LLM 自动 ReadFile/Grep → 输出摘要 + 生成可复用 `solutions/analysis_report.md`（通过 HITL）。
- 用户在输入框 `@` 选择两个文件 → 发送 → LLM 能正确引用路径并解释“为什么选这些”。
- **布局测试**：拖拽边界改变宽度，双击边界折叠/展开，整个过程流畅无跳变。

---

### Stage 1.5：Execution Surface 集成（行动证据流）

**目标**：在中域集成 Execution Surface，作为 AI 的“行动证据流”，实现 AI 工作的全程透明、可审计。

#### 1.5.1 Chat 与 Execution Surface / 灵动岛的最小分工（产品口径）

- **Chat（主沟通节目）**：意图澄清、共识确认、约束与验收、结论表达与复盘引用。
- **Execution Surface / 灵动岛（工作现场与记录仪）**：行动证据流（Trace），让用户持续感知 ATOMS 正在“忠实、智能、可审计”地忙碌工作。

> 第一性原理：用户与 ATOMS 的沟通发生在 Chat；用户对“正在工作”的信任来自可审计的行动证据（Trace）。

#### 1.5.2 灵动点（Heartbeat）语义：连接 vs 工作（避免噪音）

- **Header（左上角点）只负责连通性**：SSE connected / disconnected。
  - 绿：连接正常（可静止，避免抢注意力）
  - 红：连接异常（可轻微提示风险）
- **灵动岛（右下角/执行面板）灵动点只负责工作状态**：风险等级=颜色，阶段=动画节奏。
  - 健康=绿色系：`Thinking` / `Working` 用同一绿色，只用动画节奏区分（奥卡姆剃刀：减少颜色语义冲突）
  - 阻塞=琥珀：`Waiting`（审批/等待用户）
  - 需要注意=红色：`Attention`（“最近一次且未被后续进展覆盖”的错误）

#### 1.5.3 灵动岛工作状态机（派生，不存储）

> 关键原则：**Thinking 不是记忆状态，而是瞬时派生**。避免“完成后还停留 thinking”的补丁式体验。

- **Working**：存在 running tool（或 tool output 持续流入）
- **Waiting**：存在 approval pending（例如 ApprovalRequired）
- **Thinking**：assistant streaming 且未被 Working/Waiting 覆盖
- **Attention**：最近一次证据为 error 且之后无新的 Working/Waiting/Success 覆盖
- **Idle**：以上均不满足

#### 1.5.4 交互原则修正：移除自动展开/收起，保留粘性自动滚动

- **展开/收起**：由用户掌控（点击胶囊/箭头展开；点击外部收起；拖拽移动）。
- **默认展示**：有历史证据时，至少显示胶囊（便于回看与安心感）。
- **自动滚动（粘性）**：展开态默认跟随最新证据滚动；用户上滚查看历史后暂停；回到底部附近恢复。

**设计哲学**：
- **AI 是操作者 (Modeler)**：系统提供工具，AI 执行工具的过程即其工作的证据。
- **忠实记录**：只读地、连续地将 AI 的所有原子工具操作（Input -> Output -> Result）体现给用户。
- **极简交互**：无需为不同工具设计复杂 UI，统一采用格式化日志流展示证据。

**前端交付**
- **Execution Surface (Activity Stream)**：
  - 一个统一的、平滑滚动的证据展示区域。
  - 自动为每个 Tool Call 插入 Header（如 `> Executing RunPython...`）。
  - 实时追加 Tool 的原始输出（stdout/stderr/logs）。
  - 支持写入类操作（Write/Patch）的代码块嵌入。
- **视图联动**：
  - Tab 切换：Chat（对话）/ Surface（证据）/ Split（分屏）。
  - **意图感知切换**：当检测到 AI 开始使用工具（`tool_call_started`）时，自动触发 Surface 视图。
- **状态结晶**：
  - 从证据流中一键“Crystallize”重要产物，推向右域 Asset Lattice。

**后端交付**
- **工具执行打点**：
  - 在 `tool_runtime.py` 的执行链路中增加打点，发布原始输出。
  - 新增 SSE 事件：`tool_call_output`（流式输出增量）。
  - 增强 SSE 事件：`tool_call_started` / `tool_call_finished` 携带完整参数与结果摘要。

**验收用例**
- **连通性**：SSE 断开 → Header 点从绿变红（不出现工作态灵动效果）。
- **Thinking**：用户发送纯文本问题、未触发工具 → 灵动岛显示 `Thinking...`（绿色呼吸/波纹）；流式结束后自动退出 Thinking（回到 success/idle，不再停留）。
- **Working**：触发 `tool_call_started` → 灵动岛进入 Working（绿色更忙的节奏）并显示 `Working on <tool>...`；持续输出时保持粘性滚动。
- **Waiting**：出现审批（approval_required）→ 灵动岛进入 Waiting（琥珀提示）并显示 `Waiting for you...`；用户批准后回到 Working 或 success。
- **错误不永久占用**：中间失败但随后重试成功 → 最终显示 success（不因“历史错误”永久红）。
- **用户掌控**：灵动岛不会因为工具开始/结束自动展开或自动收起；仅用户点击展开/收起或点击外部收起。
- **滚动安心感**：展开态默认自动滚动到底部；用户手动上滚后暂停；回到底部附近恢复。

---

### Stage 2：LLM 驱动的 Plan + Skills（把“复杂”显式化，但系统仍简单）

**目标**：让计划成为一等公民；让 Skills 变成可按需加载的“专家模块”。系统只负责：存储、事件、注入；复杂路由交给 LLM。

**后端交付**
- **Plan 对象化（DB-first + SSE）**
  - 新增 `plans`/`plan_steps` 表或 JSON 存储到 `runs.current_step/pinned_facts_ref`（取决于最简实现）。
  - SSE 事件：`plan_created`, `plan_updated`, `plan_finished`（只需要少量字段：plan_id、title、steps[]、status）。
- **PlanTool（系统工具层面不增加复杂度）**
  - 提供极少接口：`CreatePlan(title, steps)`, `UpdatePlan(plan_id, patch)`, `FinishPlan(plan_id, summary)`。
  - 允许 LLM 选择“是否创建 Plan”，系统不强制。
- **Skills Router/Loader（Lazy Loading）**
  - Index：扫描 `workspace/.atoms/skills/**/SKILL.md` 的 frontmatter metadata。
  - Route：把 metadata 列表交给 LLM（可用 structured_json），输出要加载的 skill_id（1-2 个）。
  - Load：把对应 `SKILL.md` 全文注入到 system prompt（或作为 system message appended）。

**前端交付**
- **Plan/Trace 融合式（推荐）**：
  - Plan 不做第二个“聊天窗口”，而是成为 Execution Surface 的“前额叶条”（Plan strip）。
  - **胶囊态**：优先显示“当前最重要信息”（当前步骤/当前工作状态）。
  - **展开态**：顶部 Plan strip（当前步骤、进度、状态），下方 Trace 证据流（工作现场）。
  - Done：Plan 可消散为“任务报告锚点”（可复制/可回看），避免长期占用注意力。
- Skills 可见性：
  - 当 skill 被加载，在 Plan Island 或 Header 显示“Active Skill: industrial-modeling”（可折叠，避免噪音）。

**验收用例**
- 用户输入“把这两张表建成全要素实体并产出初版工具定义”：
  - 系统创建 Plan（3-6 步）。
  - 自动路由加载 `industrial-modeling` skill（如存在）。
  - Plan 逐步推进，最终完成后消散，并产生一份 `solutions/task_report.md`（可审批落盘）。

---

### Stage 3：资产晶格与血缘（Artifact-Centric Working Surface）

**目标**：把“文件”升级为“资产”，并实现双向溯源（Chat ↔ Asset）。让用户在工业场景真正“可审计、可复用、可交付”。

**后端交付**
- **资产注册表（最简结构，避免引入重数据库）**
  - 资产 manifest 文件：`workspace/.atoms/assets/index.json`（或 `assets/*.json`）作为唯一真理之一（符合“知识即文件”）。
  - 资产条目包含：`asset_id`, `type`, `path`, `created_by(message_id/tool_call_id)`, `tags`, `version`, `updated_at`。
- **血缘记录（Event-first）**
  - Tool runtime 在 `PostToolExecution`（阶段 4 会实现 hooks；此阶段可先硬编码最小追踪）写入 `workspace/.atoms/audit/lineage.jsonl`。

**前端交付**
- 右侧 Asset Lattice（按 Entity/Tool/DAG/Model/Report 分组）：
  - 新资产“生长”动效（基于 SSE/manifest 变化）。
  - 资产卡片支持：Preview / OpenFile / TraceToChat / VersionHistory（先占位）。
- 双向溯源：
  - 在对话中的产物卡片点击 → 右侧高亮资产。
  - 资产卡片点击“Trace” → 中间滚动并高亮生成来源消息（message_id）。

**验收用例**
- 用户完成一次建模任务后：
  - 右侧能看到产出资产（schema/tool/dag/report）。
  - 点击资产能回到生成它的对话；点击对话卡片能定位资产。

---

### Stage 4：Hooks 工业化与自进化（Safety/Consistency/Automation/Memory）

**目标**：把“神经反射”接入真实运行时：安全、质量、自动化副作用、记忆蒸馏与会话结晶。系统仍保持简单：hook 只是“规则 + 脚本”，不变成框架。

**后端交付**
- **Hook Runtime（四个触发点）**
  - `SessionStart`：加载 atoms.md、active_plan（如存在）、扫描 skill metadata。
  - `PreToolExecution`：安全拦截、路径修正、鉴权。
  - `PostToolExecution`：审计增强、结果摘要、资产血缘追踪、写入 active_insight。
  - `StopSequence`：质量门禁（lint/test）、会话结晶（stream → knowledge）。
  - 对齐：[docs/atoms_core/03-神经反射Hooks设计.md](./03-神经反射Hooks设计.md)。
- **Knowledge Distillation（最小闭环）**
  - `workspace/.atoms/memory/stream/active_insight.md`：实时沉淀。
  - `workspace/.atoms/memory/knowledge/*`：蒸馏后写入（带 frontmatter）。
  - 对齐：[docs/atoms_core/06-知识与记忆工程最佳实践.md](./06-知识与记忆工程最佳实践.md)。

**前端交付**
- Hook 可视化（极简）：
  - 在 Tool 卡片里显示“Hook side-effects”（如：lineage updated / insight recorded）。
  - StopSequence 失败时以“门禁卡片”提示（可一键跳转到修复建议）。

**验收用例**
- 完成一次代码/资产修改后：
  - 自动生成审计/血缘记录；
  - 任务结束自动触发质量门禁；
  - 本次经验被蒸馏为一条 knowledge 文档（可检索、可复用）。

---

## 4. 事件与数据流（保持系统简单，但让 UI 强大）

```mermaid
sequenceDiagram
participant User
participant FE as Frontend
participant API as BackendAPI
participant Runner as AgentRunner
participant LLM as LLM
participant Tools as ToolRuntime

User->>FE: SelectFiles_or_AtReference
FE->>API: POST_run_input(text,context_refs)
API->>Runner: run_chat_turn
Runner->>LLM: messages_plus_atoms_md_plus_skill
LLM-->>Runner: tool_calls_or_answer
Runner->>Tools: execute_tool_calls
Tools-->>API: event_bus_publish(tool_events,approval_required)
API-->>FE: SSE_timeline_event
FE-->>User: ActionCards_PlanIsland_AssetGrowth
```

---

## 5. 与“复杂交给 LLM”一致的实现准则（工程决策口径）

- **系统不做业务判断**：系统只提供“可见、可控、可审计”的通道（Plan/Skill/Hook/Knowledge）。  
- **Plan/Skill/Knowledge 都是轻量结构**：存储为 JSON/Markdown；复杂推理/路由交给 LLM（必要时用 structured_json 约束输出）。  
- **UI 承担“可理解性”**：同样的底层能力，通过更好的可视化（Plan Island、Action Card、Asset Lattice、Execution Surface）变成工业级产品体验。  
- **扩展性来自“文件系统协议”而非插件框架**：新增 Skill/Hook/Knowledge 只需新增文件，不需改系统。
- **布局是“呼吸的有机体”**：三域布局不是静态的，而是根据用户意图和 LLM 活动自动调整，营造“能量流动”的视觉隐喻。  

