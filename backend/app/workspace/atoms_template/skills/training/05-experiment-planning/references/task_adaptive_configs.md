# 任务自适应配置参考指南

> 本文档定义了 5 种任务自适应配置的触发条件、推荐操作和配置参数。

## 1. 类别不平衡 (imbalance)

### 触发条件
- **二分类**: 最大类别占比 > 80%
- **多分类**: 最小类别样本数 < 50 或 类别占比标准差 > 0.15

### 推荐操作
| 操作 | 适用场景 | 实现方式 |
|------|---------|---------|
| SMOTE 重采样 | 连续特征为主 | `imbalanced-learn` 库，k_neighbors=5 |
| ADASYN | 边界样本重要 | `imbalanced-learn` 库 |
| class_weight='balanced' | 所有模型 | sklearn 内置参数 |
| scale_pos_weight | XGBoost/LightGBM | `scale_pos_weight = n_neg / n_pos` |
| Focal Loss | 深度学习 | `gamma=2.0, alpha=0.25` |
| AUC-PR 作为主指标 | 稀有类（< 5%） | 替换 AUC-ROC |

### 额外实验组建议
- 添加 `exp_{FE}_smote_{model}`：SMOTE 重采样 + 原模型
- 添加 `exp_{FE}_cw_{model}`：class_weight balanced + 原模型

---

## 2. 时序数据适配 (time_series)

### 触发条件
- 数据包含时间列（datetime 类型）
- 任务类型为时序预测或时序分类

### 推荐操作
| 操作 | 说明 |
|------|------|
| Walk-Forward 验证 | 初始训练集 60%，每次扩展 10%，共 4 折 |
| 禁止 shuffle | 严格按时间顺序切分 train/val/test |
| 滞后特征优先 | lag_1, lag_2, ..., lag_n 作为高优先级 FE 策略 |
| 滚动窗口统计 | rolling_mean(window=7), rolling_std(window=7) |
| 季节性特征 | hour_of_day, day_of_week, month, is_weekend |
| 方向准确率 | 预测涨跌方向的准确率作为辅指标 |

### Walk-Forward 配置
```yaml
type: walk_forward
initial_train_size: 0.6
step_size: 0.1
n_splits: 4
```

---

## 3. 小样本适配 (small_sample)

### 触发条件
- 样本数 N < 500

### 推荐操作
| 操作 | 说明 |
|------|------|
| K 折交叉验证 | K=5（N=200-500）或 K=10（N<200），stratified |
| 简化搜索空间 | max_trials 缩减至 5-8 组 |
| 排除深度学习 | DL 在 N<500 时极易过拟合 |
| 限制 max_depth | 树模型 max_depth ≤ 3 |
| 正则化增强 | Ridge/Lasso alpha 搜索范围扩大 |
| 特征数约束 | p < N/5，优先特征选择 |

### K 折 CV 配置
```yaml
type: k_fold
n_splits: 5
stratified: true
shuffle: true
random_state: 42
```

---

## 4. 可解释性适配 (interpretability)

### 触发条件
- 用户明确要求可解释性
- 业务场景为医疗、金融审批、风控、合规

### 推荐操作
| 操作 | 说明 |
|------|------|
| 强制包含线性模型 | Ridge / Logistic Regression 必须在候选列表中 |
| 强制包含决策树 | 单棵树（max_depth ≤ 5）必须在候选列表中 |
| SHAP 全局重要性 | 所有树模型配置 SHAP TreeExplainer |
| SHAP 单样本解释 | 为 Top-5 重要特征生成 Waterfall plot |
| SHAP 依赖图 | 特征值 vs SHAP 值散点图，捕捉非线性 |
| 排除黑盒模型 | 排除 MLP、LSTM、Transformer 等（除非性能要求极高） |

### 可解释性等级
| 等级 | 要求 | 允许模型 |
|------|------|---------|
| High | 每个预测必须可解释 | Linear, DecisionTree(max_depth≤5) |
| Medium | 全局可解释即可 | Linear, Tree, XGBoost/RF + SHAP |
| Low | 性能优先 | 所有模型 |

---

## 5. 推理延迟适配 (latency)

### 触发条件
- 用户明确推理延迟要求（如 < 10ms）
- 实时推理场景（在线推荐、实时风控、高频交易）

### 推荐操作
| 操作 | 说明 |
|------|------|
| 轻量模型优先 | 执行优先级中提升 Linear/浅层树 |
| 延迟 benchmark | 每组实验记录推理耗时（1000 样本平均值） |
| 模型大小限制 | 模型文件 < 50MB |
| 树模型剪枝 | XGBoost/RF 限制树数 ≤ 200 |
| DL 量化 | FP16/INT8 量化，减少推理延迟 |
| 模型蒸馏 | 大模型蒸馏为小模型（可选） |

### 延迟 Benchmark 配置
```yaml
measure_inference_time: true
sample_size: 1000
warmup_runs: 100
max_model_size_mb: 50
device: cpu  # 推理通常在 CPU 上运行
```
