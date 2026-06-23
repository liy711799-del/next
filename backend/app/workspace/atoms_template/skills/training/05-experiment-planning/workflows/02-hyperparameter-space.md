# Workflow 02: 超参搜索空间设计 (Hyperparameter Space Design)

> 为分层策略中每层涉及的每个模型定义独立的超参搜索空间，包含搜索范围、采样策略、推荐搜索组数。

## 前置依赖

- `lab/planning/layered_strategy_draft.json`（Workflow 01 分层策略草稿）
- `products/experiments/experiment_plan.md`（Workflow 01 分层策略摘要）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含默认超参）
- `products/reports/baseline_report.md`（Phase 2 基线定义，含可学性评分）
- `products/reports/data_profile_report.md`（Phase 1 数据画像，含样本数 N）

## 执行步骤

### Step 1: 确定模型列表

从 Workflow 01 的分层策略中提取所有涉及的模型：

| 模型 | 来源层 | 角色 | 是否含超参搜索 |
|------|--------|------|--------------|
| linear_regression | Layer 1 | baseline | 否（无超参或固定） |
| mlp | Layer 1, 3, 5 | main | 是（Layer 5 精调） |
| xgboost | Layer 1, 3, 5 | main | 是（Layer 5 精调） |
| lstm | Layer 3, 5 | exploratory | 是（Layer 5 精调） |
| tcn | Layer 3, 5 | exploratory | 是（Layer 5 精调） |
| itransformer | Layer 3, 5 | exploratory | 是（Layer 5 精调） |

**规则**：
- 基线模型（Dummy/Linear）通常无超参搜索空间，使用固定默认值
- 主力模型（XGBoost/RF）在 Layer 1 使用默认超参，在 Layer 5 有搜索空间
- 探索模型（DL）在 Layer 3 使用默认超参，在 Layer 5 有搜索空间

### Step 2: 为每个模型定义超参搜索空间

根据模型类型和数据规模，定义搜索空间：

#### 2.1 树模型（XGBoost / LightGBM / CatBoost / RandomForest）

| 超参 | 搜索范围 | 采样策略 | 说明 |
|------|---------|---------|------|
| n_estimators | [50, 100, 200] | Grid | 树数量 |
| max_depth | [3, 5, 7] | Grid | 树深度，N < 1K 时限制 ≤ 5 |
| learning_rate | [0.01, 0.05, 0.1] | Grid | 学习率 |
| subsample | [0.7, 0.8, 0.9] | Grid | 行采样比例 |
| colsample_bytree | [0.6, 0.8, 1.0] | Grid | 列采样比例 |
| min_child_weight | [1, 3, 5] | Grid | 最小叶子权重（XGBoost） |
| reg_alpha | [0, 0.01, 0.1] | Grid | L1 正则 |
| reg_lambda | [0, 0.1, 1.0] | Grid | L2 正则 |

**推荐搜索组数**：
- N < 1K：3^3 = 27 组（固定前 3 个关键超参，其余固定）
- 1K-50K：3^4 = 81 组（前 4 个关键超参）
- > 50K：Random Search，50 组

#### 2.2 线性模型（LogisticRegression / Ridge / Lasso）

| 超参 | 搜索范围 | 采样策略 | 说明 |
|------|---------|---------|------|
| C / alpha | [0.01, 0.1, 1.0, 10.0] | Grid | 正则强度 |
| penalty | [l1, l2, elasticnet] | Grid | 正则类型 |
| max_iter | [1000] | Fixed | 最大迭代 |

**推荐搜索组数**：4 × 3 = 12 组

#### 2.3 深度学习模型（MLP / LSTM / TCN / Transformer）

| 超参 | 搜索范围 | 采样策略 | 说明 |
|------|---------|---------|------|
| hidden_size / hidden_layers | [[32], [64], [64,32], [128,64]] | Grid | 网络结构 |
| learning_rate | [1e-4, 5e-4, 1e-3] | Grid | 学习率 |
| dropout | [0.1, 0.2, 0.3] | Grid | Dropout 比例 |
| batch_size | [16, 32, 64] | Grid | 批次大小 |
| weight_decay | [0, 1e-4, 1e-3] | Grid | 权重衰减 |
| activation | [ReLU, GELU, SiLU] | Grid | 激活函数 |
| num_layers (RNN/Transformer) | [1, 2, 3] | Grid | 层数 |
| n_heads (Transformer) | [2, 4, 8] | Grid | Attention 头数 |

**推荐搜索组数**：参见 Step 3 的「数据规模 → 最大搜索组数」表格，DL 模型遵循同一规则。

### Step 3: 基于数据规模调整搜索空间

根据 `data_profile_report.md` 中的 `n_samples` 调整：

| 数据规模 | 搜索空间调整 | 推荐采样策略 | 最大搜索组数 |
|---------|------------|------------|------------|
| N < 500（极小样本） | 仅搜索学习率 + 正则强度 | Grid（3×3=9 组） | 9 |
| 500 ≤ N < 1K | 关键超参 3 值 Grid | Grid | 27 |
| 1K ≤ N < 50K | 关键超参 3-4 值 Grid | Grid / Random（20 组） | 81 |
| 50K ≤ N < 500K | 超参 3-5 值 Grid | Random（30 组） | 125 |
| N ≥ 500K | 超参 5 值 Grid | Random（50 组） | 200 |

**防过拟合规则**：
- N/p < 10 时（样本数/特征数比）：限制 max_depth ≤ 3、增大正则强度
- N < 500 时：排除所有超过 2 层的 DL 模型搜索
- learnability_score < 40 时：搜索空间收紧到 3^2 = 9 组

### Step 4: 生成超参搜索空间 JSON

输出到 `experiment_plan.json` 的 `hyperparameter_spaces` 字段：

```json
{
  "hyperparameter_spaces": {
    "xgboost": {
      "search_strategy": "random",
      "n_trials": 20,
      "space": {
        "n_estimators": {"type": "categorical", "values": [50, 100, 200]},
        "max_depth": {"type": "categorical", "values": [3, 5, 7]},
        "learning_rate": {"type": "categorical", "values": [0.01, 0.05, 0.1]},
        "subsample": {"type": "categorical", "values": [0.7, 0.8, 0.9]},
        "colsample_bytree": {"type": "categorical", "values": [0.6, 0.8, 1.0]},
        "reg_alpha": {"type": "categorical", "values": [0, 0.01, 0.1]},
        "reg_lambda": {"type": "categorical", "values": [0, 0.1, 1.0]}
      },
      "fixed_params": {
        "objective": "reg:squarederror",
        "random_state": 42,
        "n_jobs": -1
      },
      "data_scale_adjustment": "N=${N}, search restricted to 3 key params, 20 random trials"
    },
    "mlp_pytorch": {
      "search_strategy": "random",
      "n_trials": 15,
      "space": {
        "hidden_layers": {"type": "categorical", "values": [[32], [64], [64, 32], [128, 64]]},
        "learning_rate": {"type": "categorical", "values": [1e-4, 5e-4, 1e-3]},
        "dropout": {"type": "categorical", "values": [0.1, 0.2, 0.3]},
        "batch_size": {"type": "categorical", "values": [16, 32, 64]},
        "weight_decay": {"type": "categorical", "values": [0, 1e-4, 1e-3]},
        "activation": {"type": "categorical", "values": ["ReLU", "GELU", "SiLU"]}
      },
      "fixed_params": {
        "max_epochs": 100,
        "early_stopping_patience": 15,
        "optimizer": "AdamW",
        "lr_scheduler": "CosineAnnealing",
        "seed": 42
      }
    }
  }
}
```

### Step 5: 填写超参搜索空间摘要

在 `experiment_plan.md` 中生成人类可读的摘要：

```markdown
## 超参搜索空间

### XGBoost（Random Search, 20 组）
| 超参 | 候选值 | 采样方式 |
|------|--------|---------|
| n_estimators | [50, 100, 200] | 均匀随机 |
| max_depth | [3, 5, 7] | 均匀随机 |
| learning_rate | [0.01, 0.05, 0.1] | 均匀随机 |
...

### MLP/PyTorch（Random Search, 15 组）
...
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 超参搜索空间设计结果（中间产物） | 写入 `lab/planning/layered_strategy_draft.json` 的 `hyperparameter_spaces` 字段 | lab |
| 超参搜索空间摘要（人类可读） | 写入 `products/experiments/experiment_plan.md` 的"超参搜索空间"章节 | products |

## 闸门确认 (Gate Check)
- [ ] `lab/planning/layered_strategy_draft.json` 的 `hyperparameter_spaces` 字段已写入，`products/experiments/experiment_plan.md` 已写入超参搜索空间章节
- [ ] 分层策略涉及的所有模型（排除基线 Dummy/Linear）均已定义超参搜索空间：树模型（n_estimators/max_depth/lr/subsample/colsample_bytree/reg_alpha/reg_lambda）、线性模型（C-alpha/penalty）、DL 模型（hidden_dims/lr/dropout/batch_size/weight_decay/activation）
- [ ] 搜索空间已按数据规模调整（N<500→max 9 组，500-1K→27 组，1K-50K→81 组，50K-500K→125 组，≥500K→200 组）
- [ ] 防过拟合规则已应用：N/p<10 时限制 max_depth≤3，N<500 时排除 2 层以上 DL，learnability_score<40 时收紧到 9 组
- [ ] 每个模型的 `fixed_params` 已填写（objective/random_state/n_jobs 等固定值）
- [ ] 可进入下一 Workflow
