# 执行计划：AutoML Pipeline

> 项目: ${project_name}
> 创建时间: ${created_at}
> 编排器: auto-ml-orchestrator v${orchestrator_version}

## 1. Pipeline 概览

本计划涵盖 Phase 1-9 共 9 个阶段的完整执行流程（环境由系统自动预装，无需 Phase 0）：

| 阶段 | 名称 | 依赖 | 执行方式 | 关联 Skill |
|------|------|------|---------|-----------|
| Phase 1 | 数据理解 | 无 | 顺序 | 01-data-understanding |
| Phase 2 | 深层分析 | Phase 1 | 顺序 | 02-deep-analysis |
| Phase 3 | 特征工程 | Phase 2 | 顺序 | 03-feature-engineering |
| Phase 4 | 模型选型 | Phase 3 | 顺序 | 04-model-selection |
| Phase 5 | 实验计划 | Phase 3+4 | 顺序 | 05-experiment-planning |
| Phase 6 | 训练代码生成 | Phase 5 | 逐层 | 06-training-code-gen |
| Phase 7 | 评估代码生成 | Phase 6 | 逐层 | 07-evaluation-code-gen |
| Phase 8 | Workflow 打包提交执行 | Phase 5+6+7 | 逐层循环 | 08-workflow-packager |
| Phase 9 | 交付产物 | Phase 8 | 顺序 | 09-model-deliverables |

## 2. 产物分区

- **lab/**：过程文件、中间产物、脚本、实验配置、日志
- **products/**：最终交付物（报告、模型权重、特征管道、推理脚本）
- **lab/experiments/**：实验执行产物（metrics.json、模型权重、评估结果）
- 禁止在 `lab/` 中写入最终交付物，禁止在 `products/` 中写入中间产物

## 3. Phase 执行计划

| 顺序 | Phase | 目的 | 前置依赖 | 强制产出物 |
|------|-------|------|---------|-----------|
| 1 | Phase 1 数据理解 | 数据读取、统计画像、Schema 审计、质量评估、数据切分 | 无 | `data_profile_report.md`、`schema_report.md`、`quality_report.md`、`data_split_plan.md` |
| 2 | Phase 2 深层分析 | 相关性分析、多变量模式、泄漏检测、基线定义、可学性评分 | Phase 1 | `correlation_report.md`、`pattern_report.md`、`baseline_report.md` |
| 3 | Phase 3 特征工程 | 多组 FE 策略代码生成（e1~e5）、详细报告 | Phase 2 | `fe_e1.py`~`fe_e5.py`（代码文件）、`fe_report.md`（报告） |
| 4 | Phase 4 模型选型 | 任务画像、模型匹配、候选筛选（3-6 个）、DL 架构设计 | Phase 3 | `task_profile.md`、`candidate_models.md`、`model_selection_report.md`、`model_capability_matrix.md` |
| 5 | Phase 5 实验计划 | 分层实验策略、超参空间、决策闸门、基础设施规划 | Phase 3+4 | `experiment_plan.json`、`experiment_plan.md` |
| 6 | Phase 6 训练代码 | 按层生成训练脚本 + 配置（exp_FE_MODEL/train.py + config.json） | Phase 5 | `lab/scripts/exp_*/train.py`、`lab/scripts/exp_*/config.json` |
| 7 | Phase 7 评估代码 | 按层生成评估脚本（evaluate.py + shap_analysis.py） | Phase 6 | `lab/scripts/exp_*/evaluate.py`、`lab/scripts/exp_*/shap_analysis.py` |
| 8 | Phase 8 打包提交 | 按层打包为 LaunchPad package，提交执行，收集产物 | Phase 5+6+7 | `lab/experiments/exp_*/metrics.json`、`best_model.*`、`layer_*_decision.json` |
| 9 | Phase 9 交付物 | 训练报告、测试报告、模型卡片、可复现性验证 | Phase 8 | `training_report.md`、`test_report.md`、`model_card.json`、`model_v1/` |

## 4. 产出物对照表

### Phase 1

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 数据画像报告 | `products/reports/data_profile_report.md` | ☐ |
| 2 | Schema 审计报告 | `products/reports/schema_report.md` | ☐ |
| 3 | 质量评估报告 | `products/reports/quality_report.md` | ☐ |
| 4 | 数据切分策略 | `products/reports/data_split_plan.md` | ☐ |

### Phase 2

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 相关性报告 | `products/reports/correlation_report.md` | ☐ |
| 2 | 多变量模式报告 | `products/reports/pattern_report.md` | ☐ |
| 3 | 基线报告 | `products/reports/baseline_report.md` | ☐ |

### Phase 3

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 实验代码 e1（保守） | `lab/scripts/fe_e1.py` | ☐ |
| 2 | 实验代码 e2（标准） | `lab/scripts/fe_e2.py` | ☐ |
| 3 | 实验代码 e3（激进） | `lab/scripts/fe_e3.py` | ☐ |
| 4 | 实验代码 e4（模态特化） | `lab/scripts/fe_e4.py` | ☐ |
| 5 | 实验代码 e5（降维特化） | `lab/scripts/fe_e5.py` | ☐ |
| 6 | 特征工程报告 | `products/reports/fe_report.md` | ☐ |

### Phase 4

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 任务画像 | `lab/reports/task_profile.md` | ☐ |
| 2 | 候选模型清单（3-6 个） | `lab/reports/candidate_models.md` | ☐ |
| 3 | 模型选型报告 | `products/reports/model_selection_report.md` | ☐ |
| 4 | 模型能力矩阵 | `products/reports/model_capability_matrix.md` | ☐ |
| 5 | DL 架构代码（若含 DL） | `lab/scripts/architecture_code_*.py` | ☐ |
| 6 | DL 架构规格（若含 DL） | `lab/reports/architecture_spec.json` | ☐ |

### Phase 5

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 实验计划 JSON | `products/experiments/experiment_plan.json` | ☐ |
| 2 | 实验计划报告 | `products/experiments/experiment_plan.md` | ☐ |

### Phase 6（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 训练脚本 | `lab/scripts/exp_l{N}_{FE}_{MODEL}/train.py` | ☐ |
| 2 | 实验配置 | `lab/scripts/exp_l{N}_{FE}_{MODEL}/config.json` | ☐ |

### Phase 7（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 评估脚本 | `lab/scripts/exp_l{N}_{FE}_{MODEL}/evaluate.py` | ☐ |
| 2 | SHAP 分析脚本 | `lab/scripts/exp_l{N}_{FE}_{MODEL}/shap_analysis.py` | ☐ |
| 3 | 不确定性分析脚本 | `lab/scripts/exp_l{N}_{FE}_{MODEL}/uncertainty_analysis.py` | ☐ |

### Phase 8（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | LaunchPad package | `layer_{N}_{name}/` | ☐ |
| 2 | 训练产物 | `lab/experiments/exp_*/metrics.json` | ☐ |
| 3 | 模型权重 | `lab/experiments/exp_*/best_model.*` | ☐ |
| 4 | 评估产物 | `lab/experiments/exp_*/eval/test_metrics.json` | ☐ |
| 5 | 决策结果 | `lab/experiments/layer_{N}_decision.json` | ☐ |
| 6 | 执行记录 | `lab/packaging/layer_{N}_execution_record.json` | ☐ |

### Phase 9

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 训练报告 | `products/reports/training_report.md` | ☐ |
| 2 | 测试报告 | `products/reports/test_report.md` | ☐ |
| 3 | 模型卡片 | `products/models/model_v1/model_card.json` | ☐ |
| 4 | 模型权重 | `products/models/model_v1/best_model.{pkl,pth}` | ☐ |
| 5 | 特征管道 | `products/models/model_v1/feature_pipeline.pkl` | ☐ |
| 6 | 推理脚本 | `products/models/model_v1/inference.py` | ☐ |
| 7 | 交付物自检报告 | `products/reports/deliverables_readiness_report.md` | ☐ |

## 5. 断点续跑

- 编排状态保存在 `lab/.orchestrator_state.json`
- 字段：`completed_phases`（已完成阶段列表）、`status`（running/completed）、`current_layer`（当前执行层号）、`layers_completed`（已执行层号列表）、`last_updated`（ISO 8601）
- 重启时从第一个未完成的 Phase 继续

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${date} | ${reviewer} | 通过/需调整 | ${notes} |
