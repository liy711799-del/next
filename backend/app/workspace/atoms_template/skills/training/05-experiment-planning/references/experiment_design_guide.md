# 实验设计参考手册

> 参考文件，被 `@experiment-planning` 引用。

## 5 层实验策略总览

```
Layer 1: 信号可学性验证  →  回答：数据里有信号吗？
Layer 2: 预处理策略确定  →  回答：怎么清洗数据最好？
Layer 3: 特征工程确定    →  回答：用什么特征最有效？
Layer 4: 模型架构选型    →  回答：哪个模型最适合？
Layer 5: 超参精调        →  回答：最优超参组合是什么？
```

## Layer 1 — 信号可学性验证

| 实验 | 模型 | 目的 | 通过标准 |
|------|------|------|---------|
| exp_001 | Ridge / LogisticRegression | 线性信号上界 | R² > 0.1 或 AUC > 0.55 |
| exp_002 | MLP (1 hidden layer, 64 units) | 非线性信号验证 | R² > 0.15 或 AUC > 0.60 |
| exp_003 | XGBoost / LightGBM | 树模型上界 | R² > 0.2 或 AUC > 0.65 |

**失败处理**：如果所有实验 R² ≤ 0 或 AUC ≤ 0.5
1. 检查数据/目标定义是否正确
2. 检查是否有标签泄露
3. 检查数据质量（缺失率 > 50% 的列）
4. 考虑重新定义目标变量

## Layer 2 — 预处理策略确定

排列组合以下变量：

| 变量 | 候选值 |
|------|--------|
| 缺失值处理 | mean / median / knn / drop |
| 离群值处理 | none / iqr / zscore / winsorize |
| 归一化 | standard / robust / minmax / none |
| 降采样（如适用）| none / lowpass / decimate |

**决策规则**：指标差异 < 2% → 固定当前最优，进入 Layer 3

## Layer 3 — 特征工程确定

| 变量 | 候选值 |
|------|--------|
| 特征子集 | all / selected(top_k) |
| 滞后特征（时序）| lag_1 / lag_1-3 / lag_1-6 / lag_1-12 |
| 滚动窗口（时序）| w=3 / w=6 / w=12 / w=24 |
| 交互特征 | none / pairwise / polynomial(degree=2) |

**决策规则**：找到性价比拐点（特征数增加但指标不再显著提升）

## Layer 4 — 模型架构选型

所有候选模型用合理默认超参对比：

| 模型 | 默认超参 |
|------|---------|
| XGBoost | n_estimators=100, max_depth=5, learning_rate=0.1 |
| LightGBM | n_estimators=100, max_depth=6, learning_rate=0.1 |
| MLP | hidden_layers=[128,64], activation=relu, max_iter=1000 |
| LSTM | hidden_size=64, num_layers=2, dropout=0.2 |
| TCN | num_channels=[32,32,32], kernel_size=3, dropout=0.2 |
| iTransformer | d_model=64, n_heads=4, n_layers=3, dropout=0.1 |

**决策规则**：选最优架构；表现接近时选最简（Occam's razor）

## Layer 5 — 超参精调

Random Search 10-15 组，搜索空间：

| 超参 | 搜索范围 |
|------|---------|
| learning_rate | log-uniform [1e-4, 1e-1] |
| hidden_size | choice [32, 64, 128, 256] |
| n_layers | choice [1, 2, 3, 4] |
| dropout | uniform [0.0, 0.5] |
| weight_decay | log-uniform [1e-6, 1e-2] |

**决策规则**：选验证集最优超参组合

## 实验预算估算

| 场景 | Layer 1 | Layer 2 | Layer 3 | Layer 4 | Layer 5 | 总计 |
|------|---------|---------|---------|---------|---------|------|
| 小数据 (< 5K) | 3 | 4 | 6 | 4 | 10 | ~27 |
| 中数据 (5K-50K) | 3 | 6 | 8 | 5 | 15 | ~37 |
| 大数据 (> 50K) | 3 | 8 | 10 | 6 | 15 | ~42 |

## 断点续跑

- 每个实验完成后在 `lab/experiments/experiment_log.csv` 标记 status=done
- 运行器跳过 status=done 的实验
- 中断后重新运行，从上一个未完成的实验继续
