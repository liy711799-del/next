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
- **主判据（效应量优先）**：KS statistic > 0.05 标记为"有意义的分布偏移"
- p-value 仅作为辅助参考（大样本下 p < 0.05 几乎总是成立，不再可靠）
- 可选替代方案：Wasserstein 距离（对分布形状差异更鲁棒，无大样本误报问题）

**漂移处理建议**：
- 无漂移：无需处理
- 轻度漂移：监控，考虑鲁棒特征
- 严重漂移：排除漂移特征 / 领域自适应 / 分段建模

### Step 4: 对抗验证（Adversarial Validation — 多变量分布偏移检测）

单变量漂移检测（PSI/KS）可能遗漏多变量交互层面的分布偏移。对抗验证通过训练分类器区分 train vs test 来检测此类偏移。

**方法**：
1. 创建二分类标签：train 样本标记为 0，test 样本标记为 1
2. 合并 train+test 特征，训练一个轻量分类器（默认使用 GradientBoostingClassifier，n_estimators=50，max_depth=3）
3. 如果 CV AUC > 0.65：说明存在多变量分布偏移，train 和 test 在特征空间中可被区分
4. 如果 CV AUC > 0.75：严重偏移，模型在 test 上的泛化不可靠

**驱动特征分析**：
- 提取分类器的特征重要性 Top-10
- 这些特征是导致 train/test 分布差异的主要驱动因素
- 标记为"需特别关注的特征"，在特征工程中谨慎处理

**适用条件**：N_test ≥ 100（样本太少时 AUC 估计不可靠）

**产出**：
- 对抗验证 AUC 值及偏移等级判定写入 `pattern_report.md`
- Top-10 驱动偏移特征列表
- 如 AUC > 0.75：建议重新评估数据切分策略或收集更多代表性训练数据

### Part B：数据泄漏检测（Definitive Leakage Analysis — Phase 2 主责）

> **职责边界**：本 Part 是泄漏检测的**主战场**。Phase 1（`01-data-understanding/workflows/03-quality-assessment.md` Step 5）只做原始数据层面的 |r| > 0.99 初筛并标记"疑似泄漏，移交 Phase 2"。本 Part 承接初筛结果，执行 ML 级深度分析并产出**最终排除清单**。

### Step 5: 承接 Phase 1 初筛结果

- 读取 `products/reports/quality_report.md`，提取 S01-W03 Step 5 标记的"疑似泄漏"列清单
- 对所有被标记列，用互信息（Mutual Information）二次确认：MI 值是否异常高于其他特征？
- 对每个可疑列，复查列名/语义是否暗示"未来信息"

### Step 6: 树模型泄漏检测

- 训练 RandomForest / XGBoost（至少 100 棵树，配合 permutation importance（n_repeats=10））
- 检查特征重要性排名：是否有单特征重要性 > 0.8？
- 若有，人工审核该特征的业务含义，确认是否构成泄漏

### Step 7: 时序前向泄漏检测（若有时序）

- 检查是否有特征使用了"未来"数据：
  - 滚动统计是否包含当前时间点之后的数据？
  - 滞后特征是否正确（lag >= 1）？
- 检查 train/val/test 切分是否严格按时间顺序
- 检查是否存在"数据收集时不可能知道"的列（如预测流失但含 `cancellation_date`）

### Step 8: 特征消融验证（Feature Ablation）

- 对泄漏嫌疑列，逐一执行消融实验：移除该列后重新训练，对比性能变化
- 若移除某列后模型性能显著下降（AUC/Accuracy 下降 > 5%），确认该列为强泄漏特征

### Step 9: 交叉验证泄漏检测

- 检查特征变换（StandardScaler/Target Encoding）是否在 CV 折内正确拟合
- 若发现 CV 内信息泄漏（如全局拟合后 CV），标注风险

**产出**：生成**最终泄漏排除清单**（包含列名、检测方法、证据、排除/保留决策），写入 `pattern_report.md`。

### Part C：离群值多方法检测

### Step 10: 离群值检测（多方法交叉验证）

**必须至少使用两种方法**：
1. **IQR 法**：值 < Q1 - 1.5×IQR 或 > Q3 + 1.5×IQR
2. **Z-score 法**：|z| > 3
3. **IsolationForest**（高维适用）：contamination=0.05

**输出**：
- 各方法标记的离群样本列表
- 多方法重叠的样本（高置信离群值）
- 离群样本的特征值分布 vs 正常样本

### Step 11: 生成多变量模式与漂移/泄漏报告

将结果汇总填入 `products/reports/pattern_report.md`（使用模板 `templates/pattern_report.md.tpl`）。

**强制要求**：
- PCA 结果完整（累积方差、碎石图、载荷矩阵）
- 漂移检测结果必须列出 PSI 和 KS 结果，严重漂移特征必须标注
- 泄漏检测结果必须逐一列出可疑列和原因
- 离群值检测结果必须列出多方法交叉验证结果

## 产出物

- `products/reports/pattern_report.md`：多变量模式与漂移/泄漏报告
- `lab/scripts/multivariate_analysis.py`：多变量分析脚本

## 闸门确认 (Gate Check)
- [ ] `products/reports/pattern_report.md` 已生成，含 PCA/漂移/泄漏/离群值完整结果
- [ ] `lab/scripts/multivariate_analysis.py` 已生成，可独立运行
- [ ] PCA 结果完整（累积方差、碎石图、载荷矩阵）
- [ ] PSI 和 KS 漂移检测结果已列出，严重漂移特征已标注
- [ ] 泄漏检测：可疑列逐一列出，含检测方法和证据，已产出最终排除清单
- [ ] 离群值检测：多方法交叉验证结果已列出
- [ ] 可进入下一 Workflow
