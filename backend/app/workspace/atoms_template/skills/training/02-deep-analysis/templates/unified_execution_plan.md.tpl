# 统一执行计划（Unified Plan，深层分析版：Workflow01-03）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：3 份报告 + 3 份脚本 + **11 张可视化图表** = 17 个产出文件

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **数据模态**：${MODALITY}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 前置依赖

- `products/reports/data_profile_report.md`（Phase 1 画像）
- `products/reports/schema_report.md`（Phase 1 Schema）
- `products/reports/quality_report.md`（Phase 1 质量）
- `products/data/train.csv`、`val.csv`、`test.csv`（Phase 1 切分）

## 2. 产物分区

- **lab/**：过程文件/脚本/可视化图表
  - `lab/scripts/`：可独立运行的分析脚本
  - `lab/diagrams/`：可视化图表（.png）
- **products/**：最终交付报告

## 3. 本次将执行的 Workflows

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物 |
|------|----------|------|----------|---------------|
| 01 | `workflows/01-advanced-correlation-analysis.md` | 高级相关性分析 | Phase 1 完成 | `products/reports/correlation_report.md`<br/>`lab/scripts/correlation_analysis.py`<br/>`lab/diagrams/01_*.png` (4 张) |
| 02 | `workflows/02-multivariate-patterns.md` | 多变量模式/漂移/泄漏 | wf01 | `products/reports/pattern_report.md`<br/>`lab/scripts/multivariate_analysis.py`<br/>`lab/diagrams/02_*.png` (5 张) |
| 03 | `workflows/03-baseline-definition.md` | 基线模型与可学性 | wf02 | `products/reports/baseline_report.md`<br/>`lab/scripts/baseline_models.py`<br/>`lab/diagrams/03_*.png` (2 张) |

## 4. 产出物对照表

### 4.1 Workflow 01

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 01-1 | `products/reports/correlation_report.md` | Yes | `products/reports/correlation_report.md` | 相关性分析报告 |
| 01-2 | `lab/scripts/correlation_analysis.py` | Yes | `lab/scripts/correlation_analysis.py` | 相关性分析脚本 |
| 01-3 | `lab/diagrams/01_correlation_heatmap_pearson.png` | Yes | `lab/diagrams/01_correlation_heatmap_pearson.png` | Pearson 相关性热力图 |
| 01-4 | `lab/diagrams/01_correlation_heatmap_spearman.png` | Yes | `lab/diagrams/01_correlation_heatmap_spearman.png` | Spearman 相关性热力图 |
| 01-5 | `lab/diagrams/01_mutual_info_bar.png` | Yes | `lab/diagrams/01_mutual_info_bar.png` | 互信息 Top-20 条形图 |
| 01-6 | `lab/diagrams/01_feature_target_scatter_top5.png`（或 `01_feature_distribution_by_class_top5.png`） | Yes | `lab/diagrams/` | 特征-目标关系图 |

### 4.2 Workflow 02

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 02-1 | `products/reports/pattern_report.md` | Yes | `products/reports/pattern_report.md` | 多变量模式与泄漏报告 |
| 02-2 | `lab/scripts/multivariate_analysis.py` | Yes | `lab/scripts/multivariate_analysis.py` | 多变量分析脚本 |
| 02-3 | `lab/diagrams/02_pca_scree.png` | Yes | `lab/diagrams/02_pca_scree.png` | PCA 碎石图 |
| 02-4 | `lab/diagrams/02_pca_2d_scatter.png` | Yes | `lab/diagrams/02_pca_2d_scatter.png` | PCA 2D 投影图 |
| 02-5 | `lab/diagrams/02_tsne_2d_scatter.png` | Yes | `lab/diagrams/02_tsne_2d_scatter.png` | t-SNE/UMAP 2D 投影图 |
| 02-6 | `lab/diagrams/02_psi_distribution.png` | Yes | `lab/diagrams/02_psi_distribution.png` | PSI 分布图 |
| 02-7 | `lab/diagrams/02_outlier_comparison.png` | Yes | `lab/diagrams/02_outlier_comparison.png` | 离群值对比图 |

### 4.3 Workflow 03

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 03-1 | `products/reports/baseline_report.md` | Yes | `products/reports/baseline_report.md` | 基线模型与可学性报告 |
| 03-2 | `lab/scripts/baseline_models.py` | Yes | `lab/scripts/baseline_models.py` | 基线模型训练脚本 |
| 03-3 | `lab/diagrams/03_baseline_comparison_bar.png` | Yes | `lab/diagrams/03_baseline_comparison_bar.png` | 基线模型指标对比图 |
| 03-4 | `lab/diagrams/03_learnability_radar.png` | Yes | `lab/diagrams/03_learnability_radar.png` | 可学性雷达图 |

## 5. 计划确认

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
