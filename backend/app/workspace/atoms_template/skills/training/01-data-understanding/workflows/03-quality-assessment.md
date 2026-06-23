# Workflow 3: 质量评估与异常检测 (Quality Assessment & Anomaly Detection)

## 目标

在数据上完成系统性的质量评估：缺失值模式、异常值检测、重复值、不合理值、泄漏嫌疑。产出可操作的质量缺陷清单。

> **前置依赖**：`workflows/02-schema-and-task-definition.md` 已完成，`products/reports/schema_report.md` 已确认。
>
> **强制输入**：本 workflow 的唯一数据输入是原始数据文件。禁止使用任何预处理后的数据。

## 输入

- `input/raw/` 原始数据文件
- `products/reports/schema_report.md`（来自 workflow 02）

## 步骤

### Step 1: 缺失值分析（Missing Value Analysis）

**按列统计**：
- 缺失率：`isna().sum() / len(df) * 100`
- 缺失模式：MCAR（完全随机）/ MAR（随机缺失）/ MNAR（非随机）
  - 使用缺失指示矩阵可视化辅助判断
- 连续缺失段：若有时间列，统计最长连续缺失段

**阈值分级**：
- 绿色：缺失率 < 5%（可接受）
- 黄色：5% ≤ 缺失率 < 20%（需注意）
- 橙色：20% ≤ 缺失率 < 50%（需处理）
- 红色：缺失率 ≥ 50%（建议排除或使用代理）

**缺失组合分析**：
- 统计"哪些列同时缺失"的模式（缺失模式矩阵）
- 若某样本的多列同时缺失，可能是同一数据源故障

### Step 2: 异常值检测（Outlier Detection）

**数值列异常值**：
- IQR 法：值 < Q1 - 1.5×IQR 或 > Q3 + 1.5×IQR 标记为异常
- Z-score 法：|z| > 3 标记为异常
- 对每个数值列输出：异常值数量、占比、具体值列表（Top-10）

**分类列异常值**：
- 罕见类别：出现次数 < 3 的类别
- 异常类别：与业务逻辑冲突的类别值（如性别列出现 "N/A" 且不是预定义类别）

**时间列异常**：
- 时间倒序：后一行时间早于前一行
- 极大间隔：相邻时间差 > P99 × 3
- 重复时间戳：同一时间点多行

### Step 3: 重复值检测

- **完全重复行**：所有列值完全相同的行
- **部分重复**：关键列（如 ID 列）重复但其他列不同
- 统计重复行数和占比

### Step 4: 不合理值检测（Constraint Violation）

基于业务逻辑和常识定义约束，逐一检查：

| 约束类型 | 示例 | 检查方法 |
|---------|------|---------|
| 范围约束 | 年龄 ≥ 0 且 ≤ 150 | `df['age'] < 0` 或 `> 150` |
| 逻辑约束 | 结束时间 ≥ 开始时间 | `df['end'] < df['start']` |
| 百分比约束 | 0 ≤ 比例 ≤ 100 | `df['ratio'] < 0` 或 `> 100` |
| 互斥约束 | 互斥类别不能同时出现 | 交叉检查 |
| 依赖约束 | 若 A=某值 则 B 不能为空 | 条件检查 |

### Step 5: 泄漏嫌疑排查（Leakage Pre-check）

**高相关性排查**：
- 计算所有 X 列与 Y 列的相关性（Pearson/Cramér's V）
- |r| > 0.99 的列标记为"高度可疑"
- 0.90 < |r| ≤ 0.99 的列标记为"需人工审核"

**列名/语义排查**：
- 列名是否暗示"未来信息"？（如 `actual_result`、`final_status`、`outcome`）
- 列值是否与 Y 完全一致或高度重合？
- 是否存在 Y 的重编码版本？（如 Y=0/1，某列也是 0/1 且 100% 一致）

**时间因果排查**：
- 是否存在"数据收集时不可能知道"的列？
  - 例如：预测客户是否会流失，但数据中包含 `cancellation_date`

**产出**：将可疑泄漏列逐一列出，标注怀疑原因和建议操作（排除/保留但标记）。

### Step 6: 类别不平衡分析（分类任务专属）

- Y 列各类别占比
- 不平衡比（IR）：最大类/最小类
- 若 IR > 10：严重不平衡，建议在 `quality_report.md` 中标注风险
- 若 IR > 50：极度不平衡，建议考虑重采样策略

### Step 6: 可视化图表生成

**生成以下图表**，保存到 `lab/diagrams/` 目录：

| 图表名称 | 文件名 | 说明 |
|---------|--------|------|
| 缺失率分布条形图 | `03_missing_rate_bar.png` | 按列展示缺失率，按严重程度排序，标注分级颜色（绿/黄/橙/红） |
| 异常值箱线图 | `03_outlier_boxplot.png` | 所有数值列的箱线图并排展示，异常点标红 |
| 相关性热力图（泄漏排查） | `03_correlation_heatmap.png` | X 列与 Y 列的相关性矩阵，\|r\| > 0.99 的单元格标红高亮 |
| 缺陷严重等级分布图 | `03_defect_severity.png` | Critical/Warning/Info 三级缺陷数量的饼图或条形图 |
| 缺失模式矩阵 | `03_missing_pattern.png` | 缺失模式矩阵热力图（行=样本，列=特征，深色=缺失） |

### Step 7: 生成质量报告

将所有分析结果和 Step 6 的图表路径汇总填入 `products/reports/quality_report.md`（使用模板 `templates/quality_report.md.tpl`）。

**强制要求**：
- 必须包含明确的"通过/不通过"结论
- 必须包含缺陷清单（按严重程度排序：Critical → Warning → Info）
- 每个缺陷必须包含：位置（列/行）、类型、影响、建议修复方案
- 泄漏排查结果必须显式列出
- 报告中必须引用 Step 6 生成的图表路径

## 产出物

- `products/reports/quality_report.md`：质量评估报告（含通过/不通过结论、缺陷清单、修复建议）
- `lab/scripts/quality_check.py`：质量检查脚本（可独立运行）
- `lab/diagrams/03_missing_rate_bar.png`：缺失率分布条形图
- `lab/diagrams/03_outlier_boxplot.png`：异常值箱线图
- `lab/diagrams/03_correlation_heatmap.png`：相关性热力图（泄漏排查）
- `lab/diagrams/03_defect_severity.png`：缺陷严重等级分布图
- `lab/diagrams/03_missing_pattern.png`：缺失模式矩阵

## 闸门（确认后进入下一 Workflow）

在进入 `workflows/04-data-split.md` 前，必须确认：
- **强制产出物是否齐全**：`quality_report.md`、`quality_check.py` 已生成
- **可视化图表是否齐全**：5 张图表均已生成并保存到 `lab/diagrams/` 目录
- `quality_report.md` 包含明确的"通过/不通过"结论
- `quality_report.md` 已引用所有图表的路径
- 缺陷清单按严重程度排序，每个缺陷有可操作的修复建议
- 泄漏排查已完成，可疑列已列出并标注原因
- 类别不平衡分析（若为分类任务）已完成并标注风险等级
- 确认记录已追加到 `quality_report.md` 末尾
