# ${PROJECT_NAME}DAG组建指南

## 概述

- **DAG名称**：${DAG_NAME}
- **节点数（Tool数）**：${NODE_COUNT}个
- **边数**：${EDGE_COUNT}条
- **起始节点**：${START_NODES}
- **终止节点**：${END_NODES}

---

## DAG组建注意事项

${DAG_CONSTRUCTION_NOTES}

---

## DAG结构图

```mermaid
flowchart TD
${MERMAID_DAG_DEFINITION}
```

---

## 决策/循环判断信号规范（必须）

> 本节用于承接 `Tool输入输出匹配指南` 中的“最小化补充信号”定义。
>
> **硬约束**：
> - 本指南中不得出现 `Unknown / TODO` 清单或“待确认”占位内容
> - 循环/分支边的条件必须引用下表中的有限枚举信号（不得使用自然语言条件）

${DECISION_SIGNAL_SPECS}

---

## 边的生成规则

### 核心原则：输出-输入匹配

```
如果 Tool A 的输出包含实体类型 E
且 Tool B 的输入包含实体类型 E
则生成边 Tool A → Tool B
```

### 状态匹配规则

同一实体类型可能有多个状态，匹配时需要考虑状态一致性：

| 输出状态 | 输入状态 | 是否匹配 |
| :------- | :------- | :------- |
${STATE_MATCHING_RULES_TABLE}

---

## 特殊结构处理

### 循环结构

${LOOP_STRUCTURE_HANDLING}

### 条件分支

${CONDITIONAL_BRANCH_HANDLING}

### 并行结构

${PARALLEL_STRUCTURE_HANDLING}

---

## 边的完整清单

### 按源节点分组

${EDGES_BY_SOURCE}

### 边的JSON格式

```json
{
  "edges": [
${EDGES_JSON_FORMAT}
  ]
}
```

---

## DAG验证规则

### 1. 连通性验证

- [ ] 不存在孤立节点（除起始节点和终止节点外）
- [ ] 所有节点都可以从起始节点到达

### 2. 无环验证

- [ ] 除显式标注的循环边外，不存在环

### 3. 输入完整性验证

- [ ] 每个Tool的所有输入都有来源（前置Tool的输出或外部输入）

### 4. 输出使用验证

- [ ] 每个Tool的输出都被使用（被下游Tool消费或作为最终输出）

---

## 子产线隔离检查

${SUBLINE_ISOLATION_CHECK}

---

## DAG统计信息

| 统计项 | 值 |
| :----- | :- |
| 节点数 | ${NODE_COUNT} |
| 边数 | ${EDGE_COUNT} |
| 起始节点数 | ${START_NODE_COUNT} |
| 终止节点数 | ${END_NODE_COUNT} |
| 最大深度 | ${MAX_DEPTH} |
| 最大并行度 | ${MAX_PARALLELISM} |
| 循环数 | ${LOOP_COUNT} |

---

## 常见错误检查清单

- [ ] 共享资源的边是否完整生成到所有下游Tool
- [ ] 循环边是否正确标注
- [ ] 并行结构的边是否完整（两条子产线）
- [ ] 实体状态是否正确匹配
- [ ] 子产线之间是否有错误的交叉边
