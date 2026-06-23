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
- **SHA256**（强制）：每个原始数据文件的 SHA256 哈希值，用于全程可复现性追踪

**SHA256 计算方法**：
```python
import hashlib
sha256 = hashlib.sha256(open("input/raw/train.csv", "rb").read()).hexdigest()
```

**产出**：记录到 `lab/data_inventory.md`（过程文件）。SHA256 值必须同步写入后续的 `data_profile_report.md`、`data_split_plan.md`、`config.json` 中。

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

### Step 6: 文本数据分析（若数据模态为文本）

- **文本总数**
- **文本长度分布**：字符数/词数（mean/std/min/max/P50/P95）
- **词表大小**：去重后词数
- **平均句长**：词数/句数
- **语言分布**（若多语言）：各语言占比
- **空文本比例**

### Step 7: 生成画像报告

将 Step 3-5 的分析结果汇总填入 `products/reports/data_profile_report.md`（使用模板 `templates/data_profile_report.md.tpl`）。

**强制要求**：
- 每个数值列必须有完整的统计行
- 每个分类列必须有类别分布行
- 分布形态必须有明确分类（不能留空）
- 必须包含 Top-5 缺失列和 Top-5 高基数列

## 产出物

- `lab/data_inventory.md`：数据源盘点清单（过程文件）
- `lab/scripts/data_profiling.py`：画像分析脚本（可独立运行）
- `products/reports/data_profile_report.md`：完整统计画像报告

## 闸门确认 (Gate Check)
- [ ] `lab/data_inventory.md` 已生成，含文件数量/格式/编码/行数/列数/SHA256
- [ ] `lab/scripts/data_profiling.py` 已生成，可独立运行
- [ ] `products/reports/data_profile_report.md` 已生成，覆盖所有数值列和分类列的统计画像
- [ ] SHA256 已计算并写入 data_profile_report.md
- [ ] 分布形态分类已完成（零膨胀/长尾/多峰/类别不平衡）
- [ ] 可进入下一 Workflow
