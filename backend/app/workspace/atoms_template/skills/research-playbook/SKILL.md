---
name: research-playbook
description: |
  【调研编排·多阶段任务】标准流程下 Skill 选择指南。适用：任务跨企业预研/工艺/假设/验证多个阶段，或用户意图模糊、不知从何切入。不适用：单一明确任务（直接按外脑索引选对应 Skill，无需读本手册）。
version: 1.0
---

# 调研阶段 Skill 选择手册 (Research Playbook)

本 Skill **不执行具体调研**，只做编排：帮助你在复杂或多阶段任务中选对子 Skill，再按各 Skill 的 SOP 执行。

## 使用边界

- **适用**：用户意图模糊；任务横跨调研→假设→验证；首次接触新行业/新客户；售前多维度预研。
- **不适用**：用户已明确单一任务（如「做企业预研报告」→ 直接 `enterprise-industry-presearch`）；已进入建模/诊断阶段。

## ATOMS 工具与路径映射

- 本 Skill 本身不产生产物；选定子 Skill 后按其映射执行。
- 阶段交接清单 → `checklists/research_handoff.md`

## Skill 选择表（读完本节后 `UseSkill(name)` 加载对应 Skill）

| 用户意图 / 阶段 | 加载 Skill（frontmatter name） | 调用 |
|-----------------|-------------------------------|------|
| 刚接触行业、无切入点 | `scientific-brainstorming` | `UseSkill('scientific-brainstorming')` |
| 企业/行业/售前预研 | `enterprise-industry-presearch` | `UseSkill('enterprise-industry-presearch')` |
| 工艺路线/KPP 深度 | `industrial-process-presearch` | `UseSkill('industrial-process-presearch')` |
| 审查来源/研报可信度 | `scientific-critical-thinking` | `UseSkill('scientific-critical-thinking')` |
| 系统文献综述 | `literature-review` + `paper-lookup` | 两次 `UseSkill` |
| 形成可证伪假设 | `hypothesis-generation` | `UseSkill('hypothesis-generation')` |
| 首次拿到客户数据文件 | `exploratory-data-analysis` | `UseSkill('exploratory-data-analysis')` |
| 统计验证假设 | `statistical-analysis` | `UseSkill('statistical-analysis')` |
| 多方案比选/情景推演 | `what-if-oracle` | `UseSkill('what-if-oracle')` |
| 系统诊断/损失量化 | `diagnosis` | `UseSkill('diagnosis')` |
| 工业数据深度分析 | `data-analysis` | `UseSkill('data-analysis')` |
| 全要素建模指南 | `guide-generation` | `UseSkill('guide-generation')` |

## 推荐阶段链（典型售前调研）

```
brainstorming（可选）
  → enterprise-industry-presearch 或 industrial-process-presearch
  → scientific-critical-thinking（审查关键来源）
  → hypothesis-generation（形成可验证假设）
  → exploratory-data-analysis（若有客户数据）
  → statistical-analysis（验证假设）
  → what-if-oracle（方案比选，可选）
  → diagnosis / data-analysis / guide-generation（进入下游）
```

## 执行协议

1. 用 `ReadFile(limit=10)` 探测目标子 Skill，确认匹配后完整加载。
2. 复杂多阶段任务：**先 `CreatePlan`**，每步对应上表中的一个 Skill 或该 Skill 内的一条 workflow。
3. 交付前核对 `checklists/research_handoff.md`。
