# 执行计划：AutoML Pipeline

> 项目: ${project_name}
> 创建时间: ${created_at}
> 编排器: auto-ml-orchestrator v${orchestrator_version}

## 1. Pipeline 概览

本计划涵盖 Phase 0（环境准备）+ Phase 1-9 共 10 个阶段的完整执行流程：

| 阶段 | 名称 | 依赖 | 执行方式 | 关联 Skill |
|------|------|------|---------|-----------|
| Phase 0 | 环境准备与依赖验证 | 无 | 顺序 | auto-ml-orchestrator |
| Phase 1 | 数据理解 | Phase 0 | 顺序 | data-understanding |
| Phase 2 | 深层分析 | Phase 1 | 顺序 | deep-analysis |
| Phase 3 | 特征工程（代码工厂） | Phase 2 | 顺序 | feature-engineering |
| Phase 4 | 模型选型（含 DL 架构设计） | Phase 3 | 顺序 | model-selection |
| Phase 5 | 实验计划设计 | Phase 4 | 顺序 | experiment-planning |
| Phase 6 | 训练代码生成（逐层） | Phase 5 | 层间循环 | training-code-gen |
| Phase 7 | 评估代码生成（逐层） | Phase 6（同层） | 层间循环 | evaluation-code-gen |
| Phase 8 | Workflow 打包提交执行（逐层） | Phase 6/7（同层） | 层间循环 | workflow-packager |
| Phase 9 | 交付产物 | Phase 8 | 顺序 | model-deliverables |

> **层间循环**：Phase 6-7-8 不可分离、不可并行。对每一层依次执行「生成训练码 → 生成评估码 → 打包提交 LaunchPad 执行→收集→层间决策」，决策通过才进入下一层。实验的实际执行由 Phase 8 提交 LaunchPad 完成，编排器不本地运行实验。

## 2. 产物分区

- **lab/**：过程文件、中间产物、脚本、实验配置、日志
- **products/**：最终交付物（报告、模型权重、特征管道、推理脚本、实验计划）
- **lab/experiments/**：LaunchPad 执行后回写的实验产物（metrics、权重、决策、日志）
- 禁止在 `lab/` 中写入最终交付物，禁止在 `products/` 中写入中间产物

## 3. Phase 执行计划

| 顺序 | Phase | 目的 | 前置依赖 | 强制产出物 |
|------|-------|------|---------|-----------|
| 1 | Phase 0 环境准备 | 依赖验证、目录初始化、状态恢复检查 | 无 | `lab/reports/dependencies.md`、`lab/.orchestrator_state.json` |
| 2 | Phase 1 数据理解 | 数据读取、Schema 审计、质量评估、数据切分 | Phase 0 | `products/reports/data_profile_report.md`、`products/reports/schema_report.md`、`products/reports/quality_report.md`、`products/reports/data_split_plan.md`、`products/data/train|val|test.csv` |
| 3 | Phase 2 深层分析 | 相关性、多变量模式、基线定义、可学性评分 | Phase 1 | `products/reports/correlation_report.md`、`products/reports/pattern_report.md`、`products/reports/baseline_report.md` |
| 4 | Phase 3 特征工程 | 多组策略设计 + 代码生成（不执行、不产出数据集） | Phase 2 | `lab/scripts/fe_e*.py`（3-5 组）、`products/reports/fe_report.md` |
| 5 | Phase 4 模型选型 | 任务画像、模型匹配、实验矩阵、选型报告、DL 架构设计 | Phase 3 | `lab/reports/task_profile.md`、`lab/reports/candidate_models.md`、`products/configs/layer1_experiments.json`、`products/reports/model_selection_report.md`、（DL）`lab/reports/architecture_spec.json` + `lab/scripts/architecture_code_*.py` |
| 6 | Phase 5 实验计划 | 分层策略、超参空间、决策闸门、基础设施规划 | Phase 4 | `products/experiments/experiment_plan.json`、`products/experiments/experiment_plan.md` |
| 7 | Phase 6 训练代码（逐层） | 每层每实验组的 train.py + config.json | Phase 5 + 上层结果 | `lab/scripts/exp_l*_*/train.py`、`config.json` |
| 8 | Phase 7 评估代码（逐层） | 每层每实验组的 evaluate/shap/uncertainty | Phase 6（同层） | `lab/scripts/exp_l*_*/evaluate.py`、`shap_analysis.py`、`uncertainty_analysis.py` |
| 9 | Phase 8 打包提交执行（逐层） | 打包 → 提交 LaunchPad → 监控 → 收集 → 层间决策 | Phase 6/7（同层） | `lab/experiments/{exp_id}/`（含 eval/）、`layer_*_decision.json`、`experiment_log.csv` |
| 10 | Phase 9 交付物 | 训练报告、测试报告、模型卡片、交付汇总、复现验证 | Phase 8 | `products/reports/training_report.md`、`products/reports/test_report.md`、`products/models/model_v1/model_card.json`、`products/models/model_v1/model.{pkl,pth}`、`products/models/model_v1/inference.py` |

## 4. 产出物对照表

### Phase 0

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 依赖验证报告 | `lab/reports/dependencies.md` | ☐ |
| 2 | 编排状态文件 | `lab/.orchestrator_state.json` | ☐ |

### Phase 1

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 数据画像报告 | `products/reports/data_profile_report.md` | ☐ |
| 2 | Schema 审计报告 | `products/reports/schema_report.md` | ☐ |
| 3 | 质量评估报告 | `products/reports/quality_report.md` | ☐ |
| 4 | 数据切分策略 | `products/reports/data_split_plan.md` | ☐ |
| 5 | 训练集 | `products/data/train.csv` | ☐ |
| 6 | 验证集 | `products/data/val.csv` | ☐ |
| 7 | 测试集 | `products/data/test.csv` | ☐ |

### Phase 2

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 相关性报告 | `products/reports/correlation_report.md` | ☐ |
| 2 | 多变量模式报告 | `products/reports/pattern_report.md` | ☐ |
| 3 | 基线报告 | `products/reports/baseline_report.md` | ☐ |

### Phase 3

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 特征工程策略代码（3-5 组） | `lab/scripts/fe_e1.py`、`fe_e2.py`… | ☐ |
| 2 | 特征工程报告 | `products/reports/fe_report.md` | ☐ |

### Phase 4

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 任务画像 | `lab/reports/task_profile.md` | ☐ |
| 2 | 候选模型清单 | `lab/reports/candidate_models.md` | ☐ |
| 3 | Layer 1 实验矩阵 | `products/configs/layer1_experiments.json` | ☐ |
| 4 | 模型选型报告 | `products/reports/model_selection_report.md` | ☐ |
| 5 | DL 架构规格（条件） | `lab/reports/architecture_spec.json` | ☐ |
| 6 | DL 网络架构代码（条件） | `lab/scripts/architecture_code_*.py` | ☐ |

### Phase 5

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 实验计划（JSON） | `products/experiments/experiment_plan.json` | ☐ |
| 2 | 实验计划（Markdown） | `products/experiments/experiment_plan.md` | ☐ |

### Phase 6（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 训练脚本 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py` | ☐ |
| 2 | 实验配置 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json` | ☐ |

### Phase 7（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 评估脚本 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/evaluate.py` | ☐ |
| 2 | SHAP 分析脚本 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/shap_analysis.py` | ☐ |
| 3 | 不确定性分析脚本 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/uncertainty_analysis.py` | ☐ |

### Phase 8（逐层）

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 实验执行产物 | `lab/experiments/{exp_id}/`（metrics.json、权重、train.log） | ☐ |
| 2 | 评估产物 | `lab/experiments/{exp_id}/eval/` | ☐ |
| 3 | 层间决策 | `lab/experiments/layer_*_decision.json` | ☐ |
| 4 | 实验日志 | `lab/experiments/experiment_log.csv` | ☐ |

### Phase 9

| # | 产出物 | 路径 | 状态 |
|---|--------|------|------|
| 1 | 训练报告 | `products/reports/training_report.md` | ☐ |
| 2 | 测试报告 | `products/reports/test_report.md` | ☐ |
| 3 | 模型卡片 | `products/models/model_v1/model_card.json` | ☐ |
| 4 | 模型权重 | `products/models/model_v1/model.{pkl,pth}` | ☐ |
| 5 | 特征管道 | `products/models/model_v1/feature_pipeline.pkl` | ☐ |
| 6 | 模型配置 | `products/models/model_v1/config.json` | ☐ |
| 7 | 推理脚本 | `products/models/model_v1/inference.py` | ☐ |
| 8 | 交付自检报告 | `products/reports/deliverables_readiness_report.md` | ☐ |

## 5. 断点续跑

- 编排状态保存在 `lab/.orchestrator_state.json`
- 字段：`completed_phases`（已完成阶段列表，如 `[0,1,2,3,4,5,6,7,8,9]`）、`current_phase`、`status`（running/completed/failed）、`last_updated`（ISO 8601）
- 重启时从第一个未完成的 Phase 继续；Phase 6-7-8 层间循环可从最后一个未通过的 layer 继续

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${date} | ${reviewer} | 通过/需调整 | ${notes} |
