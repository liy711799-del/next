# 统一执行计划（Unified Plan，交付产物版：Workflow01-04）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。

## 0. 基本信息

- **项目/系统**：${PROJECT_NAME}
- **最优模型**：${BEST_MODEL}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 前置依赖（来自上游 Skill 的交付物）

- `lab/experiments/exp_XXX/`（后端执行 Phase 6 训练代码后产出的实验结果）
- `lab/experiments/exp_XXX/eval/`（后端执行 Phase 7 评估代码后产出的评估结果）
- `lab/experiments/experiment_log.csv`（后端实验执行日志）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- Phase 1-7 报告（data_profile、correlation、baseline、fe_report、model_selection）
- 最优模型配置及 checkpoints

## 2. 产物分区（必须）

- **lab/**：过程文件/中间产物（临时脚本、中间报告等）
- **products/**：最终交付（训练报告/测试报告/模型卡片/模型版本目录）

## 3. 本次将执行的 Workflows（顺序与原因）

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物（文件） |
|------|----------|------|----------|------------------------|
| 01 | `workflows/01-training-report.md` | ${WHY_WF01} | Phase 7 实验结果 | `products/reports/training_report.md` |
| 02 | `workflows/02-test-report.md` | ${WHY_WF02} | wf01 | `products/reports/test_report.md` |
| 03 | `workflows/03-model-card.md` | ${WHY_WF03} | wf01+wf02 | `products/models/model_v1/model_card.json` |
| 04 | `workflows/04-deliverables-assembly.md` | ${WHY_WF04} | wf01+wf02+wf03 | `products/models/model_v1/` 完整目录<br/>`products/experiments/` 汇总 |

## 4. 产出物对照表（强制，逐条对照 workflow 的 `## 产出物`）

### 4.1 Workflow 01

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 01-1 | `products/reports/training_report.md` | Yes | `products/reports/training_report.md` | 数据概况+模型配置+训练过程+验证表现+实验路径回顾 |

### 4.2 Workflow 02

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 02-1 | `products/reports/test_report.md` | Yes | `products/reports/test_report.md` | 三列对比+基线对比+错误案例分析+置信区间 |

### 4.3 Workflow 03

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 03-1 | `products/models/model_v1/model_card.json` | Yes | `products/models/model_v1/model_card.json` | data/preprocessing/model/performance/reproducibility 五大区块 |

### 4.4 Workflow 04

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|----------|------|
| 04-1 | `products/models/model_v1/model.{pth,pkl}` | Yes | `products/models/model_v1/` | 模型权重 |
| 04-2 | `products/models/model_v1/feature_pipeline.pkl` | Yes | `products/models/model_v1/` | 特征管道 |
| 04-3 | `products/models/model_v1/config.json` | Yes | `products/models/model_v1/` | 完整超参+种子 |
| 04-4 | `products/models/model_v1/inference.py` | Yes | `products/models/model_v1/` | 推理脚本 |
| 04-5 | `products/experiments/experiment_plan.json`（最终版） | Yes | `products/experiments/` | 实验计划汇总 |
| 04-6 | `products/experiments/experiment_log.csv`（最终版） | Yes | `products/experiments/` | 实验日志汇总 |

## 5. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
