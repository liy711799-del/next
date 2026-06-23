---
name: industrial-modeling
description: |
  【全要素建模·执行】Entity/Tool/L1-L2-L3/Gate/BusinessDAG 建模 SOP。适用：guide-generation 任务书就绪后的建模执行。不适用：尚未生成建模指南（用 guide-generation）；仅 Schema 抽取（用 schema-extraction）。
---

# 工业全要素建模 Skill (SOP)

> 本文件是项目级 SOP 的核心载体。当你在对话中通过 `@atoms/skills/industrial-modeling/SKILL.md` 引用本文件时，Agent 将自动学习并遵循以下口径与流程。

## 落盘约定

- **探索脚本**：`lab/scripts/`（数据准备、探针、最小测试）
- **中间笔记**：`lab/knowledge/`（假设、证据草稿，可选）
- **实体定义**：`products/entities/`（实体表、快照 schema）
- **Tool 定义**：`products/tools/`（L1/L2/L3 工具描述与配置）
- **模型产物**：`products/models/`（权重、评估报告）
- **DAG 定义**：`products/dag/`（BusinessDAG）
- **WriteFile 硬约束**：禁止根目录裸文件名；过程写 `lab/`，交付写 `products/`

## 1. 核心口径（A-F，对齐优先级最高）

以下口径具有最高优先级，覆盖任何历史不一致表述：

- **A. Entity.states（状态粒度）**
  - 以属性快照为主；`states` 为 list，每个元素为 `{timestamp, ...所有有价值属性值}`。
  - 不在 raw states 中混入趋势/窗口态（需要时通过 derived_features 派生）。

- **B. Gate（生效阶段与退化策略）**
  - Gate 仅在训练阶段生效。
  - 若训练失败或效果不达标：Tool 必须退化为 **L1 确定性代码 + 固定默认参数 theta_default**。

- **C. L3（不确定性）**
  - L3 使用高斯分布，与 L2 联合训练。
  - 不需要默认对外展示（除非用户明确要求）。

- **D. 参数反演**
  - 暂未固化，等待进一步指令。

- **E. BusinessDAG**
  - 允许有环；用于定义 Tool 的逻辑连接。

- **F. Schema**
  - ProblemModeler/推理引擎接口 schema 已稳定，禁止随意修改。

## 2. 决策树（选择子流程）

根据用户需求选择：
1. **定义新 Entity** → Workflow 1
2. **构建/训练 Tool（L1/L2/L3）** → Workflow 2
3. **探索/分析数据** → Workflow 3

---

## Workflow 1：Entity 定义

1. 识别真实世界对象（如：炉子、炉次、铝液池）。
2. 列出“有价值属性”，确定快照字段集合。
3. 在后端 schema 中落地（Pydantic/JSON），确保 `states` 口径满足 A。
4. 写一个最小脚本或测试：创建实例，追加快照，验证结构正确。

## Workflow 2：Tool 建模与训练（参数驱动）

1. 数据准备：清洗、对齐时间、构造 (S, E, S')。
2. 实现 L1：确定性基线算子 + `theta_default`。
3. 设计 L2/L3：输出 `delta_theta + sigma`（联合训练）。
4. Gate：只在训练评估/优化阶段使用，用统计/报告指导是否退化。
5. 训练与验收：产出模型文件、评估报告、退化策略结论。

## Workflow 3：数据探索

1. 读取数据（尽量用真实样本）。
2. Profiling：缺失值、异常值、分布、关键相关性。
3. 输出可复用结论：为 L1/L2 设计提供证据与假设。

---

## 3. 发布前 Checklist（模板）

- [ ] Entity.states 是否为 list-of-dicts 快照口径？
- [ ] Gate 是否严格限定在训练阶段？
- [ ] 是否存在明确的 L1 + theta_default 退化路径？
- [ ] 是否有最小功能测试用例（先后端 API，后前端联调）？

