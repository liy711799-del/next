# 统一执行计划（Unified Plan，数据理解版：Workflow01-04）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：4 份报告 + 4 份脚本 + 3 份数据文件 + **16 张可视化图表** = 27 个产出文件

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **数据描述**：${DATA_DESCRIPTION}
- **业务背景**：${BUSINESS_CONTEXT}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 输入数据

| 输入 | 路径 | 格式 | 大小 | 行数 | 列数 |
|------|------|------|------|------|------|
| 原始数据 | ${DATA_PATH} | ${FORMAT} | ${SIZE} | ${N_ROWS} | ${N_COLS} |
| X 字段描述 | ${X_DESC} | - | - | - | - |
| Y 字段描述 | ${Y_DESC} | - | - | - | - |

## 2. 产物分区（必须）

- **lab/**：过程文件/中间产物（脚本、探索性分析、可视化图表）
  - `lab/scripts/`：可独立运行的分析脚本
  - `lab/diagrams/`：可视化图表（.png）
  - `lab/data_inventory.md`：数据源盘点清单
- **products/**：最终交付（报告、切分数据文件）

> **规则**：任何 workflow 的"强制产出物"必须在 plan 中写清楚最终落点。

## 3. 本次将执行的 Workflows（顺序与原因）

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物（文件） |
|------|----------|------|----------|------------------------|
| 01 | `workflows/01-data-loading-and-profiling.md` | 完成数据加载与统计画像 | 原始数据 | `lab/data_inventory.md`<br/>`lab/scripts/data_profiling.py`<br/>`products/reports/data_profile_report.md`<br/>`lab/diagrams/01_*.png` (5 张) |
| 02 | `workflows/02-schema-and-task-definition.md` | Schema 审计与任务类型判定 | wf01 | `products/reports/schema_report.md`<br/>`lab/scripts/schema_audit.py`<br/>`lab/diagrams/02_*.png` (3 张) |
| 03 | `workflows/03-quality-assessment.md` | 质量评估与异常检测 | wf02 | `products/reports/quality_report.md`<br/>`lab/scripts/quality_check.py`<br/>`lab/diagrams/03_*.png` (5 张) |
| 04 | `workflows/04-data-split.md` | 确定数据切分策略 | wf03 | `products/reports/data_split_plan.md`<br/>`products/data/train.csv`<br/>`products/data/val.csv`<br/>`products/data/test.csv`<br/>`lab/scripts/data_split.py`<br/>`lab/diagrams/04_*.png` (3 张) |

## 4. 产出物对照表

### 4.1 Workflow 01

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 01-1 | `lab/data_inventory.md` | Yes | `lab/data_inventory.md` | 数据源盘点清单 |
| 01-2 | `lab/scripts/data_profiling.py` | Yes | `lab/scripts/data_profiling.py` | 画像分析脚本 |
| 01-3 | `products/reports/data_profile_report.md` | Yes | `products/reports/data_profile_report.md` | 统计画像报告 |
| 01-4 | `lab/diagrams/01_numerical_distribution.png` | Yes | `lab/diagrams/01_numerical_distribution.png` | 数值列分布直方图 |
| 01-5 | `lab/diagrams/01_categorical_distribution.png` | Yes | `lab/diagrams/01_categorical_distribution.png` | 分类列类别分布条形图 |
| 01-6 | `lab/diagrams/01_missing_matrix.png` | Yes | `lab/diagrams/01_missing_matrix.png` | 缺失矩阵热力图 |
| 01-7 | `lab/diagrams/01_class_imbalance.png` | Yes | `lab/diagrams/01_class_imbalance.png` | 类别不平衡环形图 |
| 01-8 | `lab/diagrams/01_correlation_heatmap.png` | Yes | `lab/diagrams/01_correlation_heatmap.png` | 相关性热力图 |

### 4.2 Workflow 02

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 02-1 | `products/reports/schema_report.md` | Yes | `products/reports/schema_report.md` | Schema 审计报告 |
| 02-2 | `lab/scripts/schema_audit.py` | Yes | `lab/scripts/schema_audit.py` | Schema 审计脚本 |
| 02-3 | `lab/diagrams/02_data_type_distribution.png` | Yes | `lab/diagrams/02_data_type_distribution.png` | 数据类型分布饼图 |
| 02-4 | `lab/diagrams/02_column_role_distribution.png` | Yes | `lab/diagrams/02_column_role_distribution.png` | 列角色分布条形图 |
| 02-5 | `lab/diagrams/02_missing_rate_by_column.png` | Yes | `lab/diagrams/02_missing_rate_by_column.png` | 缺失率分布条形图 |

### 4.3 Workflow 03

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 03-1 | `products/reports/quality_report.md` | Yes | `products/reports/quality_report.md` | 质量评估报告 |
| 03-2 | `lab/scripts/quality_check.py` | Yes | `lab/scripts/quality_check.py` | 质量检查脚本 |
| 03-3 | `lab/diagrams/03_missing_rate_bar.png` | Yes | `lab/diagrams/03_missing_rate_bar.png` | 缺失率分布条形图 |
| 03-4 | `lab/diagrams/03_outlier_boxplot.png` | Yes | `lab/diagrams/03_outlier_boxplot.png` | 异常值箱线图 |
| 03-5 | `lab/diagrams/03_correlation_heatmap.png` | Yes | `lab/diagrams/03_correlation_heatmap.png` | 相关性热力图 |
| 03-6 | `lab/diagrams/03_defect_severity.png` | Yes | `lab/diagrams/03_defect_severity.png` | 缺陷严重等级分布图 |
| 03-7 | `lab/diagrams/03_missing_pattern.png` | Yes | `lab/diagrams/03_missing_pattern.png` | 缺失模式矩阵 |

### 4.4 Workflow 04

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 04-1 | `products/reports/data_split_plan.md` | Yes | `products/reports/data_split_plan.md` | 切分策略报告 |
| 04-2 | `products/data/train.csv` | Yes | `products/data/train.csv` | 训练集 |
| 04-3 | `products/data/val.csv` | Yes | `products/data/val.csv` | 验证集 |
| 04-4 | `products/data/test.csv` | Yes | `products/data/test.csv` | 测试集 |
| 04-5 | `lab/scripts/data_split.py` | Yes | `lab/scripts/data_split.py` | 切分脚本 |
| 04-6 | `lab/diagrams/04_target_distribution_split.png` | Yes | `lab/diagrams/04_target_distribution_split.png` | Y 分布对比图 |
| 04-7 | `lab/diagrams/04_feature_distribution_overlay.png` | Yes | `lab/diagrams/04_feature_distribution_overlay.png` | 特征分布叠加图 |
| 04-8 | `lab/diagrams/04_sample_size_split.png` | Yes | `lab/diagrams/04_sample_size_split.png` | 样本量分布饼图 |

## 5. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
