# 数据理解与画像交付自检清单（Readiness Checklist: Workflow 01-04）

> 在宣布"数据理解完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] 原始数据文件已置于 `input/raw/` 目录（CSV/Excel/Parquet/文本文件等），文件路径可访问。
- [ ] 用户已提供 X/Y 字段描述和业务背景（若无 Y 字段则自动判定为无监督任务）。
- [ ] Python 3.10+ 环境可用，pandas/numpy/scipy 等核心依赖已安装。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-04）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单（含文件名/路径）：data_profile_report.md、schema_report.md、quality_report.md、data_split_plan.md。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/`，最终交付输出至 `products/`，且每一步标明输出落点。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制（无漏项、无概括省略）。
- [ ] 若执行中调整交付物，已更新统一 plan 并再次获得用户确认（有记录可追溯）。

## 2. 数据加载与画像 (Data Loading & Profiling)
- [ ] 数据文件读取成功，文件格式/编码/大小/行数/列数已记录到 data_profile_report.md。
- [ ] SHA256 已计算（所有原始数据文件），并写入 data_profile_report.md 的 reproducibility 区块。
- [ ] 所有数值列已完成统计描述（count/mean/std/min/25%/50%/75%/max）。
- [ ] 所有分类列已完成 value_counts 分析，类别平衡度（最大类别占比、minority_ratio）已计算。
- [ ] 缺失模式（MCAR/MAR/MNAR）已初步判定。
- [ ] 分布异常已识别并标注：零膨胀（zero_ratio > 50%）、长尾（skewness > 2 或 < -2）、多峰（Hartigan's Dip Test 或目视双峰）、类别不平衡（minority_ratio < 0.2）。
- [ ] 时序数据（如适用）：采样频率、缺失段、季节性分解已完成。
- [ ] 文本数据（如适用）：长度分布、词表大小、语言分布已分析。
- [ ] Top-5 缺失列和 Top-5 高基数列（unique_ratio > 0.8）已标注。
- [ ] **可视化图表已生成**（5 张）：
  - [ ] `lab/diagrams/01_numerical_distribution.png`：数值列分布直方图
  - [ ] `lab/diagrams/01_categorical_distribution.png`：分类列类别分布条形图
  - [ ] `lab/diagrams/01_missing_matrix.png`：缺失矩阵热力图
  - [ ] `lab/diagrams/01_class_imbalance.png`：类别不平衡环形图
  - [ ] `lab/diagrams/01_correlation_heatmap.png`：相关性热力图
- [ ] `products/reports/data_profile_report.md` 已引用所有图表路径。

## 3. Schema 审计与任务定义 (Schema Audit & Task Definition)
- [ ] schema_report.md 已生成，每一列都有完整的审计行（列名/类型/角色/单位/缺失率/约束）。
- [ ] 类型错误已识别并记录（数值存为字符串、日期未解析、布尔列含非 True/False 值）。
- [ ] datetime 列已正确解析为 datetime 类型，时区信息已处理。
- [ ] 任务类型已明确判定并固化：分类（二分类/多分类）/回归（表格/时序）/聚类/异常检测/文本分类。
- [ ] Y 列的分布已验证支持任务类型判定（分类：类别数 >= 2 且每类样本数 > 0；回归：Y 为连续值且 std > 0）。
- [ ] 数据模态已正确识别（表格/时序/文本/图），并记录了模态特定的分析发现。
- [ ] 可疑列（列名含 ID/flag/temp 等、全常量列、全空列）已标注并说明原因。
- [ ] **可视化图表已生成**（3 张）：
  - [ ] `lab/diagrams/02_data_type_distribution.png`：数据类型分布饼图
  - [ ] `lab/diagrams/02_column_role_distribution.png`：列角色分布条形图
  - [ ] `lab/diagrams/02_missing_rate_by_column.png`：缺失率分布条形图
- [ ] `products/reports/schema_report.md` 已引用所有图表路径。

## 4. 质量评估 (Quality Assessment)
- [ ] quality_report.md 包含明确的"通过/不通过"结论。
- [ ] 缺失值分析：按列统计 missing_rate，High 级缺陷（目标列缺失率 > 30%、主键列缺失）已标注。
- [ ] 异常值分析：IQR 或 Z-score 方法已执行，异常样本数和比例已记录。
- [ ] 重复值分析：主键唯一性已验证，完全重复行和部分重复行数已统计。
- [ ] 不合理值检测：业务规则校验已执行（如年龄 > 150、概率不在 [0,1]、日期在未来等）。
- [ ] 泄漏嫌疑排查：与目标 |r| > 0.99 的特征已识别并标注泄漏风险（可能是目标的变换或后代）。
- [ ] 类别不平衡分析（如为分类任务）：minority_ratio 已计算，风险等级已标注（< 0.1 Critical, < 0.2 Warning, >= 0.2 OK）。
- [ ] 缺陷清单已按 High/Med/Low 严重等级分类，每条缺陷包含：影响列、缺失率/异常数、修复建议。
- [ ] High 级缺陷已在进入 Phase 2 前修复或记录回退原因。
- [ ] **可视化图表已生成**（5 张）：
  - [ ] `lab/diagrams/03_missing_rate_bar.png`：缺失率分布条形图
  - [ ] `lab/diagrams/03_outlier_boxplot.png`：异常值箱线图
  - [ ] `lab/diagrams/03_correlation_heatmap.png`：相关性热力图（泄漏排查）
  - [ ] `lab/diagrams/03_defect_severity.png`：缺陷严重等级分布图
  - [ ] `lab/diagrams/03_missing_pattern.png`：缺失模式矩阵
- [ ] `products/reports/quality_report.md` 已引用所有图表路径。

## 5. 数据切分 (Data Split)
- [ ] data_split_plan.md 已生成，包含：train/val/test 切分比例、随机种子（整数）、分层策略。
- [ ] 分类任务：StratifiedSplit 已使用，train/val/test 的 Y 分布一致性已验证（各类别比例差异 < 5%）。
- [ ] 时序任务：按时间顺序切分（禁止 shuffle），切分点已记录（train 结束时间、val 结束时间）。
- [ ] 切分后验证：三集合的目标分布一致性已通过 KS 检验（p > 0.05）。
- [ ] 切分后的数据文件已保存到 `products/data/train.csv`、`products/data/val.csv`、`products/data/test.csv`。
- [ ] 随机种子已固化，后续所有实验必须复用同一种子和切分策略。
- [ ] 切分脚本 `lab/scripts/data_split.py` 可独立运行且带随机种子。
- [ ] **可视化图表已生成**（3-4 张）：
  - [ ] `lab/diagrams/04_target_distribution_split.png`：train/val/test Y 分布对比图
  - [ ] `lab/diagrams/04_feature_distribution_overlay.png`：关键特征分布叠加图
  - [ ] `lab/diagrams/04_sample_size_split.png`：样本量分布饼图
- [ ] `products/reports/data_split_plan.md` 已引用所有图表路径。

## 6. 跨 Workflow 一致性
- [ ] data_profile_report.md 中的 SHA256 与原始数据文件计算结果一致。
- [ ] schema_report.md 中的列数与 data_profile_report.md 中的列数一致。
- [ ] quality_report.md 中的缺陷清单与 data_profile_report.md 中的缺失/异常发现一致。
- [ ] data_split_plan.md 中的 train/val/test 样本数之和等于 data_profile_report.md 中的总样本数。
- [ ] data_split_plan.md 中的 task_type 与 schema_report.md 中的任务判定一致。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。
- [ ] 本 skill 的产出物与下游 skill（深层分析、特征工程）的输入要求对齐。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 数据画像 | 通过/需返工 | | High/Med/Low | |
| Schema 审计 | 通过/需返工 | | High/Med/Low | |
| 质量评估 | 通过/需返工 | | High/Med/Low | |
| 数据切分 | 通过/需返工 | | High/Med/Low | |
| 可视化图表（共 16-17 张） | 齐全/缺失 | | High | |
| SHA256 一致性 | 一致/不一致 | | High | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
