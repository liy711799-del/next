# 统一执行计划（Unified Plan，训练代码生成版：Workflow 01-03）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：N 个代码包（每个含 train.py + config.json）+ 1 个运行器 + 1 个清单报告 = **2N+2 个产出文件**
> **注意**：本 Skill 只生成代码资产，不执行训练、不产出模型权重。评估代码由 Phase 7（@evaluation-code-gen）负责。

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **数据模态**：${MODALITY}
- **实验总数**：${N_EXPERIMENTS}（N_FE × N_MODELS）
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 输入数据

| 输入 | 路径 | 说明 |
|------|------|------|
| 实验计划 JSON | `products/experiments/experiment_plan.json` | Phase 5 产出，含实验矩阵/超参/指标/基础设施 |
| 实验计划报告 | `products/experiments/experiment_plan.md` | Phase 5 产出，人类可读版 |
| 特征工程报告 | `products/reports/fe_report.md` | Phase 3 产出，含 FE pipeline 路径 |
| 模型选型报告 | `products/reports/model_selection_report.md` | Phase 4 产出，含默认超参 |
| 切分计划 | `products/reports/data_split_plan.md` | Phase 1 产出，含随机种子和 SHA256 |

## 2. 产物分区（必须）

- **lab/**：代码资产
  - `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/`：代码包目录（每个实验一个）
    - `train.py`：训练脚本（内嵌 FE pipeline）
    - `config.json`：实验配置
  - `lab/scripts/experiment_runner.py`：实验运行器
  - `lab/experiments/`：实验状态跟踪
- **products/**：最终交付
  - `products/reports/training_code_manifest.md`：训练代码清单报告

> **注**：`evaluate.py` 由 Phase 7（07_evaluation_code_gen）生成，追加到同一代码包目录。

## 3. 本次将执行的 Workflows

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物 |
|------|----------|------|----------|---------------|
| 01 | `workflows/01-training-skeleton.md` | 为每个实验生成训练脚本 + FE 内嵌 | experiment_plan.json + fe_report | `lab/scripts/exp_*/train.py`（${N_EXPERIMENTS} 个） |
| 02 | `workflows/02-experiment-config.md` | 为每个实验生成配置文件 | wf01 + model_selection | `lab/scripts/exp_*/config.json`（${N_EXPERIMENTS} 个） |
| 03 | `workflows/03-experiment-runner.md` | 生成实验运行器和清单报告 | wf01 + wf02 | `lab/scripts/experiment_runner.py`<br/>`products/reports/training_code_manifest.md` |

## 4. 产出物对照表

### 4.1 Workflow 01（训练脚本骨架 + FE 内嵌）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 01-1 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py` | Yes | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/` | 每个实验一个，内嵌 FE pipeline |

### 4.2 Workflow 02（实验配置生成）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 02-1 | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json` | Yes | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/` | 每个实验一个配置 |

### 4.3 Workflow 03（实验运行器生成）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 03-1 | `lab/scripts/experiment_runner.py` | Yes | `lab/scripts/experiment_runner.py` | 批量执行器 |
| 03-2 | `lab/experiments/experiment_log.csv` | Yes | `lab/experiments/experiment_log.csv` | 状态跟踪模板 |
| 03-3 | `products/reports/training_code_manifest.md` | Yes | `products/reports/training_code_manifest.md` | 训练代码清单报告 |

## 5. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
