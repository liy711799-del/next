# 相关性分析报告 (Correlation Analysis Report)

**项目名称**: ${PROJECT_NAME}
**分析日期**: ${DATE}
**负责人**: ${OWNER}

---

## 1. 线性相关性（Pearson）

### 1.1 特征-目标相关性 Top-20

| 特征 | Pearson r | p-value | 相关强度 | 备注 |
|------|----------|---------|---------|------|
| ${FEAT1} | ${R1} | ${P1} | 强/中/弱 | ${NOTE1} |

### 1.2 高相关特征对（|r| > 0.8）

| 特征 A | 特征 B | Pearson r | 保留建议 | 原因 |
|--------|--------|----------|---------|------|
| ${FA1} | ${FB1} | ${R1} | 保留 A / 保留 B / 两者保留 / PCA | ${REASON1} |

## 2. 单调相关性（Spearman）

| 特征 | Spearman ρ | p-value | 与 Pearson 差异 | 说明 |
|------|-----------|---------|---------------|------|
| ${FEAT1} | ${RHO1} | ${P1} | 大/小 | ${NOTE1} |

## 3. 非线性关系（互信息）

| 排名 | 特征 | MI 值 | Pearson | Spearman | 关系类型 |
|------|------|------|---------|---------|---------|
| 1 | ${FEAT1} | ${MI1} | ${R1} | ${RHO1} | 线性/单调/纯非线性 |

## 4. 特征-目标关系专项

### 4.1 分类任务：ANOVA / Chi-Square

| 特征 | F-value / χ² | p-value | 显著 |
|------|-------------|---------|------|
| ${FEAT1} | ${F1} | ${P1} | Yes/No |

### 4.2 回归任务：关系形态

| 特征 | 关系形态 | 最佳多项式阶数 | R²（多项式拟合） |
|------|---------|--------------|-----------------|
| ${FEAT1} | 线性/二次/三次/阈值 | ${DEGREE1} | ${R2_1} |

## 5. 时序相关性（若适用）

### 5.1 ACF/PACF 摘要

| 特征 | 显著滞后阶数 | 最佳滞后 | ACF@lag1 | PACF@lag1 |
|------|-------------|---------|---------|----------|
| ${FEAT1} | ${SIGNIFICANT_LAGS} | ${BEST_LAG} | ${ACF1} | ${PACF1} |

## 6. 特征交互 Top-10

| 特征 A | 特征 B | 交互强度 | 交互类型 | 建议 |
|--------|--------|---------|---------|------|
| ${FA1} | ${FB1} | ${STRENGTH1} | 加性/乘积/阈值 | ${SUGGESTION1} |

## 7. 可视化图表

| 图表名称 | 文件路径 | 说明 |
|---------|---------|------|
| Pearson 相关性热力图 | `lab/diagrams/01_correlation_heatmap_pearson.png` | 所有数值特征间的 Pearson 相关矩阵 |
| Spearman 相关性热力图 | `lab/diagrams/01_correlation_heatmap_spearman.png` | 所有数值特征间的 Spearman 秩相关矩阵 |
| 互信息 Top-20 条形图 | `lab/diagrams/01_mutual_info_bar.png` | 各特征与 Y 的互信息值排名 Top-20 |
| 特征-目标关系图 | `lab/diagrams/01_feature_target_scatter_top5.png`（回归）或 `01_feature_distribution_by_class_top5.png`（分类） | Top-5 特征与目标的关系可视化 |

## 8. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${DATE} | ${CONFIRMER} | 通过/需返工 | ${NOTES} |
