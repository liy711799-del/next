# Workflow 03: 特征构造策略设计 (Feature Construction Strategy Design)

> 基于上游分析报告和领域知识，设计多组特征构造策略，生成对应的代码片段。不执行构造、不产出构造后数据。

## 前置依赖

- `lab/strategies/encoding_scaling_strategy.md`（Workflow 02 编码/缩放策略）
- `products/reports/correlation_report.md`（相关性分析）
- `products/reports/pattern_report.md`（多变量模式）
- `products/reports/baseline_report.md`（基线表现）

## 执行步骤

### Step 1: 确定特征构造策略

根据数据模态和任务类型，选择特征构造策略：

| 数据模态 | 任务类型 | 构造策略 | 优先级 |
|---------|---------|---------|--------|
| 表格 | 分类/回归 | 交互特征 + 多项式 + 业务衍生 | 高 |
| 时序 | 分类/回归 | 滞后 + 滚动统计 + 季节性 | 高 |
| 文本 | 分类 | TF-IDF / 预训练嵌入 | 高 |
| 图 | 分类/回归 | 节点结构 + 图嵌入 | 中 |

### Step 2: 设计多组特征构造策略

**在已有的 5 组实验基础上**，为构造环节设计策略变化：

| 构造类型 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 行级统计特征 | 不构造 | row_mean+std | 全部4种 | **模态专属**：文本→句长/词数/情感分；时序→波动率/趋势斜率 | row_mean |
| 比率特征 | 业务定义 | 业务+Top3 MI | 全部对 | **模态专属**：文本→TF-IDF权重比；图→度/边权重比 | 仅业务定义 |
| 多项式特征 | 不构造 | 2阶(Top5 MI) | 2阶(Top10 MI)+交互 | **模态专属**：时序→自相关多项式；文本→TF-IDF交叉项 | 不构造（控制维度） |
| 分箱特征 | 不构造 | 等频5 | 决策树+等频 | **模态专属**：文本→长度分箱；时序→趋势分箱 | 不构造 |
| 时序特征 | lag_1 | lag_1/7+rolling_7 | lag_1/7/14+rolling_7/14+季节性 | **完整时序体系**：lag_1/7/14/30 + rolling_7/14/30 + 季节性 + diff + pct_change | lag_1+rolling_7 |
| 文本特征 | TF-IDF(1) | TF-IDF(2) | TF-IDF+情感+统计 | **完整文本体系**：TF-IDF(1-3)+BERT(768)+情感+统计+主题(LDA20) | TF-IDF(1)+L2 |
| 图特征 | 不构造 | 度+中心性 | 度+中心性+邻居+聚类系数 | **完整图体系**：度+中心性+pagerank+邻居统计+Node2Vec(64) | 度+pagerank |
| 降维预评估 | 不降维 | 评估 | 评估+预选 | **模态特化**：文本→SVD(100)；时序→PCA(95%) | **重降维预评估** |

### Step 3: 生成特征构造代码片段

为每组策略生成构造代码片段：

**代码模板结构**：

```python
def construct_{experiment_id}(train_df, val_df, test_df, correlation_report, pattern_report):
    """
    实验 {experiment_id} 的特征构造函数。
    策略：{CONSTRUCTION_DESCRIPTION}
    依据：correlation_report 中的 {CORR_REF}
         pattern_report 中的 {PATTERN_REF}
    """
    import pandas as pd
    import numpy as np
    from sklearn.preprocessing import PolynomialFeatures
    
    # === 行级统计特征 ===
    # {根据策略组选择}
    
    # === 比率特征 ===
    # {根据策略组选择，分母加 epsilon=1e-8}
    
    # === 多项式/交互特征 ===
    # {根据策略组选择，仅对 Top-N MI 特征}
    
    # === 分箱特征 ===
    # {根据策略组选择}
    
    # === 模态专属特征（e4 重点）===
    # {文本/时序/图，按模态选择}
    
    # === 时序特征（若适用）===
    # {严格遵守时间因果，无未来信息}
    
    # === 构造后共线性检查 ===
    # VIF < 10, |r| < 0.95
    
    return train_constructed, val_constructed, test_constructed, construction_log
```

### Step 4: 特征构造策略记录表

| 策略组 | 行级统计 | 比率特征 | 多项式 | 分箱 | 模态专属特征 | 预期构造特征数 |
|--------|---------|---------|--------|------|-------------|---------------|
| e1 | 不构造 | 业务定义 | 不构造 | 不构造 | 无 | ${N_1} |
| e2 | row_mean/std | 业务+Top3 MI | 2阶(Top5) | 等频5 | 基础模态特征 | ${N_2} |
| e3 | 全部4种 | 全部对 | 2阶(Top10) | 决策树+等频 | 增强模态特征 | ${N_3} |
| e4 | ${STATS_4} | ${RATIO_4} | ${POLY_4} | ${BIN_4} | **完整模态体系** | ${N_4} |
| e5 | row_mean | 业务定义 | 不构造 | 不构造 | 最小模态特征 | ${N_5} |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 特征构造策略卡片 | `lab/strategies/construction_strategy.md` | lab |
| 特征构造代码片段 | `lab/scripts/construction_snippets/` (e1_construct.py ~ e5_construct.py, 共 5 个) | lab |
| 特征构造策略记录表 | `products/configs/construction_strategies.yaml` | lab |

## 闸门（确认后进入下一 Workflow）

进入 Workflow 04 前，必须确认：

- [ ] 5 组特征构造策略已设计完成，e1-e3 按保守→激进，e4 模态特化（完整模态体系），e5 降维特化（最小构造）
- [ ] e4 的构造策略包含对应模态的完整特征体系（文本：TF-IDF+BERT+情感+统计+LDA；时序：全量滞后+滚动+季节性+差分；图：度+中心性+pagerank+邻居+Node2Vec）
- [ ] 所有构造策略引用了 correlation_report/pattern_report 的具体发现
- [ ] 时序特征无前向泄漏（仅用 t 及之前信息）
- [ ] 特征构造代码片段已生成（e1~e5，共 5 个）
- [ ] 确认记录已填写
