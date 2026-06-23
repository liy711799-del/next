# 深层数据分析报告

> 项目: ${project_name}
> 日期: ${date}

## 1. 相关性分析

### 1.1 特征-目标相关性 Top-20

| 特征 | Pearson | Spearman | 互信息 | 备注 |
|------|---------|----------|--------|------|
${correlation_top20_rows}

### 1.2 高相关特征对（|r| > 0.8）

| 特征 A | 特征 B | 相关系数 | 处理建议 |
|--------|--------|---------|---------|
${high_corr_pairs_rows}

## 2. 分布分析

### 2.1 目标变量分布特征

- 偏度: ${skewness}
- 峰度: ${kurtosis}
- 正态性检验: ${normality_test} (p=${p_value})

### 2.2 非正态特征列表

| 特征 | 偏度 | 峰度 | 建议变换 |
|------|------|------|---------|
${non_normal_features_rows}

## 3. 缺失值分析

### 3.1 缺失模式

- 总缺失率: ${total_missing_rate}
- MAR/MCAR/MNAR 判断: ${missing_mechanism}
- 系统性缺失: ${systematic_missing}

### 3.2 处理建议

${missing_strategies_list}

## 4. 离群值分析

### 4.1 各列离群值比例

| 特征 | IQR 比例 | Z-Score 比例 | IsolationForest 比例 |
|------|---------|-------------|---------------------|
${outlier_rates_rows}

### 4.2 处理建议

- 建议方法: ${outlier_method}
- 截断阈值: ${thresholds}

## 5. 分布偏移检测（数据泄露排查）

### 5.1 疑似泄露特征

| 特征 | 与目标相关性 | SHAP 重要性 | 判定 |
|------|-------------|------------|------|
${leakage_suspicious_rows}

### 5.2 训练/测试分布偏移 (PSI)

| 特征 | PSI | 判定 |
|------|-----|------|
${psi_rows}

## 6. 时序分析（如适用）

### 6.1 平稳性检验

- ADF 检验: ${adf_stat} (p=${adf_p}) → ${stationary_or_not}
- KPSS 检验: ${kpss_stat} (p=${kpss_p}) → ${kpss_stationary_or_not}

### 6.2 滞后结构

- 最优 lag 数: ${optimal_lag} (基于 PACF 截尾)
- 季节性周期: ${seasonal_period}

## 7. 数据可学性评估

- 可学性评分: **${learnability_score}/100**
- 主要优势: ${strengths}
- 主要风险: ${risks}
- 建议的建模方向: ${modeling_direction}

## 8. 结论

- [ ] 数据中存在可学习信号
- [ ] 数据质量满足建模要求
- [ ] 建议进入特征工程阶段

## 9. 可视化图表索引

| 图表名称 | 文件路径 | 说明 |
|---------|---------|------|
| Pearson 相关性热力图 | `lab/diagrams/01_correlation_heatmap_pearson.png` | 所有数值特征间的 Pearson 相关矩阵 |
| Spearman 相关性热力图 | `lab/diagrams/01_correlation_heatmap_spearman.png` | 所有数值特征间的 Spearman 秩相关矩阵 |
| 互信息 Top-20 条形图 | `lab/diagrams/01_mutual_info_bar.png` | 各特征与 Y 的互信息值排名 |
| 特征-目标关系图 | `lab/diagrams/01_feature_target_scatter_top5.png`（或分类分布图） | Top-5 特征与目标的关系 |
| PCA 碎石图 | `lab/diagrams/02_pca_scree.png` | 主成分解释方差比及肘点 |
| PCA 2D 投影图 | `lab/diagrams/02_pca_2d_scatter.png` | 按 Y 着色的 PC1 vs PC2 散点图 |
| t-SNE/UMAP 2D 投影图 | `lab/diagrams/02_tsne_2d_scatter.png` | 高维结构的 2D 非线性投影 |
| PSI 分布图 | `lab/diagrams/02_psi_distribution.png` | 各特征的 PSI 值分布 |
| 离群值对比图 | `lab/diagrams/02_outlier_comparison.png` | 离群样本 vs 正常样本的对比 |
| 基线模型指标对比图 | `lab/diagrams/03_baseline_comparison_bar.png` | 各基线模型的主指标对比 |
| 可学性雷达图 | `lab/diagrams/03_learnability_radar.png` | 5 个分项评分的雷达图 |
