# Workflow 02: 按层生成实验配置 (Layer-by-Layer Experiment Config Generation)

> 为当前层的每个代码包生成独立的 config.json 配置文件，放在代码包目录中，包含完整超参、随机种子、数据 SHA256、代码 SHA256、指标追踪、early stopping 参数。

## 前置依赖

- `lab/scripts/exp_*/`（Workflow 01 生成的所有代码包目录）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含实验矩阵、超参搜索空间、评估指标定义）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告，含默认超参）
- `products/reports/data_split_plan.md`（Phase 1 切分计划，含随机种子、数据 SHA256）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 FE pipeline 路径）

## 执行步骤

### Step 1: 确定配置模板

根据模型类型选择配置模板：

| 模型类别 | 配置模板 | 特有字段 | 架构代码来源 |
|---------|---------|---------|-------------|
| 树模型（XGBoost/LGBM/RF） | `experiment_config.json.tpl` | n_estimators, max_depth, learning_rate | 无 |
| 线性模型（LR/Ridge/SVM） | 同上 | C/alpha, penalty, kernel | 无 |
| MLP/PyTorch | 同上 + DL 字段 | hidden_dims, lr, dropout, batch_size, epochs, optimizer | `architecture_code_mlp.py` |
| RNN/LSTM | 同上 + DL 字段 | hidden_size, num_layers, seq_len, bidirectional | `architecture_code_lstm.py` |
| TCN | 同上 + DL 字段 | channels, kernel_size, dropout | `architecture_code_tcn.py` |
| Transformer/BERT | 同上 + DL 字段 | d_model, n_heads, n_layers, lr, warmup_steps | `architecture_code_transformer.py` |

### Step 2: 生成每个实验的 config.json

**配置结构（ML 模型）**：

```json
{
  "experiment_id": "exp_l{LAYER}_{FE_ID}_{MODEL_ID}",
  "model_name": "{MODEL_NAME}",
  "model_params": {
    "param1": "value1",
    "param2": "value2"
  },
  "task_type": "{TASK_TYPE}",
  "fe_strategy": "{FE_STRATEGY}",
  "fe_id": "{FE_ID}",
  "layer_id": "${从 experiment_plan.json 当前层读取}",
  "layer_variables": {
    "${var_name_1}": "${experiment_group[var_name_1]}",
    "${var_name_2}": "${experiment_group[var_name_2]}"
  },
  "raw_data_dir": "input/raw",
  "train_file": "train.csv",
  "val_file": "val.csv",
  "test_file": "test.csv",
  "target_column": "{TARGET_COL}",
  "seed": {RANDOM_SEED},
  "data_sha256": {
    "train": "{TRAIN_SHA256}",
    "val": "{VAL_SHA256}",
    "test": "{TEST_SHA256}"
  },
  "code_sha256": {
    "train_script": "{TRAIN_SCRIPT_SHA256}",
    "evaluate_script": "{EVALUATE_SCRIPT_SHA256}"
  },
  "metrics_to_track": ["{PRIMARY_METRIC}", "{SECONDARY_METRIC_1}", "{SECONDARY_METRIC_2}"],
  "primary_metric": "{PRIMARY_METRIC}",
  "early_stopping": {
    "patience": 15,
    "delta": 0.001,
    "mode": "min",
    "monitor": "val_loss"
  },
  "save_dir": "lab/experiments/exp_l{LAYER}_{FE_ID}_{MODEL_ID}",
  "priority": "{P1/P2/P3/P4}",
  "role": "{baseline/main/exploratory}",
  "notes": "{DESCRIPTION}"
}
```

> **`layer_variables` 说明**：
> - **键名**来自 `experiment_plan.json → experiment_strategy.layers[N].search_space.variables_this_layer`（如 Layer 1 为 `["model", "fe_strategy"]`，Layer 3 为 `["architecture", "input_window", "output_window"]`）
> - **值**来自当前实验组对应的变量值（如 `{"model": "xgboost", "fe_strategy": "e1"}` 或 `{"architecture": "2层/64", "input_window": 60, "output_window": 5}`）
> - 键名和值都不是预设固定的，随层而变化

**配置结构（DL 模型，额外字段）**：

当实验涉及 DL 模型时，config.json 必须包含以下额外字段：

```json
{
  "experiment_id": "exp_l{LAYER_ID}_{FE_ID}_{MODEL_ID}",
  "model_name": "{MODEL_NAME}",
  "layer_id": "${从 experiment_plan.json 当前层读取}",
  "layer_variables": {
    "${var_name}": "${experiment_group[var_name]}"
  },
  "dl_model": {
    "is_dl": true,
    "architecture_inlined": true,
    "_comment": "架构代码已完整内嵌到 train.py 中，不引用外部文件",
    "architecture_type": "MLP/LSTM/TCN/Transformer/GCN",
    "total_parameters": "${生成后计算填入}"
  },
  "requires_gpu": true/false,
  "output_dim": 1,
  "model_params": {
    "hidden_dims": [128, 64, 32],
    "dropout_rate": 0.2,
    "batch_size": 64,
    "epochs": 100,
    "learning_rate": 0.001,
    "optimizer": "adam",
    "weight_decay": 1e-4,
    "early_stopping_patience": 15,
    "gradient_clip": 1.0,
    "architecture_type": "MLP",
    "activation": "relu",
    "normalization": "batchnorm"
  }
}
```

> **注意**：旧版 `architecture_file` 字段已废弃。架构代码在 Phase 6 WF01 生成时已完整内嵌到 train.py 中，config.json 只需标记 `architecture_inlined: true`。

> DL 模型的 `layer_variables` 填充规则与 ML 模型相同：键名来自 `variables_this_layer`，值来自实验组对应变量值。

### Step 3: 模型默认超参参考

根据 model_selection_report.md 中的默认超参生成：

**树模型默认超参**：

| 模型 | 默认超参 |
|------|---------|
| XGBoost | n_estimators=100, max_depth=5, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8 |
| LightGBM | n_estimators=100, max_depth=6, learning_rate=0.1, num_leaves=31, min_child_samples=20 |
| RandomForest | n_estimators=100, max_depth=None, min_samples_split=2, min_samples_leaf=1 |
| CatBoost | iterations=100, depth=6, learning_rate=0.1, loss_function='Logloss' |

**线性模型默认超参**：

| 模型 | 默认超参 |
|------|---------|
| LogisticRegression | C=1.0, max_iter=1000, solver='lbfgs' |
| Ridge | alpha=1.0 |
| SVM | C=1.0, kernel='rbf', gamma='scale' |

**深度学习默认超参**：

| 模型 | 默认超参 |
|------|---------|
| MLP (PyTorch) | hidden_dims=[64,32], lr=0.001, dropout=0.2, batch_size=64, epochs=100, optimizer=adam |
| LSTM | hidden_size=64, num_layers=2, lr=0.001, dropout=0.1, batch_size=32, epochs=100, optimizer=adam |
| TCN | channels=[32,32,32], kernel_size=3, lr=0.001, dropout=0.1, batch_size=64, epochs=100 |
| Transformer | d_model=64, n_heads=4, n_layers=2, lr=1e-4, batch_size=32, epochs=100, warmup_steps=500, optimizer=adamw |
| GCN | hidden_channels=64, num_layers=2, lr=0.01, dropout=0.3, epochs=200 |

### Step 4: 生成配置文件

输出到每个代码包目录中：
- `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/config.json`（每个实验一个，放在代码包根目录）

### Step 5: 代码 SHA256 计算

为每个生成的训练脚本计算 SHA256 并写入 config.json：
```
code_sha256:
  train_script: "sha256_of_exp_l{LAYER}_{FE_ID}_{MODEL_ID}/train.py"
```
> **注意**：evaluate.py 的 SHA256 由 Phase 7（evaluation-code-gen）在生成评估脚本时计算并追加。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 实验配置（每个实验一个） | `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/config.json` | lab |

## 闸门确认 (Gate Check)
- [ ] 当前层每个实验的 `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/config.json` 已生成
- [ ] 每个 config.json 包含必需字段：experiment_id、model_name、model_params、task_type、fe_strategy、layer_id、layer_variables（键名来自 variables_this_layer）、seed、data_sha256（train/val/test）、metrics_to_track、primary_metric、early_stopping、save_dir、priority、role
- [ ] ML 模型使用正确的默认超参（来自 model_selection_report.md 的默认超参表）
- [ ] DL 模型 config.json 额外字段完整：dl_model.is_dl=true、architecture_inlined=true（不含废弃的 architecture_file 外部路径）、requires_gpu、output_dim、model_params 含 hidden_dims/dropout_rate/batch_size/epochs/learning_rate/optimizer/weight_decay/early_stopping_patience/gradient_clip
- [ ] code_sha256 已计算（train_script），evaluate_script 留空待 Phase 7 追加
- [ ] 可进入下一 Workflow
