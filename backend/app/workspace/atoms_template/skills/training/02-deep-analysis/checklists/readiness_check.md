# 深层数据分析交付自检清单（Readiness Checklist: Workflow 01-03）

> 在宣布"深层分析完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] `products/reports/data_profile_report.md`（Phase 1 数据画像）已存在且内容完整。
- [ ] `products/reports/schema_report.md`（Phase 1 Schema 审计）已存在且内容完整。
- [ ] `products/reports/quality_report.md`（Phase 1 质量评估）已存在且包含"通过/不通过"结论。
- [ ] `products/data/train.csv`、`products/data/val.csv`、`products/data/test.csv` 已存在。
- [ ] Phase 1 的 SHA256 记录可用，与当前数据文件计算结果一致。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-03）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单（含文件名/路径）：correlation_report.md、pattern_report.md、baseline_report.md。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/`，最终交付输出至 `products/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 相关性分析 (Advanced Correlation)
- [ ] 三种相关性方法都已执行：Pearson（线性）、Spearman（单调）、互信息（非线性）。
- [ ] 相关性矩阵已生成，Top-20 高相关对（按 |r| 排序）已提取并记录到 correlation_report。
- [ ] 高共线对（|r| > 0.95）已标注共线风险。
- [ ] 与目标列相关性 Top-10 的特征已列出，包含 r 值、p-value、互信息值。
- [ ] 三种方法结果不一致的特征对已标注，以互信息为准。
- [ ] 特征-目标关系已按任务类型给出专项分析。
- [ ] **可视化图表已生成**（4 张）：
  - [ ] `lab/diagrams/01_correlation_heatmap_pearson.png`：Pearson 相关性热力图
  - [ ] `lab/diagrams/01_correlation_heatmap_spearman.png`：Spearman 相关性热力图
  - [ ] `lab/diagrams/01_mutual_info_bar.png`：互信息 Top-20 条形图
  - [ ] `lab/diagrams/01_feature_target_scatter_top5.png`（回归）或 `01_feature_distribution_by_class_top5.png`（分类）：特征-目标关系图
- [ ] `products/reports/correlation_report.md` 已引用所有图表路径。

## 3. 多变量模式与泄漏检测 (Multivariate Patterns & Leakage)
- [ ] pattern_report.md 已生成。
- [ ] 离群值检测：至少 2 种方法交叉验证（IQR + Z-score 或 IsolationForest），两种方法都标记的才认定为确定离群值。
- [ ] 泄漏检测三项全部执行：高相关特征（与目标 |r| > 0.99）、互信息泄漏、时序前向泄露（如适用）。
- [ ] 泄漏特征已列出并标注排除建议（是否为目标的变换/后代）。
- [ ] 分布偏移检测：PSI 和 KS 检验已对 train/val/test 三集合执行，PSI > 0.25 的特征已标注。
- [ ] 缺失机制判定（MCAR/MAR/MNAR）已完成。
- [ ] 系统性缺失（某列缺失时另一列也高概率缺失）已识别。
- [ ] **可视化图表已生成**（5 张）：
  - [ ] `lab/diagrams/02_pca_scree.png`：PCA 碎石图
  - [ ] `lab/diagrams/02_pca_2d_scatter.png`：PCA 2D 投影图
  - [ ] `lab/diagrams/02_tsne_2d_scatter.png`：t-SNE/UMAP 2D 投影图
  - [ ] `lab/diagrams/02_psi_distribution.png`：PSI 分布图
  - [ ] `lab/diagrams/02_outlier_comparison.png`：离群值对比图
- [ ] `products/reports/pattern_report.md` 已引用所有图表路径。

## 4. 基线模型与可学性评估 (Baseline & Learnability)
- [ ] baseline_report.md 已生成。
- [ ] 可学性评分（0-100）已计算，包含分项分数（信号强度/数据质量/样本充足度/基线表现）。
- [ ] 评分 < 40 时已给出回退建议（检查目标定义/数据质量/特征覆盖）。
- [ ] 基线模型已定义 2-3 个（DummyRegressor/DummyClassifier/KMeans baseline）。
- [ ] 每个基线模型的性能指标已记录（回归：R²/RMSE/MAE；分类：Accuracy/F1/AUC）。
- [ ] 基线性能合理性已验证（回归 R² 接近 0，分类 Dummy 准确率等于最大类别占比）。
- [ ] baseline_report 包含：预期性能范围、建模方向建议。
- [ ] 基线配置（种子/策略）已固化，后续所有实验必须与同一基线对比。
- [ ] **可视化图表已生成**（2 张）：
  - [ ] `lab/diagrams/03_baseline_comparison_bar.png`：基线模型指标对比图
  - [ ] `lab/diagrams/03_learnability_radar.png`：可学性雷达图
- [ ] `products/reports/baseline_report.md` 已引用所有图表路径。

## 5. 跨 Workflow 一致性
- [ ] correlation_report.md 中的特征数与 data_profile_report.md 中的列数一致。
- [ ] pattern_report.md 中的泄漏特征已标注排除建议，后续特征工程必须排除。
- [ ] baseline_report.md 中的基线配置已固化，后续实验对比使用同一基线。
- [ ] PSI > 0.25 的漂移特征在 correlation_report 和 pattern_report 中一致标注。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。
- [ ] 本 skill 的产出物与下游 skill（特征工程、模型选型）的输入要求对齐。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 相关性分析 | 通过/需返工 | | High/Med/Low | |
| 泄漏检测 | 通过/需返工 | | High | |
| 分布偏移 | 通过/需返工 | | High/Med/Low | |
| 可学性评分 | 通过/需返工 | | High/Med/Low | |
| 基线模型 | 通过/需返工 | | High | |
| 可视化图表（共 11 张） | 齐全/缺失 | | High | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
