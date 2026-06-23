# Workflow 0b: 项目级验收Checklist生成（模块化）

## 目标

基于已生成的 **Spec（流程-数据锚点规范）**，派生一份**项目级验收Checklist（模块化）**，用于验收后续 5 份指南是否按项目实际落地（贴合数据锚点、并行/循环/分支结构不被概括、实体/Tool粒度不跑偏）。

## 输入依赖

### 通用规范（系统内置，必需）
- `references/general_modeling_knowledge/entity_environment_knowledge.md` - Entity/Environment 定义与粒度
- `references/general_modeling_knowledge/tool_definition_knowledge.md` - Tool 定义与粒度
- `references/general_modeling_knowledge/modeling_task_definitions.md` - 建模任务说明（5个建模任务的含义/产物/检查角度）

### 前序产出（必需）
- `lab/guides/process_data_spec.md` - Spec（由 Workflow 0 生成）

### 可选输入（用户提供）
- 领域先验知识文档（用于补充"业务硬约束/口径"，但不得覆盖Spec中已固化的锚点事实）

## 产出

- 输出到 `lab/guides/project_checklist.md`（中间产物，供后续指南验收使用）
- 模板：`templates/project_checklist.md.tpl`

## 步骤

### Step 1: 加载ATOMS定义与任务契约（防止粒度跑偏）

1. 阅读 `entity_environment_knowledge.md`：明确 Entity/EntityType 与字段/属性/业务键的区别
2. 阅读 `tool_definition_knowledge.md`：明确 Tool 是可执行逻辑节点，不是设备名/字段名/属性名
3. 阅读 `modeling_task_definitions.md`：明确 5 个建模任务的含义与产物粒度，Checklist条目必须落在正确检查角度

### Step 2: 解析Spec，提取项目"必须覆盖点"

从Spec中提取并作为Checklist来源：
1. **§2 数据锚点清单**：每个数据文件必须对应实体类型
2. **§3.1 关联键**：所有指南的匹配逻辑必须基于这些关联键
3. **§3.2 阶段区分字段**：状态合并和 IO 匹配必须基于这些字段
4. **§3.3 并行维度字段**：Tool 抽取必须按这些维度展开
5. **§4.1 节点清单**：Tool 模板必须 1:1 覆盖所有原子节点（禁止合并节点）
6. **§4.2 并行结构**：Tool 抽取必须体现并行展开
7. **§4.3 循环结构**：DAG 必须体现循环逻辑
8. **§4.4 分支结构**：DAG 必须体现分支逻辑（如有）
9. **§6 Unknown/TODO 清单**：后续指南不得自行补全这些缺失项

### Step 3: 生成模块化Checklist（必须按产物类型写检查项）

按 `templates/project_checklist.md.tpl` 生成以下章节：

1. 全局约束（All Guides）
2. 实体抽取指南（Entity Extraction Guide）
3. 实体状态合并指南（Entity State Merge Guide）
4. Tool抽取指南（Tool Extraction Guide）
5. Tool输入输出匹配指南（Tool IO Matching Guide）
6. DAG组建指南（DAG Generation Guide）
7. 防简化硬门槛（Anti-Over-Summarization Gates）

> 关键规则（必须遵守）：
> - 检查项必须围绕对应模块的"产物对象类型"，并沿用 `modeling_task_definitions.md` 给出的检查角度，不得把字段/属性当实体。
> - Tool相关检查项必须围绕"Tool模板是否 1:1 覆盖 Spec 原子节点清单、是否按并行维度展开、I/O实体类型是否匹配、循环/分支是否体现"，不得把设备/字段当Tool本体。

### Step 4: 产出落地

输出到 `lab/guides/project_checklist.md`。

### Step 5: 验收与自检（必做）

完成后自检：
1. Checklist每条都能回指到 Spec 的具体章节/表格条目
2. Checklist未出现"字段/属性当实体""设备/字段当Tool"的粒度错误

## 关键约束

- Checklist不应引入Spec之外的新流程节点或新数据锚点
- Checklist条目必须可执行（能被人/脚本据此验收产物是否合格）
