# 分层策略模板参考手册

> 被 `@experiment-planning` 引用。定义不同任务类型的分层实验策略模板。

## 模板 1: 时序回归 (Time Series Regression)

**适用场景**: 时序数据 + 连续目标变量（如液位预测、温度预测、销量预测）

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 信号可学性验证 | signal_validation | model | — | R² > 0.1 | 3 |
| 2 | 预处理配置确定 | preprocessing | resampling, filtering, outlier_handling | 2a 降采样 → 2b 滤波 → 2c 离群处理 | R² > 0.1 | 7 |
| 3 | 特征工程确定 | feature_engineering | feature_selection, lag_features, derived_features | 3a 特征选择 → 3b 滞后 → 3c 衍生 | R² > 0.1 | 5 |
| 4 | 模型架构选型 | model_architecture | model, target_form, loss_function, prediction_window | 4a 模型 → 4b 目标 → 4c 损失 → 4d 窗口 | R² > 0.1 | 10 |
| 5 | 超参精调 | hyperparameter_tuning | learning_rate, hidden_size, dropout, batch_size | — | 比 Layer 4 提升 > 0.02 | 10-15 |

**Layer 1 变量**: model ∈ [linear_regression, mlp, xgboost]（各选一个代表）
**Layer 2 变量**: resampling ∈ [P-R2, P-R3, P-R4], filtering ∈ [P-F1, P-F2, P-F5], outlier ∈ [P-O1, P-O2, P-O6]
**Layer 3 变量**: feature_set ∈ [F-S1, F-S2, F-S3], lag ∈ [F-L1, F-L2, F-L3]
**Layer 4 变量**: model ∈ [LSTM, TCN, iTransformer, TimeMixer], target ∈ [T-A1, T-A2, T-A3], loss ∈ [L1-MSE, L4-复合, L5-方向], window ∈ [T-H1, T-H2, T-H4]

**特殊配置**:
- `time_series.triggered: true`
- 验证策略: walk-forward validation
- 方向准确率作为辅指标

---

## 模板 2: 表格分类 (Tabular Classification)

**适用场景**: 非时序表格数据 + 离散目标变量（如客户流失预测、疾病诊断）

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 信号可学性验证 | signal_validation | model | — | AUC > 0.55 | 3 |
| 2 | 预处理/编码确定 | preprocessing_encoding | encoding, scaling, outlier_handling | 2a 编码 → 2b 缩放 → 2c 离群处理 | AUC > 0.55 | 7 |
| 3 | 特征选择确定 | feature_selection | feature_selection, feature_interaction | 3a 特征选择 → 3b 交互特征 | AUC > 0.55 | 5 |
| 4 | 模型架构选型 | model_architecture | model, class_weight, threshold | 4a 模型 → 4b 类别权重 → 4c 阈值 | AUC > 0.55 | 8 |
| 5 | 超参精调 | hyperparameter_tuning | learning_rate, max_depth, n_estimators, dropout | — | 比 Layer 4 提升 > 0.02 | 10-15 |

**Layer 1 变量**: model ∈ [logistic_regression, xgboost, mlp]
**Layer 2 变量**: encoding ∈ [one_hot, target_encoding, ordinal], scaling ∈ [standard, minmax, robust]
**Layer 4 变量**: model ∈ [xgboost, lightgbm, random_forest, mlp]

**特殊配置**:
- 类别不平衡时触发 `imbalance` 配置
- 关注 AUC-PR（稀有类别）

---

## 模板 3: 表格回归 (Tabular Regression)

**适用场景**: 非时序表格数据 + 连续目标变量（如房价预测、产量预测）

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 信号可学性验证 | signal_validation | model | — | R² > 0.1 | 3 |
| 2 | 预处理/缩放确定 | preprocessing_scaling | scaling, outlier_handling, transformation | 2a 缩放 → 2b 离群处理 → 2c 变换 | R² > 0.1 | 7 |
| 3 | 特征构造确定 | feature_construction | feature_selection, polynomial, interaction | 3a 特征选择 → 3b 多项式 → 3c 交互 | R² > 0.1 | 5 |
| 4 | 模型架构选型 | model_architecture | model, loss_function | 4a 模型 → 4b 损失函数 | R² > 0.1 | 6 |
| 5 | 超参精调 | hyperparameter_tuning | learning_rate, max_depth, n_estimators | — | 比 Layer 4 提升 > 0.02 | 10-15 |

**Layer 1 变量**: model ∈ [linear_regression, xgboost, mlp]
**Layer 4 变量**: model ∈ [xgboost, lightgbm, random_forest, mlp, svm]

---

## 模板 4: 小样本 (Small Sample, N < 500)

**适用场景**: 样本数 < 500，任何任务类型

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 信号可学性验证 | signal_validation | model | — | R² > 0.1 / AUC > 0.55 | 3 |
| 2 | CV 策略确定 | cv_strategy | cv_method, n_folds | — | 同上 | 3 |
| 3 | 简化模型集对比 | simplified_models | model | — | 同上 | 5 |
| 4 | 超参精调 | hyperparameter_tuning | key_params（仅 2-3 个） | — | 比 Layer 3 提升 > 0.02 | 5-9 |

**特殊配置**:
- `small_sample.triggered: true`
- 搜索空间大幅收紧（最多 9 组）
- 排除超过 2 层的 DL 模型
- 使用 K 折交叉验证代替单次评估

---

## 模板 5: 文本分类/回归 (Text Classification/Regression)

**适用场景**: 文本数据 + 离散/连续目标变量

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 信号可学性验证 | signal_validation | model | — | 取决于任务类型 | 3 |
| 2 | 文本预处理确定 | text_preprocessing | tokenization, max_length, embedding | 2a 分词 → 2b 长度 → 2c 嵌入 | 同上 | 7 |
| 3 | 模型架构选型 | model_architecture | model | — | 同上 | 5 |
| 4 | 超参精调 | hyperparameter_tuning | learning_rate, batch_size, epochs, dropout | — | 比 Layer 3 提升 > 0.02 | 10-15 |

---

## 模板 6: 聚类 (Clustering)

**适用场景**: 无监督学习，发现数据中的自然分组

| 层 | 层名 | 层类型 | 变量 | 子层 | 通过门槛 | 预计实验数 |
|----|------|--------|------|------|---------|-----------|
| 1 | 簇结构验证 | cluster_validation | algorithm | — | Silhouette > 0.2 | 3 |
| 2 | 距离度量确定 | distance_metric | distance, scaling | 2a 距离 → 2b 缩放 | 同上 | 5 |
| 3 | 簇数选择 | n_clusters | k | — | Silhouette 最大 | 5 |
| 4 | 算法对比 | algorithm_comparison | algorithm | — | 同上 | 5 |
| 5 | 超参精调 | hyperparameter_tuning | key_params | — | 比 Layer 4 提升 > 0.02 | 5-10 |

---

## 通用设计原则

### 1. 变量排序规则

同一层内的变量（子层）按**影响大小**排序，影响大的变量优先对比：
- **预处理层**: 降采样 > 滤波 > 离群处理 > 归一化
- **特征层**: 特征选择 > 滞后/交互 > 衍生
- **模型层**: 模型架构 > 目标形式 > 损失函数 > 预测窗口

### 2. 子层决策规则

每个子层选出最优后固定，再进入下一子层：
- **差异 < 0.02（主指标）** → 保留当前/更简单的方案
- **差异 ≥ 0.02** → 选择最优方案
- **全部无改善** → 跳过该子层，保持默认

### 3. 层间决策规则

| 情况 | 动作 |
|------|------|
| 通过 | 固定最优配置，进入下一层 |
| 不通过（首次） | 检查 check_items，修改后重试当前层 |
| 不通过（2 次重试后） | 回退到上一层或终止流水线 |

### 4. 实验编号命名规范

```
exp_l{layer_id}_{variable_value}_{model_name}
示例:
  exp_l1_linear          ← Layer 1, linear regression
  exp_l1_mlp             ← Layer 1, MLP
  exp_l2_r2              ← Layer 2, resampling=P-R2
  exp_l2_f1              ← Layer 2, filtering=P-F1
  exp_l4_lstm            ← Layer 4, LSTM model
  exp_l5_trial_01        ← Layer 5, trial #1
```
