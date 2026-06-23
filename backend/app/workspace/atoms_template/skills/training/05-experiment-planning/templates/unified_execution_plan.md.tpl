# 统一执行计划（Unified Plan，实验计划版：Workflow 01-05）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。

## 0. 基本信息

- **项目/系统**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 前置依赖（来自上游 Skill 的交付物）

- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 3-5 组 FE 策略）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含 3-6 个候选模型）
- `products/reports/data_split_plan.md`（Phase 1 切分方案）
- `products/reports/baseline_report.md`（Phase 2 基线定义）
- `products/reports/correlation_report.md`（Phase 2 相关性）
- `products/reports/quality_report.md`（Phase 1 质量评估）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）

## 2. 产物分区（必须）

- **lab/**：过程文件/中间产物（分层策略草稿、中间报告等）
- **products/**：最终交付（experiment_plan.json + experiment_plan.md）

## 3. 本次将执行的 Workflows（顺序与原因）

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物（文件） |
|------|----------|------|----------|------------------------|
| 01 | `workflows/01-layered-strategy-design.md` | 识别任务类型，设计分层策略（层定义 + 子层 + 实验组 + 决策闸门） | 上游全部报告 | `lab/planning/layered_strategy_draft.json` |
| 02 | `workflows/02-hyperparameter-space.md` | 为每层涉及的模型定义独立超参搜索空间 | wf01 | 更新 `layered_strategy_draft.json` 的 `hyperparameter_spaces` |
| 03 | `workflows/03-evaluation-metrics-decision-gates.md` | 定义评估指标体系 + 层间决策闸门 + 基线对比方案 | wf01+02 | 更新 `layered_strategy_draft.json` 的 `evaluation_metrics` 和 `decision_gates` |
| 04 | `workflows/04-infrastructure-priority.md` | 估算资源需求 + 定义执行优先级 + 并行策略 | wf01-03 | 更新 `layered_strategy_draft.json` 的 `infrastructure_plan` |
| 05 | `workflows/05-plan-assembly.md` | 组装最终 experiment_plan.json + experiment_plan.md | wf01-04 | `products/experiments/experiment_plan.json` + `products/experiments/experiment_plan.md` |

## 4. 产出物对照表（强制，逐条对照 workflow 的 `## 产出物`）

### 4.1 Workflow 01

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 01-1 | `lab/planning/layered_strategy_draft.json` | Yes | `lab/planning/` | 分层策略中间产物 |
| 01-2 | `products/experiments/experiment_plan.md`（"分层实验策略"章节） | Yes | `products/experiments/` | 人类可读分层摘要 |

### 4.2 Workflow 02

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 02-1 | `lab/planning/layered_strategy_draft.json`（`hyperparameter_spaces` 字段） | Yes | `lab/planning/` | 追加写入 |
| 02-2 | `products/experiments/experiment_plan.md`（"超参搜索空间"章节） | Yes | `products/experiments/` | 人类可读超参摘要 |

### 4.3 Workflow 03

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 03-1 | `lab/planning/layered_strategy_draft.json`（`evaluation_metrics` + `decision_gates` 字段） | Yes | `lab/planning/` | 追加写入 |
| 03-2 | `products/experiments/experiment_plan.md`（"评估指标"和"层间决策闸门"章节） | Yes | `products/experiments/` | 人类可读摘要 |

### 4.4 Workflow 04

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 04-1 | `lab/planning/layered_strategy_draft.json`（`infrastructure_plan` 字段） | Yes | `lab/planning/` | 追加写入 |
| 04-2 | `products/experiments/experiment_plan.md`（"基础设施规划"章节） | Yes | `products/experiments/` | 人类可读资源估算 |

### 4.5 Workflow 05

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 05-1 | `products/experiments/experiment_plan.json` | Yes | `products/experiments/` | 完整 JSON 实验计划 |
| 05-2 | `products/experiments/experiment_plan.md`（完整组装） | Yes | `products/experiments/` | 完整 Markdown 报告 |

## 5. 分层策略摘要

| 层 | 层名 | 实验数 | 通过条件 | 回退动作 |
|----|------|--------|---------|---------|
| Layer 1 | 信号可学性验证 | 3 | 任意模型 R² > 0.1 / AUC > 0.55 | 检查目标定义/泄漏/时间对齐 |
| Layer 2 | 预处理配置确定 | ~7 | 最优配置 R² > 0.1 | 回退到 Layer 1 重试 |
| Layer 3 | 特征工程确定 | ~5 | 最优配置 R² > 0.1 | 回退到 Layer 2 重试 |
| Layer 4 | 模型架构选型 | ~10 | 最优模型 R² > 0.1 | 回退到 Layer 3 重试 |
| Layer 5 | 超参精调 | 10-15 | 比 Layer 4 提升 > 0.02 | 无回退 |

## 6. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
