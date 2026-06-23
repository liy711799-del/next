# Workflow 1: 高级相关性分析 (Advanced Correlation Analysis)

## 目标

完成多维度的相关性分析：线性（Pearson）、单调（Spearman）、非线性（互信息）关系。识别高相关特征对和特征-目标关系，为特征工程提供依据。

> **前置依赖**：`@data-understanding` 全部完成，`products/data/train.csv` 可用。

## 输入

- `products/data/train.csv`
- `products/reports/schema_report.md`（了解任务类型和列角色）

## 步骤

### Step 1: 线性相关性（Pearson）

- 计算所有数值特征间的 Pearson 相关矩阵
- 计算各数值特征与 Y 的 Pearson 相关性
- 标记 |r| > 0.8 的特征对（高共线性风险）
- 标记与 Y 的 |r| > 0.5 的特征（强预测信号）

### Step 2: 单调相关性（Spearman）

- 计算所有数值特征间的 Spearman 秩相关矩阵
- 计算各数值特征与 Y 的 Spearman 相关性
- 标记 Spearman 与 Pearson 差异大的特征对（暗示非线性单调关系）

### Step 3: 非线性关系（互信息 Mutual Information）

- 计算各特征与 Y 的互信息（MI）
- **使用归一化互信息（NMI）进行跨特征排名**：`NMI(X,Y) = 2 × MI(X,Y) / (H(X) + H(Y))`，其中 H(X)、H(Y) 为各自的信息熵
- 注意：原始 MI 偏向高基数特征（cardinality bias），NMI 归一化后可消除此偏差，实现公平的跨特征比较
- NMI 排名 Top-20 特征列表
- 标记 NMI 高但 Pearson/Spearman 低的特征（纯非线性关系）

### Step 4: 特征-目标关系专项分析

根据任务类型选择分析方法：

**分类任务**：
| 分析方法 | 目的 |
|---------|------|
| ANOVA F-value | 数值特征在各类别间的均值差异 |
| Chi-Square | 分类特征与 Y 的独立性检验 |
| 各类别内的特征分布对比（KDE 叠加图） | 可视化类别分离度 |
| 互信息（分类版） | 特征与类别标签的信息共享量 |

**回归任务**：
| 分析方法 | 目的 |
|---------|------|
| 散点图矩阵（Top-5 特征 vs Y） | 可视化关系形态 |
| 多项式拟合（1-4 阶） | 识别非线性关系 |
| 分段回归探索 | 识别阈值效应 |

### Step 5: 高相关特征对分析（共线性检测）

- 标记 |Pearson r| > 0.8 的特征对
- 对每对高相关特征，建议保留策略：
  - 保留信息量更大的（方差更大/与 Y 相关性更高）
  - 保留业务可解释性更强的
  - 若两者都重要，考虑 PCA 或差分

### Step 6: 特征交互探索

- 两两特征交互与目标关系（Top-10 交互对）
- 交互效应强度排名
- 可视化建议：3D 散点图 / 交互热图 / 条件 KDE

### Step 7: 时序相关性（若数据模态为时序）

- 自相关函数（ACF）：各列自相关系数，滞后 1-50
- 偏自相关函数（PACF）：去除中间滞后影响
- 交叉相关函数（CCF）：特征 vs 目标的滞后相关性
- 识别最佳滞后阶数（最大 CCF 对应的 lag）

### Step 8: 生成相关性报告

将结果汇总填入 `products/reports/correlation_report.md`（使用模板 `templates/correlation_report.md.tpl`）。

**强制要求**：
- 三种相关性方法的结果必须完整列出
- 高相关特征对必须逐一列出并给出保留建议
- 特征-目标关系必须按任务类型给出专项分析
- 时序数据的 ACF/PACF/CCF 结果必须包含

## 产出物

- `products/reports/correlation_report.md`：相关性分析报告
- `lab/scripts/correlation_analysis.py`：相关性分析脚本（可独立运行）

## 闸门确认 (Gate Check)
- [ ] `products/reports/correlation_report.md` 已生成，三种相关性方法（Pearson/Spearman/NMI）结果完整
- [ ] `lab/scripts/correlation_analysis.py` 已生成，可独立运行
- [ ] 高相关特征对（|r| > 0.8）已逐一列出并给出保留建议
- [ ] 特征-目标关系已按任务类型给出专项分析
- [ ] 时序数据（若适用）：ACF/PACF/CCF 结果已包含
- [ ] 可进入下一 Workflow
