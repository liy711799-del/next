---
name: training
description: |
  【小模型训练·AutoML 全流程】机器学习/深度学习端到端编排入口。适用：用户要做小模型训练、AutoML、从数据到模型交付的全流程；已有 `input/raw/` 数据且需按 Phase 1–9 顺序执行。不适用：仅探索性数据分析（`exploratory-data-analysis`）；工业全要素建模（`industrial-modeling`）；单次统计验证（`statistical-analysis`）。
version: 1.0
---

# 小模型训练 — Skill 入口 (Training Hub)

本 Skill **不直接执行建模**，是 AutoML 流水线的 Tier-0 入口：帮助你在小模型训练任务中加载编排器与各 Phase 子 Skill，再按 SOP 执行。

## 使用边界

- **适用**：用户要做小模型训练 / AutoML / 端到端建模；数据已在 `input/raw/`；需从数据理解到模型交付的完整流水线；支持断点续跑与分层实验。
- **不适用**：仅做数据初探 → `exploratory-data-analysis`；工业全要素建模 → `industrial-modeling`；单次假设统计验证 → `statistical-analysis`。

## ATOMS 工具与路径映射

- 加载本入口 → `UseSkill('training')`（当前文档）
- 完整编排 SOP → `UseSkill('training', resource='auto-ml-orchestrator/SKILL.md')` 或 `UseSkill('auto-ml-orchestrator')`
- 各 Phase 子 Skill → `UseSkill('<phase-name>')` 或 `UseSkill('training', resource='<subdir>/SKILL.md')`
- 过程产物 → `lab/`；最终交付 → `products/`（禁止 `output/`、`figures/` 等裸前缀）
- 编排状态 → `lab/.orchestrator_state.json`

## Phase 对照表（读完本节后加载对应 Skill）

| Phase | 子目录 | frontmatter `name` | 调用 |
|-------|--------|-------------------|------|
| 编排 | `auto-ml-orchestrator/` | `auto-ml-orchestrator` | `UseSkill('auto-ml-orchestrator')` |
| 1 数据理解 | `01-data-understanding/` | `data-understanding` | `UseSkill('data-understanding')` |
| 2 深层分析 | `02-deep-analysis/` | `deep-analysis` | `UseSkill('deep-analysis')` |
| 3 特征工程 | `03-feature-engineering/` | `feature-engineering` | `UseSkill('feature-engineering')` |
| 4 模型选型 | `04-model-selection/` | `model-selection` | `UseSkill('model-selection')` |
| 5 实验计划 | `05-experiment-planning/` | `experiment-planning` | `UseSkill('experiment-planning')` |
| 6 训练代码 | `06-training-code-gen/` | `training-code-gen` | `UseSkill('training-code-gen')` |
| 7 评估代码 | `07-evaluation-code-gen/` | `evaluation-code-gen` | `UseSkill('evaluation-code-gen')` |
| 8 Workflow 打包 | `08-workflow-packager/` | `workflow-packager` | `UseSkill('workflow-packager')` |
| 9 交付产物 | `09-model-deliverables/` | `model-deliverables` | `UseSkill('model-deliverables')` |

## 推荐执行链（典型 AutoML）

```
UseSkill('auto-ml-orchestrator')   # 加载完整编排 SOP
  → Phase 1–4 串行（数据理解 → 深层分析 → 特征工程 → 模型选型）
  → Phase 5 实验计划
  → Phase 6–7–8 按层循环（训练码 → 评估码 → LaunchPad 提交执行）
  → Phase 9 交付产物
```

## 执行协议

1. 复杂全流程任务：**先 `UseSkill('auto-ml-orchestrator')`**，再 **`CreatePlan`**，每步对应上表中的一个 Phase Skill。
2. 单 Phase 任务：直接 `UseSkill('<phase-name>')` 加载该 Phase 的 SOP。
3. 断点续跑：读取 `lab/.orchestrator_state.json`，从 `current_phase` 继续。
4. 交付前核对 `auto-ml-orchestrator/checklists/orchestrator_readiness.md`。
