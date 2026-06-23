# Workflow 2: Schema 审计与任务类型判定 (Schema Audit & Task Definition)

## 目标

完成 Schema 级别的列审计（列名/类型/单位/角色），明确判定任务类型（分类/回归/聚类/异常检测等），并定义基线策略。

> **前置依赖**：`workflows/01-data-loading-and-profiling.md` 已完成，`products/reports/data_profile_report.md` 已确认。

## 输入

- `products/reports/data_profile_report.md`（来自 workflow 01）
- 用户提供的 X/Y 字段描述和业务背景

## 步骤

### Step 1: Schema 审计（列级审计）

对每一列完成以下审计：

**列身份**：
- 列名（原始名 + 规范化名：去除空格/特殊字符、统一大小写）
- 数据类型（int/float/object/datetime/bool）
- 业务角色：输入特征（X）/ 目标变量（Y）/ 元数据（ID/时间戳/权重）/ 排除列

**单位与口径**：
- 单位（如有）：kg/%/℃/USD/...
- 口径：原始值/归一化/对数变换/独热编码后
- 来源：数据字段名推断/用户提供/业务文档

**约束检查**：
- 最小值/最大值是否合理（如年龄列不应出现负数，百分比不应 > 100）
- 是否存在"未来信息"列（数据收集时间点上不可能知道的字段——这是泄漏的常见来源）

**产出**：`products/reports/schema_report.md`（使用模板 `templates/schema_report.md.tpl`）

### Step 2: 任务类型判定（Task Type Classification）

根据 Y 列特征判定任务类型：

| Y 列特征 | 判定任务类型 | 模态 |
|---------|-------------|------|
| 二值（0/1/True/False/是/否），仅 2 个类别 | 二分类 | 表格 |
| 离散值，3-20 个类别 | 多分类 | 表格 |
| 连续数值 | 回归 | 表格 |
| 时间序列上的连续值 | 时序回归 | 时序 |
| 无 Y 标签，需自动分组 | 聚类 | 表格 |
| 无 Y 标签，需识别异常 | 异常检测 | 表格 |
| 文本 + 连续标签 | 文本回归 | 文本 |
| 文本 + 分类标签 | 文本分类 | 文本 |
| 图结构 + 节点/图标签 | 图分类/节点分类 | 图 |

**判定逻辑**：
1. 若用户已明确指定任务类型，优先尊重用户指定
2. 否则基于 Y 列自动判定
3. 若 Y 列判定模糊（如连续值但只有 3-5 个唯一值），标记为"可疑"并在报告中说明

**强制要求**：任务类型必须在报告中明确写出，不得模糊描述。

### Step 3: 数据模态确认（Modality Confirmation）

独立于任务类型，确认数据模态：

| 模态特征 | 判定 |
|---------|------|
| 含时间索引 + 按时间排列 + 有序列依赖 | 时序模态 |
| 自然语言文本列 | 文本模态 |
| 节点 + 边/邻接矩阵 | 图模态 |
| 结构化行列数据 | 表格模态 |

### Step 4: 基线策略定义（Baseline Strategy）

根据任务类型 × 模态定义基线：

**分类任务**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| DummyClassifier(strategy='stratified') | 二分类/多分类 | AUC ≈ 0.5, Accuracy = random |
| DummyClassifier(strategy='prior') | 多分类（不平衡） | Accuracy = max class freq |
| DummyClassifier(strategy='most_frequent') | 任何分类 | Accuracy = max class freq |

**回归任务（表格）**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| DummyRegressor(strategy='mean') | 一般回归 | R² ≈ 0, MAE = std(Y) |
| DummyRegressor(strategy='median') | 有极端值的回归 | MedAE 基准 |

**回归任务（时序）**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| Naive forecast (last value) | 时序回归 | sMAPE 基准值 |
| Seasonal Naive | 强季节性时序 | sMAPE 基准值 |

**聚类任务**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| KMeans(k=先验已知) | 有类别数先验 | Silhouette |
| KMeans(k=2~10, 最优) | 无先验 | Silhouette, CH, DB |

**异常检测任务**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| IsolationForest(default) | 通用异常检测 | ROC-AUC ≈ 0.5 |

**文本分类任务**：
| 基线模型 | 适用场景 | 预期指标 |
|---------|---------|---------|
| TF-IDF + LogisticRegression | 通用文本分类 | F1 > majority |
| fastText | 大规模文本 | F1 基准值 |

### Step 5: 可视化图表生成

**生成以下图表**，保存到 `lab/diagrams/` 目录：

| 图表名称 | 文件名 | 说明 |
|---------|--------|------|
| 数据类型分布饼图 | `02_data_type_distribution.png` | 各数据类型（int/float/object/datetime/bool）的占比饼图 |
| 列角色分布条形图 | `02_column_role_distribution.png` | X 特征/Y 目标/元数据/排除列的数量分布 |
| 缺失率分布条形图 | `02_missing_rate_by_column.png` | 按列展示缺失率，按严重程度排序 |
| 任务类型判定树 | `02_task_decision_tree.png`（可选） | 任务类型判定的决策树可视化 |

### Step 6: 生成 Schema 报告

将 Step 1-4 的结果和 Step 5 的图表路径汇总填入 `products/reports/schema_report.md`（使用模板 `templates/schema_report.md.tpl`）。

**强制要求**：
- 每一列必须有完整的审计行（列名/类型/角色/单位/缺失率/约束）
- 任务类型必须明确写出，判定依据必须清楚
- 基线策略必须与任务类型匹配
- 可疑项必须标注并给出原因
- 报告中必须引用 Step 5 生成的图表路径

## 产出物

- `products/reports/schema_report.md`：Schema 审计报告（列审计 + 任务类型 + 基线策略）
- `lab/scripts/schema_audit.py`：Schema 审计脚本（可独立运行）
- `lab/diagrams/02_data_type_distribution.png`：数据类型分布饼图
- `lab/diagrams/02_column_role_distribution.png`：列角色分布条形图
- `lab/diagrams/02_missing_rate_by_column.png`：缺失率分布条形图

## 闸门（确认后进入下一 Workflow）

在进入 `workflows/03-quality-assessment.md` 前，必须确认：
- **强制产出物是否齐全**：`schema_report.md`、`schema_audit.py` 已生成
- **可视化图表是否齐全**：3 张图表均已生成并保存到 `lab/diagrams/` 目录
- `schema_report.md` 中每一列都有完整的审计行
- `schema_report.md` 已引用所有图表的路径
- 任务类型已明确判定，判定依据清楚
- 基线策略与任务类型匹配
- 可疑项已标注并说明原因
- 确认记录已追加到 `schema_report.md` 末尾
