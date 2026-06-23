# Workflow 05: 实验计划方案组装 (Plan Assembly)

> 将 Workflow 01-04 的分层策略、超参空间、评估指标、决策闸门、基础设施规划组装为完整的 experiment_plan.json 和 experiment_plan.md。

## 前置依赖

- `lab/planning/layered_strategy_draft.json`（Workflow 01-04 完整分层策略草稿，含所有字段）
- `products/experiments/experiment_plan.md`（Workflow 01-04 各章节摘要，逐步追加写入）

## 执行步骤

### Step 1: 组装 experiment_plan.json

将 `layered_strategy_draft.json` 中的所有内容组装为最终的 `experiment_plan.json`，完整结构如下：

```json
{
  "metadata": {
    "project_name": "${PROJECT_NAME}",
    "task_type": "${TASK_TYPE}",
    "data_modality": "${MODALITY}",
    "target_column": "${TARGET_COL}",
    "n_samples": ${N},
    "n_raw_features": ${P_RAW},
    "n_expected_features": [${P_MIN}, ${P_MAX}],
    "learnability_score": ${SCORE},
    "created_at": "${ISO_TIMESTAMP}",
    "skill_version": "experiment-planning-v3.0",
    "data_sha256": {
      "train": "${TRAIN_SHA256}",
      "val": "${VAL_SHA256}",
      "test": "${TEST_SHA256}"
    },
    "random_seed": ${SEED}
  },

  "experiment_strategy": {
    "type": "layered_sequential",
    "description": "分层递进实验策略：每层只改变一组变量，选出最优后固定，再进入下一层。逐步缩小搜索空间。",
    "total_layers": 5,
    "total_estimated_experiments": 40,
    "layers": [
      {
        "layer_id": 1,
        "name": "信号可学性验证",
        "description": "...",
        "layer_type": "signal_validation",
        "fixed_configs": {},
        "sub_layers": [],
        "variables": [...],
        "experiments": [...],
        "decision_gate": {...}
      },
      {
        "layer_id": 2,
        "name": "特征工程策略确定",
        "description": "...",
        "layer_type": "fe_optimization",
        "fixed_configs": {
          "model": "layer_1_best_model",
          "target_form": "T-A2",
          "input_window": 60,
          "output_window": 30,
          "feature_set": "F-S3"
        },
        "sub_layers": [
          {
            "sub_layer_id": "2a",
            "name": "FE 策略对比",
            "variable": "fe_strategy",
            "values": [...],
            "fixed": "Layer 1 最优模型",
            "decision_rule": "差异 < 0.02 保留当前"
          },
          ...
        ],
        "experiments": [...],
        "decision_gate": {...}
      },
      ...
    ]
  },

  "decision_gates": [
    {
      "layer_id": 1,
      "pass_criteria": {...},
      "fallback_action": {...}
    },
    ...
  ],

  "hyperparameter_spaces": {
    "xgboost": {
      "search_strategy": "random",
      "n_trials": 20,
      "space": {...},
      "fixed_params": {...}
    },
    "mlp": {
      "architecture_file": "lab/scripts/architecture_code_mlp.py",
      "architecture_type": "MLP",
      "total_parameters": 15000,
      "requires_gpu": false,
      "search_strategy": "random",
      "n_trials": 15,
      "space": {
        "hidden_dims": [[64, 32], [128, 64], [128, 64, 32], [256, 128, 64]],
        "dropout_rate": {"min": 0.1, "max": 0.3, "step": 0.05},
        "batch_size": {"choices": [32, 64, 128]},
        "learning_rate": {"min": 1e-4, "max": 1e-2, "log": true},
        "optimizer": {"choices": ["adam", "adamw"]},
        "weight_decay": {"min": 1e-5, "max": 1e-3, "log": true}
      },
      "fixed_params": {
        "epochs": 100,
        "early_stopping_patience": 15,
        "monitor": "val_loss",
        "activation": "relu",
        "normalization": "batchnorm"
      }
    },
    "lstm": {
      "architecture_file": "lab/scripts/architecture_code_lstm.py",
      "architecture_type": "LSTM",
      "total_parameters": 50000,
      "requires_gpu": true,
      "search_strategy": "random",
      "n_trials": 15,
      "space": {
        "hidden_size": {"choices": [32, 64, 128]},
        "num_layers": {"choices": [1, 2]},
        "dropout_rate": {"min": 0.1, "max": 0.3, "step": 0.05},
        "batch_size": {"choices": [32, 64]},
        "learning_rate": {"min": 1e-4, "max": 1e-2, "log": true}
      },
      "fixed_params": {
        "epochs": 100,
        "early_stopping_patience": 15,
        "monitor": "val_loss",
        "bidirectional": false,
        "optimizer": "adam"
      }
    },
    ...
  },

  "evaluation_metrics": {
    "task_type": "...",
    "primary_metric": "...",
    "secondary_metrics": [...],
    "metric_definitions": {...},
    "baseline_metrics": {...}
  },

  "task_specific_configs": {
    "imbalance": {"triggered": true/false, "config": {...}},
    "time_series": {"triggered": true/false, "config": {...}},
    "small_sample": {"triggered": true/false, "config": {...}},
    "interpretability": {"triggered": true/false, "config": {...}},
    "latency": {"triggered": true/false, "config": {...}}
  },

  "infrastructure_plan": {
    "execution_priority": [...],
    "total_estimated_experiments": 40,
    "total_estimated_time": {...},
    "gpu_requirements": {...},
    "cpu_requirements": {...}
  },

  "data_contract": {
    "input_spec": {
      "raw_data_dir": "input/raw/",
      "train_file": "train.csv",
      "val_file": "val.csv",
      "test_file": "test.csv",
      "feature_list": "通过 fe_report.md 中的特征列表"
    },
    "output_spec": {
      "metrics_dir": "lab/experiments/{exp_id}/",
      "model_file": "best_model.pkl / best_model.pth",
      "pipeline_file": "feature_pipeline.pkl",
      "log_file": "train.log"
    },
    "feature_alignment": "所有实验组必须使用 fe_report.md 中定义的列名和顺序"
  }
}
```

### Step 2: 组装 experiment_plan.md

将 Workflow 01-04 逐步写入的摘要章节组装为完整的 `experiment_plan.md`，结构如下：

```markdown
# 实验计划方案（Experiment Plan）

## 0. 基本信息
- 项目名、任务类型、数据模态、目标列
- 样本数、特征数、可学性评分
- 创建时间、Skill 版本

## 1. 分层实验策略
### Layer 1: 信号可学性验证
- 固定配置、变量、实验组、通过条件、回退路径
### Layer 2: 特征工程策略确定
- 固定配置、子层 2a/2b/2c（可选）、实验组、通过条件、回退路径
### Layer 3: 模型架构确定
...
### Layer 4: 训练策略确定
...
### Layer 5: 超参精调
...

## 1.1 搜索空间收缩路径（新增）
### 收缩漏斗

```
L1: 信号可学性验证
    {L1_models}模型 × {N_fe}FE × 默认超参 = {n_l1} 组实验    100%（起点）
    ↓ 选出最优 model
L2: 特征工程策略确定
    1模型 × {N_fe}FE × 默认超参 = {n_l2} 组实验     {pct_l2}%（缩小 {100-pct_l2}%）
    ↓ 选出最优 FE
L3: 模型架构确定
    1模型 × 1FE × {N_arch}架构 × {N_window}窗口 = {n_l3} 组  {pct_l3}%
    ↓ 选出最优架构
L4: 训练策略确定
    固定全部 × {N_loss}损失 × {N_opt}优化器 = {n_l4} 组   {pct_l4}%
    ↓ 选出最优训练策略
L5: 超参精调
    固定全部 × {n_trials}组Random Search          {n_l5} 组   {pct_l5}%
    ↓
    ★ 最终唯一配置（1 组）
```

### 各层搜索空间量化

| 层级 | 层名 | 搜什么变量 | 固定什么 | 预计实验数 | 占总量 | 说明 |
|------|------|-----------|---------|-----------|--------|------|
| L1 | 信号可学性验证 | model, fe_strategy | — | {n_l1} | 100%（起点） | 从模型池筛选代表，验证信号存在性 |
| L2 | 特征工程策略确定 | fe_strategy | model | {n_l2} | {pct_l2}% | 每个FE是预处理+编码+特征的整体打包 |
| L3 | 模型架构确定 | architecture, window | model, fe | {n_l3} | {pct_l3}% | 仅DL模型搜索，非DL模型跳过 |
| L4 | 训练策略确定 | loss, optimizer, lr_scheduler | model, fe, arch, window | {n_l4} | {pct_l4}% | 非DL仅搜loss |
| L5 | 超参精调 | 细粒度超参（{n_trials}组） | 全部上游 | {n_l5} | {pct_l5}% | 最终筛选 |

> **注**：L3/L4 实验数可能比 L2 多，是因为单变量组合展开（如 4架构×3窗口=12），但搜索空间维度从"模型×FE"（2维自由）降到"架构×窗口"（模型和FE已固定），实际搜索空间大幅缩小。

### 搜索空间总量对比
- 如果不分层、全量组合搜索：**{N_models} × {N_fe} × {N_arch} × {N_window} × {N_loss} × {N_opt} × {n_trials} = {total_combos} 组**
- 采用分层递进策略后：**{n_l1} + {n_l2} + {n_l3} + {n_l4} + {n_l5} = {total_layered} 组**
- **缩减率：{reduction_rate}%**（{total_layered} / {total_combos}）

### 实际执行追踪（执行后由 Orchestrator 回填）

> 以下表格在 Phase 8 每层执行后由 Orchestrator 自动更新，数据来源：`lab/experiments/narrowing_tracking.json`

| 层级 | 计划实验数 | 实际执行 | 跳过 | 失败 | 最优实验 | 主指标值 | 偏差状态 | 置信度 |
|------|-----------|---------|------|------|---------|---------|---------|--------|
| L1 | {n_l1} | — | — | — | — | — | 待执行 | — |
| L2 | {n_l2} | — | — | — | — | — | 待执行 | — |
| L3 | {n_l3} | — | — | — | — | — | 待执行 | — |
| L4 | {n_l4} | — | — | — | — | — | 待执行 | — |
| L5 | {n_l5} | — | — | — | — | — | 待执行 | — |

**整体置信度**：待执行（所有层完成后评估：high = 无偏差 / medium = 部分偏差但不影响决策 / low = 关键实验缺失）

## 2. 超参搜索空间
### XGBoost（Random Search, 20 组）
...
### MLP/PyTorch（Random Search, 15 组）
- 架构文件: `lab/scripts/architecture_code_mlp.py`
- 架构类型: MLP, 层数: 3, 隐藏维度: [128, 64, 32]
- 参数量: ~15K, GPU 需求: 否
- 搜索范围: hidden_dims, dropout_rate, batch_size, learning_rate
...
### LSTM/PyTorch（Random Search, 15 组）
- 架构文件: `lab/scripts/architecture_code_lstm.py`
- 架构类型: LSTM, 隐藏维度: 64, 层数: 2
- 参数量: ~50K, GPU 需求: 是
- 搜索范围: hidden_size, num_layers, dropout_rate, learning_rate
...

### 2.1 深度学习架构引用
| 模型 | 架构文件 | 架构类型 | 参数量 | GPU 需求 | 训练配置 |
|------|---------|---------|--------|---------|---------|
| MLP | `architecture_code_mlp.py` | DNN (3 层) | ~15K | 否 | lr=1e-3, bs=64, 100 epochs |
| LSTM | `architecture_code_lstm.py` | RNN (2 层) | ~50K | 是 | lr=5e-4, bs=32, 100 epochs |

## 3. 评估指标
### 主指标：R²
...
### 辅指标
...

## 4. 层间决策闸门
### Layer 1
...
### Layer 2
...
...

## 5. 任务自适应配置
| 配置项 | 是否触发 | 说明 |
|--------|---------|------|
| 类别不平衡 | true/false | ... |
...

## 6. 基础设施规划
### 资源需求估算
...
### GPU 需求
...
### 并行策略
...

## 7. 数据契约
### 输入规范
...
### 输出规范
...
### 特征列对齐要求
...
```

### Step 3: 输出最终文件

| 文件 | 路径 | 类型 |
|------|------|------|
| experiment_plan.json | `products/experiments/experiment_plan.json` | products |
| experiment_plan.md | `products/experiments/experiment_plan.md` | products |

### Step 4: 最终验证

在输出前，执行以下验证：

| 验证项 | 检查方法 | 预期结果 |
|--------|---------|---------|
| JSON 格式正确 | `json.loads()` 解析 | 无报错 |
| 实验 ID 唯一性 | 所有 exp_id 不重复 | 无重复 |
| 层间依赖正确 | Layer N 的 fixed_configs 引用 Layer N-1 的结果 | 无循环引用 |
| 决策闸门完整 | 每层都有 pass_criteria + fallback_action | 无遗漏 |
| 超参空间覆盖 | 所有涉及的模型都有搜索空间定义 | 无遗漏 |
| 指标定义完整 | primary + secondary 已定义，每个指标有 range/best/baseline | 无遗漏 |
| 任务自适应配置 | 5 种配置逐项检查并标记 triggered | 无遗漏 |
| 基础设施规划 | 每层有资源估算 + 优先级 + 并行标注 | 无遗漏 |
| 数据契约 | 输入/输出路径 + 特征列对齐已定义 | 无遗漏 |
| DL 架构引用（条件） | `architecture_spec.json` 存在时，每个 DL 模型超参空间包含 `architecture_file`/`architecture_type`/`requires_gpu` | 字段完整 |
| DL 训练配置（条件） | DL 模型超参空间包含 `batch_size`/`epochs`/`early_stopping_patience`/`optimizer`/`learning_rate` | 字段完整 |
| **搜索空间收缩路径** | narrowing_path 数组长度 = total_layers，size_metrics 有具体数值 | 完整 |
| **MD 收缩漏斗章节** | experiment_plan.md 包含 `## 1.1 搜索空间收缩路径` 章节，含漏斗图+量化表+总量对比 | 完整 |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 实验计划 JSON | `products/experiments/experiment_plan.json` | products |
| 实验计划报告 | `products/experiments/experiment_plan.md` | products |

## 闸门确认 (Gate Check)
- [ ] `products/experiments/experiment_plan.json` 已生成且 `json.loads()` 解析无报错
- [ ] `products/experiments/experiment_plan.md` 已生成，包含全部 8 个章节（基本信息、分层实验策略+收缩路径、超参搜索空间、评估指标、层间决策闸门、任务自适应配置、基础设施规划、数据契约）
- [ ] JSON 13 项验证全部通过：实验 ID 唯一性、层间依赖无循环引用、每层 decision_gate 完整（含 pass_criteria+fallback_action）、所有模型有超参空间、指标定义完整（range/best/baseline）、5 种任务自适应配置已检查并标记 triggered、基础设施规划每层有资源估算+优先级+并行标注、数据契约输入/输出路径+特征列对齐已定义
- [ ] search_strategy 收缩路径验证通过：narrowing_path 数组长度=total_layers，size_metrics 有具体数值
- [ ] MD 收缩漏斗章节（`## 1.1 搜索空间收缩路径`）已写入，含漏斗图+量化表+全量组合 vs 分层策略的总量对比+缩减率
- [ ] 若存在 DL 模型：每个 DL 超参空间含 `architecture_file`/`architecture_type`/`requires_gpu`，训练配置含 `batch_size`/`epochs`/`early_stopping_patience`/`optimizer`/`learning_rate`
- [ ] 可进入下一 Workflow
