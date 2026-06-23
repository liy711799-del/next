# 统一执行计划（Unified Plan，模型选型版：Workflow 01-05，WF05 条件执行）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows**。执行第一个 workflow 前必须先让用户确认本 plan。
> **注意**：WF05（DL 网络架构设计）仅在候选模型包含深度学习模型时执行。

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **数据模态**：${MODALITY}
- **样本数 N**：${N}
- **特征数 p**：${P}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 前置依赖

- `products/reports/fe_report.md`（Phase 3 特征工程报告）
- `products/reports/correlation_report.md`（Phase 2 相关性）
- `products/reports/baseline_report.md`（Phase 2 基线/可学性）
- `products/reports/schema_report.md`（Phase 1 Schema 审计）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）

## 2. 产物分区

- **lab/**：过程文件/任务画像/候选清单/DL 架构代码
- **products/**：最终选型报告 + 实验矩阵配置

## 3. 本次将执行的 Workflows

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物 |
|------|----------|------|----------|---------------|
| 01 | `workflows/01-task-profiling.md` | 任务画像与约束分析 | 前置报告 | `lab/reports/task_profile.md` |
| 02 | `workflows/02-model-matching.md` | 模型库匹配与候选筛选 | wf01 | `lab/reports/candidate_models.md` |
| 03 | `workflows/03-experiment-matrix.md` | Layer 1 实验矩阵设计 | wf02 | `products/configs/layer1_experiments.json` |
| 04 | `workflows/04-selection-report.md` | 选型报告生成 | wf03 | `products/reports/model_selection_report.md` |
| 05 | `workflows/05-neural-architecture-design.md` | DL 网络架构设计（条件） | wf02 | `lab/scripts/architecture_code_*.py`<br/>`lab/reports/architecture_spec.json` |

> WF05 触发条件：候选模型中包含深度学习模型（MLP/LSTM/TCN/Transformer/GCN/GAT 等需要自定义 PyTorch `nn.Module` 的模型）。

## 4. 产出物对照表

### 4.1 Workflow 01

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 01-1 | 任务画像 | Yes | `lab/reports/task_profile.md` | 6+ 维度 |

### 4.2 Workflow 02

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 02-1 | 候选模型清单 | Yes | `lab/reports/candidate_models.md` | 3-6 个 |
| 02-2 | 排除模型清单 | Yes | 同上 | 关联约束 |

### 4.3 Workflow 03

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 03-1 | Layer 1 实验矩阵 | Yes | `products/configs/layer1_experiments.json` | 每个候选一个实验 |

### 4.4 Workflow 04

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 04-1 | 模型选型报告 | Yes | `products/reports/model_selection_report.md` | 含候选理由/排除记录/实验矩阵 |

### 4.5 Workflow 05（条件：含 DL 模型时执行）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 05-1 | DL 网络架构代码 | 条件 | `lab/scripts/architecture_code_*.py` | 每个 DL 模型一个 .py |
| 05-2 | DL 架构规格 | 条件 | `lab/reports/architecture_spec.json` | 含层数/参数量/训练配置 |

## 5. 计划确认

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
