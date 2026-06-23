# Workflow 03: Layer 1 Experiment Matrix Design

> 为每个候选模型设计初始实验，验证信号可学性。通过门槛后才进入后续精细实验。

## 前置依赖

- `lab/reports/candidate_models.md`（Workflow 02 候选模型清单）
- `products/data/train.csv`、`val.csv`、`test.csv`（Phase 1 切分的原始数据）

## 执行步骤

### Step 1: 实验矩阵设计

为每个候选模型设计 1 个初始实验（Layer 1: 信号可学性验证）：

| 实验编号 | 模型 | 角色 | 关键超参 | 目的 | 预期通过条件 |
|---------|------|------|---------|------|-------------|
| exp_001 | ${MODEL1} | 基线 | ${HPARAMS1} | ${PURPOSE1} | ${THRESHOLD1} |
| exp_002 | ${MODEL2} | 主力 | ${HPARAMS2} | ${PURPOSE2} | ${THRESHOLD2} |
| exp_003 | ${MODEL3} | 主力 | ${HPARAMS3} | ${PURPOSE3} | ${THRESHOLD3} |
| exp_004 | ${MODEL4} | 探索 | ${HPARAMS4} | ${PURPOSE4} | ${THRESHOLD4} |

### Step 2: 默认超参设置（不做精调）

使用模型库中的合理默认超参：

#### 表格模型默认超参

| 模型 | 默认超参 |
|------|---------|
| LogisticRegression | C=1.0, max_iter=1000, solver='lbfgs' |
| Ridge | alpha=1.0 |
| RandomForest | n_estimators=100, max_depth=None, min_samples_split=2 |
| XGBoost | n_estimators=100, max_depth=5, learning_rate=0.1, subsample=0.8 |
| LightGBM | n_estimators=100, max_depth=6, learning_rate=0.1, num_leaves=31 |
| CatBoost | iterations=100, depth=6, learning_rate=0.1, loss_function='Logloss' |
| MLP (sklearn) | hidden_layer_sizes=(64,32), max_iter=1000, alpha=0.001, solver='adam' |
| SVM | C=1.0, kernel='rbf', gamma='scale' |

#### 时序模型默认超参

| 模型 | 默认超参 |
|------|---------|
| ARIMA | order=(1,1,1) |
| SeasonalNaive | season_length=7（日）/ 12（月） |
| LSTM | hidden_size=64, num_layers=2, lr=0.001, epochs=50 |
| TCN | channels=[32,32,32], kernel_size=3, dropout=0.1, epochs=50 |
| iTransformer | d_model=64, n_heads=4, n_layers=2, epochs=50 |
| N-BEATS | stack_types=['trend','seasonality'], n_blocks=2, epochs=50 |

#### 文本模型默认超参

| 模型 | 默认超参 |
|------|---------|
| fastText | dim=100, epoch=5, lr=0.1 |
| BERT-base | pretrained='bert-base', lr=2e-5, epochs=3 |
| RoBERTa-base | pretrained='roberta-base', lr=2e-5, epochs=3 |

#### 图模型默认超参

| 模型 | 默认超参 |
|------|---------|
| GCN | hidden_channels=64, num_layers=2, lr=0.01, epochs=100 |
| GAT | hidden_channels=64, num_heads=4, num_layers=2, lr=0.01, epochs=100 |
| GraphSAGE | hidden_channels=64, num_layers=2, lr=0.01, epochs=100 |

### Step 3: 通过/回退条件定义

根据任务类型定义 Layer 1 实验的门槛：

| 任务类型 | 通过条件 | 回退条件 | 回退动作 |
|---------|---------|---------|---------|
| 二分类 | 任意模型 AUC > 0.55 | 所有模型 AUC ≤ 0.55 | 检查数据质量/目标定义/泄漏 |
| 多分类 | 任意模型 Accuracy > 随机猜测 + 10% | 所有模型 Accuracy ≤ 随机+10% | 检查类别分离度 |
| 回归 | 任意模型 R² > 0.1 | 所有模型 R² ≤ 0.1 | 检查信噪比/目标变换 |
| 聚类 | Silhouette Score > 0.2 | 所有方法 Silhouette ≤ 0.2 | 检查簇结构 |
| 异常检测 | AUC-PR > 随机 + 10% | 所有方法 AUC-PR ≤ 随机+10% | 检查异常定义 |

### Step 4: 评估指标确定

根据任务类型确定评估指标：

| 任务类型 | 主指标 | 辅助指标 | 说明 |
|---------|--------|---------|------|
| 二分类 | AUC-ROC | F1 / Precision / Recall | 类别不平衡时关注 F1 |
| 多分类 | Macro-F1 | Accuracy / Per-class F1 | 关注每类表现 |
| 回归 | R² | MAE / RMSE | RMSE 对离群值敏感 |
| 时序回归 | sMAPE | MASE / RMSE | sMAPE 对尺度不敏感 |
| 聚类 | Silhouette | Calinski-Harabasz / Davies-Bouldin | 多个指标交叉验证 |
| 异常检测 | AUC-PR | F1@top-k / Precision@k | 正样本少时 PR 更可靠 |

### Step 5: 交叉验证策略

| 数据规模 | CV 策略 | Fold 数 | 说明 |
|---------|---------|--------|------|
| N < 5,000 | StratifiedKFold / KFold | 5 | 小数据用 5-fold |
| 5K ≤ N < 50K | StratifiedKFold / KFold | 3 | 中等数据用 3-fold 加速 |
| N ≥ 50K | 单次 train/val 评估 | 1 | 大数据单次评估足够 |
| 时序数据 | TimeSeriesSplit | 3 | 禁止 shuffle |
| 文本/图数据 | 单次 train/val 评估 | 1 | 通常单次评估 |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| Layer 1 实验矩阵 | `products/configs/layer1_experiments.json` | products |
| 实验矩阵报告 | 写入 `lab/reports/model_selection_rationale.md` | lab |

## 闸门确认 (Gate Check)
- [ ] `products/configs/layer1_experiments.json` 已生成，`lab/reports/model_selection_rationale.md` 已写入实验矩阵章节
- [ ] 每个候选模型设计了 1 个 Layer 1 实验（exp_001~exp_{N}），包含模型名、角色、关键超参、目的、预期通过条件
- [ ] 通过/回退条件已按任务类型定义（二分类 AUC>0.55 / 多分类 Accuracy>随机+10% / 回归 R²>0.1 / 聚类 Silhouette>0.2 / 异常检测 AUC-PR>随机+10%）
- [ ] 评估指标已按任务类型确定（主指标+辅指标），CV 策略已按数据规模确定（N<5K→5-fold / 5K-50K→3-fold / ≥50K→单次 / 时序→TimeSeriesSplit）
- [ ] 所有模型使用默认超参（未做精调），默认超参来源为模型库参考表
- [ ] 可进入下一 Workflow
