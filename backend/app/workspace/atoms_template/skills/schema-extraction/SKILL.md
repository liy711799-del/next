---
name: schema-extraction
description: |
  【Schema·实体定义抽取】从数据抽取 Entity 定义与 JSON Schema。适用：需要落地 E-MCP 实体结构/schema 时。不适用：完整建模流程（用 industrial-modeling）；连续制造工艺拓扑（用 process-understanding-extraction）。
---

# 实体与 Schema 提取 Skill (SOP)

## 使用边界

- **适用**：从样本数据抽取 Entity 定义、状态快照口径、JSON Schema。
- **不适用**：完整全要素建模执行 → `industrial-modeling`；连续制造工艺拓扑 → `process-understanding-extraction`。

## 1. 核心目标
将非结构化或半结构化数据转化为 ATOMS 标准的 E-MCP 实体定义与 JSON Schema。

## 2. 标准工作流 (Workflow)

1. **实体识别**：
   - 识别物理世界中的主体（Entity），如：熔炼炉、配料单、检测批次。
   - 确定实体的生命周期与状态转移逻辑。

2. **属性定义**：
   - 列出每个实体的静态属性与动态状态（States）。
   - 遵循口径：`states` 为 list-of-dicts 快照。

3. **Schema 落地**：
   - 编写标准的 JSON Schema 或 Pydantic 模型。
   - 确保包含字段描述、类型约束与物理单位。

4. **资产落盘**：
   - **必须**将 Schema 定义写入 `products/extracted/schema.json`。
   - **必须**生成 Mermaid 状态转移图并写入 `products/extracted/state_machine.md`。

## 3. 验收标准
- [ ] Schema 是否符合 E-MCP 规范？
- [ ] 是否有对应的物理单位说明？
- [ ] Mermaid 图是否清晰展示了关键状态节点？
