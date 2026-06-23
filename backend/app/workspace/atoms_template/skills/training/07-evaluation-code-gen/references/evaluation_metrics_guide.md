# 评估指标参考手册

> 参考文件，被 `@evaluation-code-gen` 引用。

## 分类任务指标

### 二分类

| 指标 | 公式 | 适用场景 | 基线参考 |
|------|------|---------|---------|
| Accuracy | (TP+TN)/(TP+TN+FP+FN) | 类别平衡 | 多数类比例 |
| Precision | TP/(TP+FP) | 关注假阳性代价高 | 正类比例 |
| Recall (Sensitivity) | TP/(TP+FN) | 关注假阴性代价高 | 正类比例 |
| F1-Score | 2×P×R/(P+R) | Precision/Recall 平衡 | 2×baseline×baseline |
| AUC-ROC | ROC 曲线下面积 | 综合评估阈值无关 | 0.5 |
| AUC-PR | PR 曲线下面积 | 类别极度不平衡 | 正类比例 |
| Log-Loss | -Σ y·log(p) | 概率校准质量 | -log(多数类比例) |
| Brier Score | Σ(p-y)²/n | 概率预测准确性 | 多数类比例×(1-比例) |
| Specificity | TN/(TN+FP) | 检测负类能力 | 负类比例 |
| MCC | (TP×TN-FP×FN)/√(...) | 不平衡数据的综合指标 | 0 |

### 多分类

| 指标 | 说明 |
|------|------|
| Accuracy | 总体正确率 |
| Macro F1 | 各类别 F1 的未加权平均（重视少数类） |
| Weighted F1 | 各类别 F1 的样本加权平均 |
| Micro F1 | 全局 TP/FP/FN 计算（等价于 Accuracy） |
| Cohen's Kappa | 考虑随机一致性的准确率 |
| Confusion Matrix | 各类别混淆详情 |

## 回归任务指标

| 指标 | 公式 | 范围 | 最优值 | 说明 |
|------|------|------|--------|------|
| MAE | Σ|y-ŷ|/n | [0, ∞) | 0 | 对离群值鲁棒 |
| MSE | Σ(y-ŷ)²/n | [0, ∞) | 0 | 放大大误差 |
| RMSE | √MSE | [0, ∞) | 0 | 与 Y 同量纲 |
| R² | 1 - SS_res/SS_tot | (-∞, 1] | 1 | 解释方差比例 |
| Adjusted R² | 1 - (1-R²)(n-1)/(n-p-1) | (-∞, 1] | 1 | 惩罚多余特征 |
| MAPE | Σ|y-ŷ|/|y|/n × 100 | [0, ∞) | 0 | 百分比误差 (y≠0) |
| SMAPE | 2Σ|y-ŷ|/(|y|+|ŷ|)/n × 100 | [0, 200] | 0 | 对称百分比 |
| Median AE | median(|y-ŷ|) | [0, ∞) | 0 | 对离群值极鲁棒 |
| Max Error | max(|y-ŷ|) | [0, ∞) | 0 | 最差情况 |

## 时序预测指标

| 指标 | 说明 | 适用场景 |
|------|------|---------|
| sMAPE | 对称 MAPE | 业务解释 |
| MASE | 相对于 naive forecast 的 MAE 比值 | 跨数据集比较 |
| Direction Accuracy | 涨跌方向正确率 | 决策支持 |
| Horizon-wise RMSE | 各预测步长的 RMSE | 多步预测诊断 |

## 聚类评估指标

| 指标 | 范围 | 最优值 | 说明 |
|------|------|--------|------|
| Silhouette Score | [-1, 1] | 1 | 类内紧密、类间分离 |
| Calinski-Harabasz | [0, ∞) | 越大越好 | 方差比准则 |
| Davies-Bouldin | [0, ∞) | 0 | 类间相似度越低越好 |
| Inertia | [0, ∞) | 0 | 类内平方和（单调下降） |

## 异常检测指标

| 指标 | 说明 |
|------|------|
| Precision@K | Top-K 预测中真实异常的比例 |
| ROC-AUC | 异常/正常的排序能力 |
| PR-AUC | 不平衡数据的综合评估 |
| F1 (最优阈值) | 最优阈值下的 F1 |

## 基线对比要求

每次评估必须包含基线对比：

| 任务类型 | 基线方法 | 对比指标 |
|---------|---------|---------|
| 二分类 | DummyClassifier(stratified) | AUC, F1, Accuracy |
| 多分类 | DummyClassifier(most_frequent) | Accuracy, Macro F1 |
| 回归 | DummyRegressor(median) | R², RMSE, MAE |
| 时序 | Naive (last value) | RMSE, sMAPE, Direction |
| 聚类 | Random assignment | Silhouette Score |
