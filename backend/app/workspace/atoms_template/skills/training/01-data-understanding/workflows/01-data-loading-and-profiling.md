# Workflow 1: 数据加载与统计画像 (Data Loading & Profiling)

## 目标

在原始数据上完成全面的统计画像：样本量、特征量、类型分布、数值统计、缺失率、唯一值、分布形态。为后续 Schema 审计和质量评估提供基础。

> **前置依赖**：原始数据文件已置于 `input/raw/` 目录。

## 输入

- `input/raw/` 目录下的原始数据文件（CSV/Excel/Parquet/文本等）

## 步骤

### Step 1: 数据源盘点（Data Inventory）

至少列出以下字段：
- **文件路径**：`input/raw/` 下的完整路径
- **文件格式**：CSV/Excel/Parquet/JSON/文本文件
- **文件大小**：MB/GB
- **编码**：utf-8/utf-8-sig/gbk/latin1（文本类数据必须确认）
- **行数**：总样本数（含/不含表头）
- **列数**：总特征数
- **时间范围**（若有时序列）：起止时间、时区
- **分隔符**（CSV）：`,`/`;`/`\t`/其他

**产出**：记录到 `lab/data_inventory.md`（过程文件）。

### Step 2: 数据加载与初步检查

1. 尝试以不同编码/分隔符加载（失败时自动重试）
2. 确认加载成功：打印 `shape`、`dtypes`、前 5 行
3. 检查表头是否包含空格/特殊字符/重复列名
4. 确认 X 列和 Y 列与用户描述一致

### Step 3: 数值列统计画像

对每个数值列计算：
- **基础统计**：count、mean、std、min、P25、P50、P75、max
- **缺失率**：`isna().sum() / len(df) * 100`
- **零值比例**：`(df[col] == 0).sum() / len(df) * 100`
- **唯一值数量**：`nunique()`
- **偏度（skewness）**：识别长尾分布（|skew| > 1 标记为长尾）
- **峰度（kurtosis）**：识别尖峰/平峰分布
- **分布形态分类**：正态/长尾/零膨胀/双峰/多峰/均匀（基于直方图+统计量）

### Step 4: 分类列统计画像

对每个分类列计算：
- **类别数量**：`nunique()`
- **各类别频次**：`value_counts()` 前 20
- **缺失率**
- **高基数标记**：`nunique() > 50` 标记为高基数（需要特殊编码策略）
- **类别不平衡标记**：最大类别占比 > 80% 标记为不平衡

### Step 5: 时间列分析（若存在时间索引）

- **时间范围**：min/max、覆盖天数/小时数
- **采样频率**：相邻时间差分布（P50/P90/P95）
- **时间间隔稳定性**：CV 值判断是否规律采样
- **缺失时间段**：识别大间隔断点

### Step 7: 文本数据分析（若数据模态为文本）

- **文本总数**
- **文本长度分布**：字符数/词数（mean/std/min/max/P50/P95）
- **词表大小**：去重后词数
- **平均句长**：词数/句数
- **语言分布**（若多语言）：各语言占比
- **空文本比例**

### Step 6: 可视化图表生成

**强制生成以下图表**，保存到 `lab/diagrams/` 目录：

| 图表名称 | 文件名 | 说明 |
|---------|--------|------|
| 数值列分布直方图 | `01_numerical_distribution.png` | 每个数值列的直方图叠加 KDE 曲线，标注 mean/std |
| 分类列类别分布条形图 | `01_categorical_distribution.png` | Top-20 类别的频次条形图（每列一张） |
| 缺失矩阵热力图 | `01_missing_matrix.png` | 按列展示 missing_rate，颜色深浅表示缺失率高低 |
| 类别不平衡环形图 | `01_class_imbalance.png` | Y 列或高基数列的类别占比环形图 |
| 相关性热力图（数值列） | `01_correlation_heatmap.png` | 数值列间的 Pearson 相关性矩阵热力图 |

**生成规范**：
- 图表尺寸：1200×800px（分布图）、1600×1000px（热力图）
- 字体：含中文标题/轴标签时须先 `setup_cjk()`（`lab/scripts/matplotlib_cjk.py`），禁止硬编码 SimHei
- 颜色：使用色盲友好的调色板
- 每张图表必须有标题、坐标轴标签、图例（如有）
- 文件命名统一为 `{workflow_id}_{chart_name}.png`

### Step 7: 生成画像报告

将 Step 3-5 的分析结果和 Step 6 的图表路径汇总填入 `products/reports/data_profile_report.md`（使用模板 `templates/data_profile_report.md.tpl`）。

**强制要求**：
- 每个数值列必须有完整的统计行
- 每个分类列必须有类别分布行
- 分布形态必须有明确分类（不能留空）
- 必须包含 Top-5 缺失列和 Top-5 高基数列
- 报告中必须引用 Step 6 生成的图表路径（相对路径或嵌入引用）

## 产出物

- `lab/data_inventory.md`：数据源盘点清单（过程文件）
- `lab/scripts/data_profiling.py`：画像分析脚本（可独立运行）
- `products/reports/data_profile_report.md`：完整统计画像报告
- `lab/diagrams/01_numerical_distribution.png`：数值列分布直方图
- `lab/diagrams/01_categorical_distribution.png`：分类列类别分布条形图
- `lab/diagrams/01_missing_matrix.png`：缺失矩阵热力图
- `lab/diagrams/01_class_imbalance.png`：类别不平衡环形图
- `lab/diagrams/01_correlation_heatmap.png`：相关性热力图

## 闸门（确认后进入下一 Workflow）

在进入 `workflows/02-schema-and-task-definition.md` 前，必须确认：
- **强制产出物是否齐全**：`data_inventory.md`、`data_profiling.py`、`data_profile_report.md` 已生成
- **可视化图表是否齐全**：5 张图表均已生成并保存到 `lab/diagrams/` 目录
- `data_profile_report.md` 已覆盖所有数值列和分类列，分布形态分类已填写
- `data_profile_report.md` 已引用所有图表的路径
- Top-5 缺失列和 Top-5 高基数列已标注
- 文本数据（若适用）的专项分析已完成
- 确认记录已追加到 `data_profile_report.md` 末尾（日期/确认人/结论）
