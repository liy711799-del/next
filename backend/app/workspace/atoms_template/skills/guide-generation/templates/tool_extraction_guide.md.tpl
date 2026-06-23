# ${PROJECT_NAME}Tool抽取指南

## 概述

- **Tool数目**：${TOOL_COUNT}个
- **并行结构**：${PARALLEL_STRUCTURE_DESC}
- **循环结构**：${LOOP_STRUCTURE_DESC}

### Tool抽取注意事项

${TOOL_EXTRACTION_NOTES}

---

## DAG结构图

> 描述了Tool之间的数据流依赖关系

```mermaid
flowchart TD
${MERMAID_DAG_DEFINITION}
```

---

## 业务流程完整描述

${BUSINESS_FLOW_DESCRIPTION}

---

## 详细Tool节点说明

### 阶段1：${STAGE_1_NAME}

${STAGE_1_TOOLS}

### 阶段2：${STAGE_2_NAME}

${STAGE_2_TOOLS}

### 阶段3：${STAGE_3_NAME}

${STAGE_3_TOOLS}

---

## Tool定义格式说明

每个Tool应包含以下信息：

### Tool定义模板

```yaml
Tool名称: ${TOOL_NAME_EXAMPLE}
Tool ID: ${TOOL_ID_EXAMPLE}
类型: 规则引擎 | LLM可训练
输入:
  - 实体类型1（状态说明）
  - 实体类型2（状态说明）
输出:
  - 实体类型1（状态说明）
功能: 简要描述Tool的业务功能
说明: 补充说明（如适用）
```

### Tool类型说明

| 类型 | 特征 | 典型场景 |
| :--- | :--- | :------- |
| **规则引擎** | 确定性逻辑，无需学习 | 数据读取、标准匹配、简单计算 |
| **LLM可训练** | 复杂决策，可优化 | 优化计算、质量判断、预测推理 |

---

## 命名规范

### Tool命名结构

```
[前缀][层级标识][设备标识]<业务操作名称>
```

| 组成部分 | 说明 | 示例 |
| :------- | :--- | :--- |
| 前缀 | 固定前缀 | ${TOOL_PREFIX} |
| 层级标识 | 层级编号 | ${LEVEL_IDENTIFIER_EXAMPLE} |
| 设备标识 | 设备编号（仅设备级Tool） | ${DEVICE_IDENTIFIER_EXAMPLE} |
| 业务操作名称 | 描述Tool执行的业务操作 | ${OPERATION_NAME_EXAMPLE} |

### 占位符替换规则

在实际抽取时，模板中的变量需要替换为具体值：

${PLACEHOLDER_REPLACEMENT_RULES}

**重要约束**：抽取结果中不能出现模板变量，必须替换为具体值。

---

## 输入输出与实体类型匹配

Tool的输入输出必须与实体抽取指南中定义的实体类型完全匹配：

### 实体类型引用清单

${ENTITY_TYPE_REFERENCE_LIST}

### 实体状态说明

同一实体类型在不同阶段可能有不同状态，通过状态描述区分：

${ENTITY_STATE_EXAMPLES}

---

## Tool清单汇总

| 序号 | Tool名称 | 类型 | 输入实体数 | 输出实体数 |
| :--- | :------- | :--- | :--------- | :--------- |
${TOOL_SUMMARY_TABLE}
