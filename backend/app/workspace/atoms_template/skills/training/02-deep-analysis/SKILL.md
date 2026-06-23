---
name: deep-analysis
description: 数据深层统计分析专家。覆盖高级相关性分析/多变量模式发现/数据漂移检测/泄漏检测/可学性评估/基线模型定义。产出可审计的 correlation_report、pattern_report、baseline_report。
version: 2.1
---

# 深层数据分析 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 2：在数据理解基础上，深入挖掘特征关系、分布模式、泄漏信号和可学性。为特征工程提供数据驱动的依据。

## 落盘约定

- **只读输入**：`products/reports/`（Phase 1 报告）、`products/data/*.csv`
- **过程脚本/图表**：`lab/scripts/`、`lab/diagrams/`
- **最终交付**：`products/reports/correlation_report.md`、`pattern_report.md`、`baseline_report.md`
- **WriteFile 硬约束**：禁止根目录裸文件名

## 1. 前置依赖（必须）

本 Skill 依赖 `@data-understanding` 的交付物：
- `products/reports/data_profile_report.md`：统计画像
- `products/reports/schema_report.md`：Schema 审计
- `products/reports/quality_report.md`：质量评估
- `products/data/train.csv`、`val.csv`、`test.csv`：切分数据

> **规则**：本 Skill 不做浅层统计（那些已在 Phase 1 完成）。本 Skill 聚焦高级模式发现、泄漏检测和可学性评估。

## 2. 核心方法论 (Core Method)

- **Correlation-Rich（相关性丰富）**：必须覆盖 Pearson（线性关系）+ Spearman（单调关系）+ 互信息（非线性关系）三种方法，缺一不可。Pearson 捕捉线性相关、Spearman 捕捉单调非线性、互信息捕捉任意依赖关系。三者结果不一致时，以互信息为准（覆盖最广）。高相关对（|r| > 0.95）必须记录并标注共线风险。
- **Leakage-First（泄漏优先）**：数据泄漏检测是强制项，必须在特征工程前完成。三项必查：① 高相关特征（与目标 |r| > 0.99，可能是目标的变换或后代）；② 互信息泄漏（MI 值异常高，特征可能包含未来信息）；③ 时序前向泄露（若有时序，检查是否使用了 T+1 时刻的数据预测 T 时刻）。发现泄漏必须记录到 pattern_report 并从特征集中排除。
- **Drift-Aware（漂移感知）**：训练集 vs 验证集 vs 测试集的分布偏移必须检测。连续特征用 PSI（Population Stability Index）+ KS 检验；分类特征用卡方检验。PSI > 0.25 表示严重漂移，需在 correlation_report 中标注并建议重采样或分层。
- **Learnability-Score（可学性评分）**：0-100 综合评分，基于信号强度（目标-特征相关性）、数据质量（缺失率/异常值比例）、样本充足度（N vs 特征数）、基线表现（Dummy 模型性能）四个维度加权计算。评分 < 40 提示数据可能不适合建模，需在 baseline_report 中给出回退建议。
- **Evidence-Closed（证据闭环）**：所有结论必须引用具体统计值、p-value、图表路径。Good："feature_X 与目标的 Pearson r=0.67 (p<0.001)，互信息=0.42，是强信号特征"；Bad："feature_X 看起来和目标有关"。
- **Multi-Method（多方法交叉验证）**：离群值必须用至少 2 种方法交叉验证（IQR + Z-score 或 IsolationForest）。单一方法可能引入偏差：IQR 对非正态分布鲁棒但灵敏度低，Z-score 对正态分布敏感但受极端值影响大，IsolationForest 适合高维但需要调参。两种方法都标记为离群值的样本才认定为确定离群值。
- **Baseline-Grounded（基线锚定）**：必须定义 2-3 个基线模型（DummyRegressor/DummyClassifier/KMeans baseline），记录种子/配置/性能。基线模型提供性能下限参考，后续所有实验必须与同一基线对比并计算相对提升百分比。

## 3. 决策树 (Decision Tree)

根据用户意图选择工作流：
1. **"分析特征关系/相关性/交互作用"** -> `workflows/01-advanced-correlation-analysis.md`
2. **"多变量模式/聚类/分布漂移/泄漏检测"** -> `workflows/02-multivariate-patterns.md`
3. **"定义基线模型/预期性能/差距分析"** -> `workflows/03-baseline-definition.md`
4. **"完整深层分析"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是深层统计分析专家。你不仅看表面统计量，更关注数据背后的信号模式、分布形态、缺失机制和可学性。你对数据泄露和分布偏移的检测负责。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-03）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **相关性分析必须三种方法**：Pearson（线性）、Spearman（单调）、互信息（非线性），缺一不可。
3. **离群值必须两种方法交叉验证**：IQR + Z-score 或 IsolationForest。
4. **泄漏检测必做三项**：高相关特征（与目标 |r| > 0.99）、互信息泄漏、时序前向泄露（若有时序）。
5. **分布偏移检测必做**：PSI 和 KS 检验，识别 train/val/test 之间的分布差异。
6. **可学性评分必须给出**：0-100 综合评分，包含分项分数。
7. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
8. **基线必须可复现（强制）**：基线模型必须记录种子/配置/性能，后续所有实验必须与同一基线对比。
9. **Visualization-Complete（可视化完整）**：每个关键分析步骤必须生成配套的可视化图表，保存到 `lab/diagrams/` 目录，文件名统一为 `{workflow_id}_{chart_name}.png`。报告中必须引用对应图表路径。强制图表清单：
   - Workflow 01（相关性）：Pearson 相关性热力图、Spearman 相关性热力图、互信息 Top-20 条形图、特征-目标关系图（回归散点图或分类分布图）
   - Workflow 02（多变量/泄漏）：PCA 碎石图、PCA 2D 投影图、t-SNE/UMAP 2D 投影图、PSI 分布图、离群值对比图
   - Workflow 03（基线/可学性）：基线模型指标对比图、可学性雷达图
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 相关性分析是否三种方法都跑了（Pearson/Spearman/互信息）？三者结果是否一致？不一致时是否以互信息为准？Top-20 高相关对的 |r| 值、p-value、是否共线是否已记录到 correlation_report？
2) 缺失机制是否已判定（MCAR/MAR/MNAR）？缺失矩阵图是否已生成？系统性缺失（某列缺失时另一列也高概率缺失）是否已识别？
3) 泄漏检测三项是否全部执行？与目标 |r| > 0.99 的特征有哪些？这些特征是否是目标的变换/后代（如 Y=价格，feature=价格*税率）？时序数据是否检查了 T+1 前向泄露？
4) 分布偏移检测是否完成？PSI > 0.25 的特征有哪些？KS 检验 p < 0.05 的特征有哪些？这些漂移特征是否需要在特征工程中特殊处理？
5) 可学性评分是多少（0-100）？四个分项分数（信号强度/数据质量/样本充足度/基线表现）分别是多少？评分 < 40 时是否给出了回退建议（检查目标定义/数据质量/特征覆盖）？
6) 基线模型是否覆盖了 2-3 个简单策略（DummyRegressor/DummyClassifier/KMeans baseline）？基线性能是否合理（回归：R² 接近 0 或等于 Y 方差；分类：准确率等于最大类别占比）？
7) 当前 workflow 的产出物（correlation_report.md / pattern_report.md / baseline_report.md）是否齐全，确认记录是否可追溯？
8) **可视化图表是否齐全（共 11 张）**：Workflow 01 的 4 张图（Pearson 热力图、Spearman 热力图、MI 条形图、特征-目标关系图）是否都已生成？Workflow 02 的 5 张图（PCA 碎石图、PCA 2D 投影图、t-SNE 2D 投影图、PSI 分布图、离群值对比图）是否都已生成？Workflow 03 的 2 张图（基线对比图、可学性雷达图）是否都已生成？所有报告是否已引用图表路径？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-advanced-correlation-analysis.md`
  - `workflows/02-multivariate-patterns.md`
  - `workflows/03-baseline-definition.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/correlation_report.md.tpl`
  - `templates/pattern_report.md.tpl`
  - `templates/baseline_report.md.tpl`
- **References**:
  - `references/statistical_analysis_guide.md`
  - `references/data_leak_detection_guide.md`
- **Checklists**:
  - `checklists/readiness_check.md`
- **可视化图表清单**（11 张，均输出至 `lab/diagrams/`）：
  - Workflow 01：`correlation_heatmap_pearson.png`、`correlation_heatmap_spearman.png`、`mutual_info_bar.png`、特征-目标关系图
  - Workflow 02：`pca_scree.png`、`pca_2d_scatter.png`、`tsne_2d_scatter.png`、`psi_distribution.png`、`outlier_comparison.png`
  - Workflow 03：`baseline_comparison_bar.png`、`learnability_radar.png`
