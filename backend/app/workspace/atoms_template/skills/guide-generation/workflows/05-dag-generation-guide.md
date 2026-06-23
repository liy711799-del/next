# Workflow 5: DAG组建指南生成

## 目标

根据通用DAG组建规范、领域先验知识以及Tool抽取指南，生成针对具体项目的DAG组建任务指南。该指南将指导如何构建Tool之间的依赖关系图。

> **硬约束（承接 Spec 的 Unknown/TODO，但下游不可继续 Unknown/TODO）**：
>
> - 本模块产物（`products/guides/dag_generation_guide.md`）**禁止**出现任何 `Unknown / TODO` 清单或“待确认/待补充”占位内容。
> - 循环/分支/判定边的条件必须引用在 `Tool输入输出匹配指南` 中定义的**最小化补充信号**（例如 `action ∈ {continue_loop, transfer}`），不得使用不可执行的自然语言条件。
> - 若 Spec 的 `Unknown/TODO` 涉及 DAG 必需的循环/分支条件，但无法被 IO 匹配指南收敛为可执行信号 ⇒ 本 Workflow 必须**阻断**并停止输出（不得以 Unknown/TODO 继续产出）。

## 输入依赖

### 项目级规范（前序产出，必需）
- `lab/guides/process_data_spec.md` - 流程-数据锚点规范（Spec，由 Workflow 0 生成）

### 项目级验收（前序产出，可选）
- `lab/guides/project_checklist.md` - 项目级验收Checklist（由 Workflow 0b 生成）

### 通用规范（系统内置）
- `references/general_modeling_knowledge/dag_construction_general_rules.md` - DAG组建通用规范

### 领域知识（用户提供）
- 领域先验知识文档

### 前序产出（必需）
- `products/guides/tool_extraction_guide.md` - Tool抽取指南（由 Workflow 3 生成）

## 步骤

### Step 1: 加载通用规范

读取 `dag_construction_general_rules.md`，掌握以下核心概念：

1. **DAG定义**：
   - 节点（Tool）
   - 边（数据依赖关系）
   - 边的含义：输出-输入匹配

2. **边的生成规则**：
   - 输出-输入匹配原则
   - 实体状态的匹配
   - 共享资源的边生成

3. **特殊结构处理**：
   - 循环结构
   - 条件分支
   - 并行结构

4. **DAG验证规则**：
   - 连通性验证
   - 无环验证
   - 输入完整性验证
   - 输出使用验证

### Step 2: 引用Tool抽取指南

从Tool抽取指南中获取：

1. 完整的Tool清单
2. 每个Tool的输入输出定义
3. 实体类型及其状态定义
4. 已识别的并行结构和循环结构

### Step 3: 解析领域先验知识

从领域知识中补充提取：

1. **生产流程（第三章）**：
   - 流程阶段顺序
   - 阶段之间的依赖关系

2. **特殊业务逻辑（第七章）**：
   - 循环条件
   - 分支条件

> 注意：这里的“循环/分支条件”不能停留在描述层，必须最终落到可执行的“最小化补充信号”，以便在边上标注条件（见 Step 5）。

### Step 4: 生成DAG边

基于Tool的输入输出定义，自动生成边：

1. **遍历所有Tool对**：检查输出-输入是否匹配
2. **处理状态匹配**：确保输出状态与输入状态一致
3. **处理共享资源**：生成一对多的边

> 约束：DAG边的生成必须与Spec中的“流程节点I/O锚点关系、循环/分支条件来源、子产线隔离规则”一致。

### Step 5: 标注特殊结构

1. **循环边**：
   - 标注 `is_loop: true`
   - 标注循环条件：必须引用 IO 匹配指南的最小化信号（推荐 `condition: action == "continue_loop"`；退出边 `action == "transfer"`）

2. **条件分支边**：
   - 标注分支条件

**强制规则（最小化补充信号）**：
- 所有循环/分支的 `condition` 必须来自“决策/循环判断信号规范表”（由 IO 匹配指南产出），其值域必须是**有限枚举**，不得出现“待确认/取决于业务”的自然语言占位。
- 若某条件无法被收敛为有限枚举信号（且可由数据推导）⇒ 本 Workflow **停止**（不得输出 Unknown/TODO）。

### Step 6: 验证DAG

执行验证规则：

1. **连通性**：检查是否有孤立节点
2. **无环性**：检查除循环边外是否有环
3. **输入完整性**：检查每个Tool的输入是否有来源
4. **输出使用性**：检查每个Tool的输出是否被使用

### Step 7: 生成DAG描述

生成两种格式的DAG描述：

1. **Mermaid格式**：用于可视化
2. **JSON格式**：用于程序化处理

### Step 8: 产出落地

参考 `templates/dag_generation_guide.md.tpl` 格式，生成完整的DAG组建指南：

1. 填充DAG概述（节点数、边数）
2. 填充DAG结构图（Mermaid格式）
3. 填充边的生成规则说明
4. 填充特殊结构处理说明
5. 填充验证规则清单
6. 输出到 `products/guides/dag_generation_guide.md`（最终交付物）

### Step 9: 验收与自检（必做）

生成DAG组建指南后，必须同时核对：
1. **通用Checklist（通用项）**：`checklists/guide-generation-checklist.md` 中 “DAG组建指南” 章节
2. **项目派生Checklist（项目特异项）**：若已生成 `lab/guides/project_checklist.md`，核对其中 “DAG组建指南（DAG Generation Guide）” 章节

**新增 Gate（任一不通过则回退修订或阻断）**：
1. **No-Unknown/TODO Gate**：最终指南中不得出现 `Unknown` / `TODO` 清单、章节或“待确认”占位内容
2. **Condition-Signal Gate**：所有循环/分支边条件必须引用 IO 匹配指南中定义的“最小化补充信号”（有限枚举 + 可由数据推导）

## 关键约束

- DAG边必须基于Tool抽取指南中定义的输入输出关系生成
- 循环/分支结构必须对齐Spec定义的条件来源与上限约束
- 循环边必须明确标注，区别于普通边
- 并行结构的边必须完整，不能遗漏任何子产线
- 共享资源的边需要生成到所有使用该资源的下游Tool
- 子产线隔离：不同子产线的Tool之间不能有边（除了汇聚节点）
- **禁止 Unknown/TODO 外溢**：本指南不得输出 Unknown/TODO；条件必须落到“最小化补充信号”