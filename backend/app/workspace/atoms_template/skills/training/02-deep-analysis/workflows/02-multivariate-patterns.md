# Workflow 2: 多变量模式与漂移/泄漏检测 (Multivariate Patterns, Drift & Leakage Detection)

## 目标

发现数据中的多变量模式（聚类结构/主成分/分布漂移），检测数据泄漏信号。为特征工程和模型选择提供深层洞察。

> **前置依赖**：`workflows/01-advanced-correlation-analysis.md` 已完成，`products/reports/correlation_report.md` 已确认。

## 输入

- `products/data/train.csv`、`val.csv`、`test.csv`
- `products/reports/correlation_report.md`

## 步骤

### Part A：多变量模式发现

### Step 1: 主成分分析（PCA）

- 对标准化后的数值特征执行 PCA
- 累积解释方差比：多少 PC 覆盖 90%/95% 方差？
- 碎石图（Scree Plot）：识别肘点
- PC 载荷矩阵：哪些原始特征对主要 PC 贡献最大？
- 2D/3D PC 投影图：按 Y 着色，观察类别/回归目标分离度

### Step 2: 聚类结构探索

- KMeans 聚类（k=2~10）：Silhouette Score 最优 k
- 聚类结果与 Y 的对应关系（分类：NMI/ARI；回归：ANOVA）
- t-SNE / UMAP 2D 投影：可视化高维结构

### Step 3: 分布偏移检测（Drift Detection）

**PSI（Population Stability Index）**：
- 对比 train vs val、train vs test、val vs test
- 对每个数值特征计算 PSI
- 分级：PSI < 0.1（无漂移）、0.1-0.25（轻度）、> 0.25（严重）
- 对分类特征：计算类别分布的 PSI

**KS 检验（Kolmogorov-Smirnov）**：
- 对每个数值特征，检验 train vs val/test 是否来自同一分布
- 记录 KS 统计量和 p-value
- p < 0.05 标记为"分布显著不同"

**漂移处理建议**：
- 无漂移：无需处理
- 轻度漂移：监控，考虑鲁棒特征
- 严重漂移：排除漂移特征 / 领域自适应 / 分段建模

### Part B：数据泄漏检测

### Step 4: 高相关泄漏检测

- 筛选与 Y 的 |Pearson r| > 0.99 的特征
- 筛选与 Y 的互信息排名 Top-3 且 MI 值异常高的特征
- 对每个可疑列，检查列名/语义是否暗示"未来信息"

### Step 5: 树模型泄漏检测

- 训练一个简单的 RandomForest / XGBoost（10 棵树，浅层）
- 检查特征重要性排名：是否有单特征重要性 > 0.8？
- 若有，人工审核该特征的业务含义

### Step 6: 时序前向泄漏检测（若有时序）

- 检查是否有特征使用了"未来"数据：
  - 滚动统计是否包含当前时间点之后的数据？
  - 滞后特征是否正确（lag >= 1）？
- 检查 train/val/test 切分是否严格按时间顺序

### Step 7: 交叉验证泄漏检测

- 检查特征变换（StandardScaler/Target Encoding）是否在 CV 折内正确拟合
- 若发现 CV 内信息泄漏（如全局拟合后 CV），标注风险

### Part C：离群值多方法检测

### Step 8: 离群值检测（多方法交叉验证）

**必须至少使用两种方法**：
1. **IQR 法**：值 < Q1 - 1.5×IQR 或 > Q3 + 1.5×IQR
2. **Z-score 法**：|z| > 3
3. **IsolationForest**（高维适用）：contamination=0.05

**输出**：
- 各方法标记的离群样本列表
- 多方法重叠的样本（高置信离群值）
- 离群样本的特征值分布 vs 正常样本

### Step 9: 生成多变量模式与漂移/泄漏报告

将结果汇总填入 `products/reports/pattern_report.md`（使用模板 `templates/pattern_report.md.tpl`）。

**强制要求**：
- PCA 结果完整（累积方差、碎石图、载荷矩阵）
- 漂移检测结果必须列出 PSI 和 KS 结果，严重漂移特征必须标注
- 泄漏检测结果必须逐一列出可疑列和原因
- 离群值检测结果必须列出多方法交叉验证结果

## 产出物

- `products/reports/pattern_report.md`：多变量模式与漂移/泄漏报告
- `lab/scripts/multivariate_analysis.py`：多变量分析脚本
- `lab/diagrams/02_pca_scree.png`：PCA 碎石图
- `lab/diagrams/02_pca_2d_scatter.png`：PCA 2D 投影图
- `lab/diagrams/02_tsne_2d_scatter.png`：t-SNE/UMAP 2D 投影图
- `lab/diagrams/02_psi_distribution.png`：PSI 分布图
- `lab/diagrams/02_outlier_comparison.png`：离群值对比图

## 闸门（确认后进入下一 Workflow）

在进入 `workflows/03-baseline-definition.md` 前，必须确认：
- **强制产出物是否齐全**：`pattern_report.md`、`multivariate_analysis.py`、所有可视化图已生成
- PCA 结果完整，累积方差和肘点已识别
- 漂移检测（PSI + KS）完成，严重漂移特征已标注和处理建议
- 泄漏检测三项（高相关/树模型/时序前向）完成
- 离群值检测至少两种方法交叉验证
- 确认记录已追加到 `pattern_report.md` 末尾
