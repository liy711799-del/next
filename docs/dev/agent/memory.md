# ATOMS Next 记忆系统技术方案（可落地版）

## 1. 背景与目标

ATOMS Next 默认运行在某个具体项目内，可视为“每个项目一个独立的 ATOMS Next 实例”。
因此记忆系统不再做 `memory/project_xxx/` 这类二级隔离。项目边界天然由 workspace 决定。

本方案目标：

1. 构建三层记忆（Project / Skill-Plan / Context）并保持最小复杂度。
2. 让记忆可持续积累、可被高效利用、可审计回放。
3. 在不引入额外重型基础设施（如向量库）的前提下，利用现有文件工具与 DB 能力形成“自进化闭环”。

---

## 2. 设计原则（第一性原理  奥卡姆剃刀）

1. **记忆的本质是状态连续性，而非文本堆积。**
2. **能用文件系统和结构化文本解决的，不引入新中间层。**
3. **上下文窗口是易失缓存，文件与 DB 才是资产。**
4. **先保证可解释与可审计，再追求自动化。**
5. **知识沉淀优先“任务/能力维度”，而非“日期维度”。**

---

## 3. 三层记忆架构

### 3.1 Project 层（长期稳定）

用途：承载项目宪法、领域事实、全局约束。

载体：

- `ATOMS.md`：项目级宪法、全局原则、关键口径。
- `atoms/knowledge/*.md`：领域知识与事实表述。

特征：

- 更新频率低，变更需谨慎。
- 作为每次运行的高优先级事实源。

### 3.2 Skill-Plan 层（能力与执行一体）

用途：承载可复用方法（Skill）与任务执行实例（Plan）的双向进化关系。

载体：

- `atoms/skills/*.md`：方法模板、步骤策略、常见陷阱。
- `runs.current_step`  message 历史：当前 Plan 的运行状态（已有）。
- `atoms/memory/*_lessons.md`：某个 skill 在本项目下的经验沉淀（项目特有，不跨项目默认共享）。

说明：

- Skill 是“类”，Plan 是“实例”。
- Plan 执行中产生经验后，优先回写到 `atoms/memory/*_lessons.md`，必要时再提升到 `atoms/skills/*.md`（当其具备跨任务复用价值）。

### 3.3 Context 层（瞬时工作内存）

用途：维持当前推理连贯与工具执行闭环。

载体：

- `messages`（DB）及 `conversation_summary`  `context_compact_marker`（已有）。

特征：

- 生命周期短。
- 通过 compact 压缩与摘要迁移，避免 token 失控。

---

## 4. 目录结构（最终形态）

```text
<workspace_root>/
├── ATOMS.md
└── atoms/
    ├── knowledge/
    │   ├── business_rules.md
    │   ├── data_dictionary.md
    │   └── entity_mapping.md
    ├── skills/
    │   ├── data_cleaning.md
    │   ├── feature_engineering.md
    │   └── model_training.md
    └── memory/
        ├── data_cleaning_lessons.md
        ├── feature_engineering_lessons.md
        ├── model_training_lessons.md
        └── troubleshooting.md
```

约束：

- 不创建 `atoms/memory/project_xxx/`。
- `atoms/memory/` 内按能力主题组织，不按日期切分。

---

## 5. 双向进化机制（利用  积累）

### 5.1 Top-Down：记忆利用（Run 开始与 Plan 创建前）

触发时机：

- 新用户任务到达。
- 准备 `CreatePlan` 前。

执行顺序：

1. 读 `ATOMS.md`（或系统锚点后按需 ReadFile）。
2. 在 `atoms/skills/` 检索相关 skill 文档（`ListDir`  `Grep`）。
3. 读取对应 `atoms/memory/*_lessons.md`。
4. 若涉及领域事实，读取 `atoms/knowledge/*.md`。
5. 基于上述信息创建/更新 Plan。

收益：

- Plan 不再“裸生成”，而是带着项目经验与能力模板生成。

### 5.2 Bottom-Up：记忆积累（Plan 执行中与结束时）

触发时机：

- 工具报错复盘后。
- `FinishPlan` 前后。
- Compact 前（可选，若检测到高价值新信息）。

执行顺序：

1. 从当前 Plan 轨迹抽取“新经验”（失败原因、有效修复、边界条件、参数选择依据）。
2. 先写入对应 `atoms/memory/*_lessons.md`。
3. 若经验满足“跨任务复用标准”，再回写 `atoms/skills/*.md`（新增注意事项或步骤策略）。
4. 若经验升级为项目事实，写入 `atoms/knowledge/*.md`。

跨任务复用标准（满足任一）：

- 同类任务可直接复用。
- 与具体一次数据样本弱相关。
- 具备明确条件、动作、预期结果三元组。

---

## 6. 与现有系统对接方式（最小改动）

本方案尽量复用现有组件，不改动核心架构。

### 6.1 Prompt / Tool 协议增强

在系统提示与 Plan 协议中新增规则：

1. `CreatePlan` 前必须先检索 `atoms/skills/` 与对应 `atoms/memory/`。
2. `FinishPlan` 前必须执行一次“经验提炼检查”。
3. 若提炼出经验，优先使用 `WriteFile` / `SearchReplace` 回写。

### 6.2 CompactContext 增强（可选但推荐）

在 compact 摘要生成时增加字段：

- `distilled_lessons[]`：候选经验条目（结构化）
  - `skill_hint`
  - `condition`
  - `action`
  - `expected_outcome`
  - `confidence`

当 `confidence` 达阈值时，触发一次建议写入（仍走审批流）。

### 6.3 文件工具的标准用法

依赖现有工具：

- `ListDir`：发现 skills/memory/knowledge 目录结构。
- `Grep`：快速定位主题条目。
- `ReadFile`：按需读取详情。
- `WriteFile`：新建 lessons 或知识文件。
- `SearchReplace`：对既有文档做最小增量更新。

---

## 7. 文档模板建议（保证机器可读  人可读）

### 7.1 `atoms/memory/*_lessons.md` 模板

```markdown
# <skill_name> lessons

## Lesson: <short_title>
- Context: <任务背景/触发条件>
- Symptom: <现象>
- Root Cause: <根因>
- Fix: <采取动作>
- Validation: <验证方法与结果>
- Reuse Hint: <下次何时应优先应用>
```

### 7.2 `atoms/skills/*.md` 增量段模板

```markdown
## Project-specific Notes (from lessons)
- If <condition>, do <action>, expect <outcome>.
```

### 7.3 `atoms/knowledge/*.md` 条目模板

```markdown
## Fact: <title>
- Statement: <事实陈述>
- Evidence: <来源文件/实验结果/工具输出摘要>
- Scope: <适用范围>
- Last Verified: <date>
```

---

## 8. 智能进化闭环（运行机制）

```mermaid
flowchart TD
    A[新任务输入] --> B[检索 skills  memory  knowledge]
    B --> C[创建/更新 Plan]
    C --> D[执行工具链]
    D --> E{是否产生新经验}
    E -- 否 --> F[FinishPlan]
    E -- 是 --> G[写入 memory lessons]
    G --> H{是否具备跨任务复用}
    H -- 是 --> I[更新 skills]
    H -- 否 --> F
    I --> J{是否上升为项目事实}
    J -- 是 --> K[更新 knowledge]
    J -- 否 --> F
    K --> F[FinishPlan]
```

闭环特点：

- 上行沉淀：Context -> Memory -> Skill -> Knowledge。
- 下行利用：Knowledge/Skill/Memory -> Plan -> 执行。

