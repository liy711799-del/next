# Workflow 3: 基线模型定义与可学性评估 (Baseline Definition & Learnability Assessment)

## 目标

定义基线模型、评估数据可学性、量化预期性能差距。为后续模型选型和实验计划建立性能基准。

> **前置依赖**：`workflows/02-multivariate-patterns.md` 已完成，`products/reports/pattern_report.md` 已确认。

## 输入

- `products/data/train.csv`、`val.csv`、`test.csv`
- `products/reports/schema_report.md`（任务类型）
- `products/reports/correlation_report.md`、`products/reports/pattern_report.md`

## 步骤

### Step 1: 基线模型选择

根据任务类型选择基线模型：

| 任务类型 | 基线模型 1（最简单） | 基线模型 2（轻量 ML） | 预期指标 |
|---------|-------------------|---------------------|---------|
| 二分类 | DummyClassifier('stratified') | LogisticRegression(C=1) | AUC: 0.5 / 0.6-0.7 |
| 多分类 | DummyClassifier('prior') | LogisticRegression | Accuracy: max_class_freq / +10% |
| 回归（表格） | DummyRegressor('mean') | Ridge(alpha=1.0) | R²: 0 / 0.1-0.3 |
| 回归（时序） | Naive (last value) | ARIMA(p,d,q) | sMAPE: 基准 / -10% |
| 聚类 | KMeans(k=先验) | DBSCAN(eps=自动) | Silhouette: 基准 |
| 异常检测 | IsolationForest(default) | One-Class SVM | ROC-AUC: 0.5 / 0.6-0.7 |
| 文本分类 | TF-IDF + Majority | TF-IDF + LogisticRegression | F1: majority / +15% |

### Step 2: 基线模型训练与评估

**实现要求**：
- 基线模型必须在 train 上拟合，在 val 上评估，在 test 上最终评估
- 所有基线模型使用相同的评估指标（与任务类型匹配）
- 记录训练时间、推理延迟、模型大小

**输出指标**：
- 主要指标：AUC / Accuracy / R² / sMAPE / F1 / Silhouette（按任务类型）
- 次要指标：Precision、Recall、MAE、RMSE（按任务类型补充）
- 置信区间：Bootstrap 95% CI（1000 resamples）

### Step 3: 可学性评分（Learnability Score）

计算 0-100 综合评分：

```
learnability_score = w1 * data_completeness + w2 * signal_strength +
                     w3 * class_balance + w4 * sample_sufficiency +
                     w5 * distribution_stability
```

| 分项 | 权重 | 计算方法 | 分数范围 |
|------|------|---------|---------|
| 数据完整性 | 0.20 | (1 - 整体缺失率) × 100 | 0-100 |
| 信号强度 | 0.25 | Top-5 特征与 Y 的平均 |r| × 100 | 0-100 |
| 类别平衡 | 0.15 | 1 / (1 + IR/10) × 100（IR=不平衡比） | 0-100 |
| 样本充足性 | 0.20 | min(N/1000, 1) × 100 | 0-100 |
| 分布稳定性 | 0.20 | (1 - PSI_mean/0.5) × 100 | 0-100 |

**评分分级**：
- 80-100：高可学性，预期良好模型表现
- 60-79：中等可学性，预期中等表现
- 40-59：低可学性，需要特征工程或数据增强
- 0-39：极低可学性，需要更多数据或重新定义问题

### Step 4: 性能差距分析

比较基线模型表现与"理想预期"的差距：

| 指标 | 基线值 | 理想预期值 | 差距 | 差距来源推测 |
|------|--------|-----------|------|-------------|
| ${METRIC1} | ${BASELINE1} | ${TARGET1} | ${GAP1} | ${SOURCE1} |

**差距来源分类**：
- 数据不足：样本量/特征量不够
- 信号弱：特征与目标关系不强
- 噪声大：数据质量差/离群值多
- 分布漂移：train/test 不一致
- 类别不平衡：少数类难学习

### Step 5: 生成基线报告

将结果汇总填入 `products/reports/baseline_report.md`（使用模板 `templates/baseline_report.md.tpl`）。

**强制要求**：
- 所有基线模型的指标必须完整列出
- 可学性评分必须包含 5 个分项分数
- 性能差距分析必须列出差距来源推测
- 必须给出对后续建模方向的建议

## 产出物

- `products/reports/baseline_report.md`：基线模型定义与可学性评估报告
- `lab/scripts/baseline_models.py`：基线模型训练脚本（可独立运行）
- `lab/diagrams/03_baseline_comparison_bar.png`：基线模型指标对比图
- `lab/diagrams/03_learnability_radar.png`：可学性雷达图

## 闸门（确认，本 Skill 最后一步）

在完成本 workflow 后，本 skill 所有 workflow 结束。必须确认：
- **强制产出物是否齐全**：`baseline_report.md`、`baseline_models.py`、可视化图已生成
- 所有基线模型已训练并评估，指标完整
- 可学性评分已计算，5 个分项分数已列出
- 性能差距分析已完成，差距来源已推测
- 确认记录已追加到 `baseline_report.md` 末尾

**本 Skill 完成的最终标志**：
- [ ] Workflow 01: `correlation_report.md` ✓
- [ ] Workflow 02: `pattern_report.md` ✓
- [ ] Workflow 03: `baseline_report.md` ✓
- [ ] 所有确认记录已填写
