---
name: guide-generation
description: |
  【建模指南·任务书】生成实体/Tool/DAG 等项目级建模任务指南。适用：调研充分后进入全要素建模指南编制。不适用：未完成企业/工艺/数据调研（先用 research-playbook 链）；直接跑 Workflow（用 register-workflow）。
version: 1.1
---
# 任务指南生成 Skill (SOP)

> 本文件是任务指南生成的核心载体。当你在对话中通过 `@atoms/skills/guide-generation/SKILL.md` 引用本文件时，Agent 将自动学习并遵循以下方法论与流程。

## 落盘约定

- **中间产物（lab）**：`lab/guides/process_data_spec.md`（Spec，强制）、`lab/guides/project_checklist.md`（项目派生 Checklist，可选）
- **五份建模指南（定稿直写 products）**：`products/guides/entity_extraction_guide.md` 等 5 份指南由 workflow **直接写入** `products/guides/`（本 skill 不要求先写 lab 草稿；与 `modeling_task_definitions.md` 中「通用两阶段」说明的例外口径一致）
- **WriteFile 硬约束**：禁止根目录裸文件名；Spec **禁止**写入 `products/spec*` 或其他非 `lab/guides/` 路径

## 1. 核心目标 (Objective)

将**通用建模规范**与**领域先验知识**融合，生成针对具体项目的可执行任务指南。这些指南将指导后续的全要素建模过程，包括实体抽取、状态合并、Tool定义、输入输出匹配和DAG组建。

> 重要补充：为避免"形似但不可执行"，本Skill引入**流程-数据锚点规范（Spec）**作为项目级 single source of truth。
>
> - **Spec = Specification（规格说明）**：是从领域先验知识到建模指南的**轻量级过渡层**。
> - **Spec 的核心职责（三个只做）**：
>   1. 只做流程骨架：**原子节点清单 + 并行/循环/分支结构表 + Coverage Map**（关键句原样引用；**禁止宏观阶段视图**；不展开具体 Tool 实例）
>   2. 只做数据锚点：数据文件清单、关键字段、与流程的对应关系
>   3. 只做字段语义：关联键定义、格式规范、阶段区分规则
> - **Spec 不做的事（下放给后续指南）**：不展开 Tool 实例、不写匹配规则、不写合并策略
>
> - **Spec 的硬约束（必须遵守）**：
>   - 禁止产出“核心阶段/阶段编号/P1-Pn/宏观阶段表”等任何宏观阶段视图（这会导致流程被压扁成流水线）
>   - 检测/审计/批准/对账/复核等必须作为 `test/decision` 类节点进入节点清单，不能写成阶段描述
>   - 领域先验知识证据必须**原样引用（不可改写）**，用于减少“环境/脑补”产生
>   - **输出路径强制**：Spec 只能输出为 `lab/guides/process_data_spec.md`（Spec 是中间产物，禁止输出到 `products/spec*` 或其他路径）

## 2. 核心指令 (Core Instructions)

<instruction>
<role>
你是ATOMS全要素建模专家。你深刻理解Entity-Environment-Tool三元组的建模范式，能够将抽象的建模规范与具体的业务场景相结合，生成精确、可执行的任务指南。
</role>

<rule>
1. **领域融合铁律**：生成的指南必须结合领域先验知识中的具体业务概念，不能停留在抽象层面。
2. **可行性性保持**：指南中叙述的规范必须保证在当前项目的数据环境下是切实可行的，指南的具体处理内容必须与领域先验知识中的说明以及具体的数据情况相契合。
3. **依赖链完整性**：后续步骤的指南必须引用前序步骤的产出，确保流程闭环。
4. **格式一致性**：所有指南必须遵循模板格式，确保可被下游任务正确解析。
5. **领域知识硬门禁（无输入不运行）**：若未提供任何领域先验知识文档（或仅提供“数据清单/字段字典/主数据目录”等元数据），则**禁止执行本Skill的任何Workflow**（包括 Spec/Checklist/5个建模指南），必须先要求用户补齐领域知识输入。
6. **Spec优先原则**：若已生成/提供 `lab/guides/process_data_spec.md`，后续所有指南必须引用并对齐Spec，不得引入Spec未定义的新流程节点/新关键I/O/新数据锚点。
7. **反脑补原则（分层承接）**：
   - **在 Spec 中**：允许并必须维护 `Unknown/TODO`（列出缺失的数据文件/字段/口径/规则原文），用于显式声明事实缺口，防止脑补。
   - **在下游最终交付的模块指南中**（实体抽取/状态合并/Tool抽取/IO匹配/DAG组建）：**禁止**输出 `Unknown/TODO` 清单或“待确认”占位内容；若遇到 Spec 的缺口且无法由数据推导出可执行规则，必须**阻断该模块指南生成**并要求用户补齐输入，而不是写 TODO。
8. **强制自检（通用 + 项目派生，按模块）**：
   - 每生成一份指南，必须核对通用Checklist：`checklists/guide-generation-checklist.md` 中**该模块**对应章节；
   - 若已生成项目派生Checklist：`lab/guides/project_checklist.md`，还必须核对其中**该模块**对应章节（模块化检查项彼此不同）。
</rule>

<thinking>
在生成每份指南前，强制进行 Chain-of-Thought：
1. 这份指南需要融合哪些通用规范？
2. 领域知识中的哪些章节与本任务相关？
3. 前序步骤产出了什么，本步骤需要引用什么？
4. 生成的指南是否足够具体，能指导实际执行？
</thinking>
</instruction>

## 3. 决策树 (Decision Tree)

根据用户需求选择合适的工作流：

1. **"生成流程-数据锚点规范（Spec）"** -> `workflows/00-process-data-spec-generation-guide.md`
2. **"生成项目级验收Checklist"** -> `workflows/00b-project-checklist-generation-guide.md`
3. **"生成实体抽取指南"** -> `workflows/01-entity-extraction-guide.md`
4. **"生成实体状态合并指南"** -> `workflows/02-entity-state-merge-guide.md`
5. **"生成Tool抽取指南"** -> `workflows/03-tool-extraction-guide.md`
6. **"生成Tool输入输出匹配指南"** -> `workflows/04-tool-io-matching-guide.md`
7. **"生成DAG组建指南"** -> `workflows/05-dag-generation-guide.md`
8. **"生成全部指南（推荐）"** -> 按顺序执行 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7。

## 4. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/00-process-data-spec-generation-guide.md`
  - `workflows/00b-project-checklist-generation-guide.md`
  - `workflows/01-entity-extraction-guide.md`
  - `workflows/02-entity-state-merge-guide.md`
  - `workflows/03-tool-extraction-guide.md`
  - `workflows/04-tool-io-matching-guide.md`
  - `workflows/05-dag-generation-guide.md`
- **Templates**:
  - `templates/process_data_spec.md.tpl`
  - `templates/project_checklist.md.tpl`
  - `templates/entity_extraction_guide.md.tpl`
  - `templates/entity_state_merge_guide.md.tpl`
  - `templates/tool_extraction_guide.md.tpl`
  - `templates/tool_io_matching_guide.md.tpl`
  - `templates/dag_generation_guide.md.tpl`
- **Checklists**:
  - `checklists/guide-generation-checklist.md`
- **Knowledge Base**:
  - **通用建模规范（索引）**：
    - `references/general_modeling_knowledge/modeling_task_definitions.md`（5个建模任务说明：含义/产物/检查角度）
    - `references/general_modeling_knowledge/entity_environment_knowledge.md`（Entity/Environment 定义与粒度）
    - `references/general_modeling_knowledge/entity_extraction_rules.md`（实体抽取通用规范）
    - `references/general_modeling_knowledge/entity_state_merge_rules.md`（实体状态合并通用规范）
    - `references/general_modeling_knowledge/tool_definition_knowledge.md`（Tool 定义与粒度）
    - `references/general_modeling_knowledge/tool_extraction_general_rules.md`（Tool 抽取通用规范）
    - `references/general_modeling_knowledge/tool_input_output_matching_rules.md`（Tool 输入输出匹配通用规范）
    - `references/general_modeling_knowledge/dag_construction_general_rules.md`（DAG 组建通用规范）
  - **领域先验知识**：
    - `references/business_knowledge/`（项目提供的领域知识文档目录）

## 5. 输入依赖说明

### 5.1 必需输入

- **领域先验知识文档**：描述具体业务场景的先验知识（如 `smelting_domain_knowledge_complete.md`）
- **项目数据文件**：实际的业务数据文件（CSV、Excel等），用于验证和细化指南内容

**硬门禁说明**：
- 若缺少领域先验知识文档：不允许运行 Spec 生成，也不允许继续生成任何后续指南（因为无事实源无法抽取原子节点与网状结构）。

### 5.2 生成策略说明（无默认回退）

> 本Skill**不内置任何默认输入回退**。当用户仅希望单独测试某一步（例如仅测试Tool抽取指南生成），应由用户在对话中明确指明要使用的前序输入文件（例如指定某份终版实体抽取指南）。
>
> 当用户选择"生成全部指南（推荐）"时，按工作流顺序逐步生成，后续步骤直接使用前序步骤刚生成的产物作为输入（形成闭环依赖链）。

### 5.3 数据依赖说明

> ⚠️ **重要**：Spec 生成、实体抽取指南和 Tool 抽取指南的生成都需要依赖实际的项目数据文件。

| 指南类型             | 数据依赖   | 说明                                                                                         |
| :------------------- | :--------- | :------------------------------------------------------------------------------------------- |
| **Spec**             | **必需**   | 需要列出数据文件、查看字段名，用于建立数据锚点清单和验证关键字段语义                         |
| 项目Checklist        | 不需要     | 基于 Spec 派生，不直接依赖原始数据                                                           |
| 实体抽取指南         | **需要**   | 需要查看数据文件的实际字段、数据格式、文件命名规则等，以确定具体的实体类型和抽取规则         |
| 实体状态合并指南     | 不需要     | 基于实体抽取指南推导，不直接依赖原始数据                                                     |
| Tool抽取指南         | **需要**   | 需要查看数据文件以确定Tool的输入输出实体、数据流转关系等，**负责展开具体 Tool 实例**         |
| Tool输入输出匹配指南 | 不需要     | 基于Tool抽取指南推导，不直接依赖原始数据                                                     |
| DAG组建指南          | 不需要     | 基于Tool抽取指南推导，不直接依赖原始数据                                                     |

**数据一致性要求**：同一项目的 Spec、实体抽取指南和 Tool 抽取指南必须基于**同一份数据文件**生成，以确保数据锚点、实体类型定义与 Tool 输入输出的一致性。

### 5.4 通用知识引用（系统内置）

| 任务              | 通用规范                                                                                              | 前序依赖     |
| ----------------- | ----------------------------------------------------------------------------------------------------- | ------------ |
| **Spec生成**      | 无（Spec 是项目级事实规范，不依赖通用建模规范）                                                       | 无           |
| 项目Checklist生成 | `entity_environment_knowledge.md`, `tool_definition_knowledge.md`, `modeling_task_definitions.md`     | Spec         |
| 实体抽取          | `entity_environment_knowledge.md`, `entity_extraction_rules.md`                                       | Spec         |
| 实体状态合并      | `entity_state_merge_rules.md`                                                                         | 实体抽取指南 |
| Tool抽取          | `tool_definition_knowledge.md`, `tool_extraction_general_rules.md`                                    | Spec, 实体抽取指南 |
| Tool输入输出匹配  | `tool_input_output_matching_rules.md`                                                                 | Tool抽取指南 |
| DAG组建           | `dag_construction_general_rules.md`                                                                   | Tool抽取指南 |

### 5.5 各指南的职责边界

| 指南 | 从前序获取什么 | 自己负责什么 |
|------|---------------|-------------|
| **Spec** | 领域知识 + 数据文件 | **原子节点清单 + 并行/循环/分支结构 + Coverage Map（原样引用证据）**、数据锚点清单、关键字段语义 |
| 项目Checklist | Spec | 派生验收检查项 |
| 实体抽取指南 | Spec 的数据锚点 | 实体类型定义、字段映射、抽取规则 |
| 状态合并指南 | Spec 的字段语义 + 实体抽取指南 | 合并策略、状态排序规则 |
| **Tool抽取指南** | Spec 的**原子节点清单 + 并行/循环/分支结构** + 实体抽取指南 | **展开具体 Tool 实例（如 26 个 Tool）** |
| IO匹配指南 | Spec 的关联键 + Tool抽取指南 | 匹配规则伪代码 |
| DAG组建指南 | Spec 的循环/分支 + Tool抽取指南 | DAG 拓扑结构 |
