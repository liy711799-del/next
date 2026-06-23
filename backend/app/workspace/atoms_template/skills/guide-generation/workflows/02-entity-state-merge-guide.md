# Workflow 2: 实体状态合并指南生成

## 目标

根据通用实体状态合并规范、领域先验知识以及实体抽取指南，生成针对具体项目的实体状态合并任务指南。该指南将指导如何将分散的数据记录合并为完整的实体状态历史。

## 输入依赖

### 通用规范（系统内置）
- `references/general_modeling_knowledge/entity_state_merge_rules.md` - 实体状态合并通用规范

### 领域知识（用户提供）
- 领域先验知识文档

### 项目级规范（前序产出，必需）
- `lab/guides/process_data_spec.md` - 流程-数据锚点规范（Spec，由 Workflow 0 生成）

### 项目级验收（前序产出，可选）
- `lab/guides/project_checklist.md` - 项目级验收Checklist（由 Workflow 0b 生成）

### 前序产出（必需）
- `products/guides/entity_extraction_guide.md` - 实体抽取指南（由 Workflow 1 生成）

## 步骤

### Step 1: 加载通用规范

读取 `entity_state_merge_rules.md`，掌握以下核心概念：

1. **实体标识键（Entity Key）**：用于唯一标识一个实体的字段组合
2. **状态标识键（State Key）**：用于区分同一实体的不同状态
3. **三种合并策略**：
   - 单级合并（状态合并）
   - 列表合并（无状态改变）
   - 两级合并（嵌套状态）
4. **State结构要求**：timestamp、tool_ids、attribute_values

### Step 2: 引用实体抽取指南

从实体抽取指南中获取：

1. 已定义的实体类型清单
2. 每种实体的数据来源
3. 每种实体的关键字段
4. 时间戳字段定义

### Step 3: 解析领域先验知识

从领域知识中补充提取：

1. **关键业务对象（第四章）**：
   - 主键对象的业务语义
   - 对象之间的关联关系

2. **特殊业务逻辑（第七章）**：
   - 状态演进规则
   - 特殊的分组逻辑

### Step 3b: 引用流程-数据锚点规范（Spec）

从Spec中补充与校验：
1. **关键业务键/关联键**：确保合并键与Spec一致
2. **阶段/循环/分支引起的状态演进**：例如“循环轮次”“最终检测gate”等对状态划分的影响

> 若项目Checklist存在，需优先覆盖其中标注的“必须状态演进点”。

### Step 4: 为每种实体确定合并策略

使用决策树判断每种实体的合并策略：

```
实体数据是否随时间变化？
│
├── 否 → 【列表合并】
│         所有记录合并为 item_list，只有1个 state
│
└── 是 → 每个状态是否由单条记录完整描述？
          │
          ├── 是 → 【单级合并】
          │         每条记录成为一个独立 state
          │
          └── 否 → 【两级合并】
                    先按状态标识合并为 item_list，
                    再按实体标识合并为多个 state
```

### Step 5: 定义合并规则

为每种需要合并的实体类型定义：

1. **实体标识键**：用于分组的字段
2. **状态标识键**（如适用）：用于区分状态的字段
3. **合并策略**：单级/列表/两级
4. **时间戳字段**：用于排序和填充 timestamp
5. **特殊处理逻辑**：如分组规则、排序规则

### Step 6: 产出落地

参考 `templates/entity_state_merge_guide.md.tpl` 格式，生成完整的实体状态合并指南：

1. 填充合并策略说明
2. 填充每种实体的合并规则表
3. 填充代码模板（如需要特殊合并逻辑）
4. 输出到 `products/guides/entity_state_merge_guide.md`（最终交付物）

### Step 7: 验收与自检（必做）

生成实体状态合并指南后，必须同时核对：
1. **通用Checklist（通用项）**：`checklists/guide-generation-checklist.md` 中 “实体状态合并指南” 章节
2. **项目派生Checklist（项目特异项）**：若已生成 `lab/guides/project_checklist.md`，核对其中 “实体状态合并指南（Entity State Merge Guide）” 章节

## 关键约束

- 必须明确引用实体抽取指南中定义的实体类型
- 合并后的 state 结构必须包含 timestamp、tool_ids、attribute_values 三个字段
- 静态配置类实体必须使用列表合并，不能误用为状态合并
