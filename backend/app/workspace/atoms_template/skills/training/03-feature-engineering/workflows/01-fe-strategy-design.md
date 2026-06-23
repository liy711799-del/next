# Workflow 01: FE策略设计（清洗 + 编码/缩放 + 特征构造）

> 基于上游分析报告，依次设计数据清洗、编码/缩放、特征构造三阶段策略，生成对应的代码片段和策略记录表。不执行代码、不产出最终数据。

## 前置依赖

- `products/reports/quality_report.md`（质量评估，含缺陷清单）
- `products/reports/data_profile_report.md`（数据画像）
- `products/reports/data_split_plan.md`（切分方案）
- `products/reports/schema_report.md`（Schema 审计，列类型）
- `products/reports/correlation_report.md`（相关性分析）
- `products/reports/pattern_report.md`（多变量模式）
- `products/reports/baseline_report.md`（基线表现）

---

## 阶段 A: 数据清洗策略

### A.1 读取质量报告并提取清洗需求

从 `quality_report.md` 中提取以下信息，填入清洗需求表：

| 缺陷类型 | 涉及列 | 严重程度 | 报告中的具体发现 | 建议策略 |
|----------|--------|----------|-----------------|---------|
| 缺失值 | ${COL} | Critical/Warning/Info | ${FINDING} | ${STRATEGY} |
| 异常值 | ${COL} | Critical/Warning/Info | ${FINDING} | ${STRATEGY} |
| 重复值 | - | Warning | ${COUNT} 行重复 | 去重 |
| 不合理值 | ${COL} | Critical | ${CONSTRAINT_VIOLATION} | 修正/删除 |

### A.2 设计多组清洗策略

**必须设计 5 组不同的清洗策略**，前 3 组在"保守→标准→激进"维度上变化，e4/e5 按场景特化：

| 策略环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 缺失值（< 5%） | 均值/中位数 | KNN(k=5) | KNN(k=3)+指示器 | **模态专属**：文本→前向/回向；时序→插值(spline) | 同 e2 |
| 缺失值（5%-30%） | KNN(k=5) | MICE | KNN(k=3)+指示器 | **模态专属**：文本→预训练模型推断；时序→季节性分解后填充 | 同 e3 |
| 缺失值（30%-50%） | 指示器+填充 | 模型预测填充 | 删除列 | **模态专属**：保留+特殊标记（模态信息不丢失） | 删除列 |
| 缺失值（> 50%） | 保留（特殊值） | 删除列 | 删除列+代理 | **模态专属**：保留+代理特征（如文本长度替代缺失文本） | 删除列+代理 |
| 异常值处理 | 保留 | Winsorize(P5-P95) | IQR 过滤删除 | **模态专属**：时序→STL分解后替换异常；文本→长度截断 | RobustScaler 自动抗异常 |
| 重复值处理 | 去重 | 去重+记录 | 去重+分析 | 去重 | 去重 |
| 不合理值处理 | 修正为 NaN | 截断到范围 | 删除行 | 修正为 NaN | 截断到范围 |

**每组策略定位与预期效果**：

| 策略组 | 定位 | 预期效果 | 适用场景 |
|--------|------|---------|---------|
| e1 | 保守基线 | 最小化数据修改，保留原始信息 | 数据质量较高、模型鲁棒（树模型） |
| e2 | 标准策略 | 平衡修复与保留 | 一般数据质量、线性/距离模型 |
| e3 | 激进策略 | 最大化数据清洗，去除噪声 | 数据质量差、异常值多 |
| e4 | 模态特化 | 按数据模态（文本/时序/图）定制清洗策略 | 数据模态非表格（文本/时序/图） |
| e5 | 降维特化 | 抗异常 + 为后续重降维做准备 | 超高维（p > 500）、含大量异常值 |

### A.3 清洗策略记录表

| 策略组 | 缺失值策略 | 异常值策略 | 重复值策略 | 不合理值策略 | 模态专属处理 | 预期特征保留率 |
|--------|-----------|-----------|-----------|-------------|-------------|---------------|
| e1 | ${CLEAN_MISS_1} | ${CLEAN_OUT_1} | 去重 | ${CLEAN_INV_1} | 无 | ${RETAIN_PCT_1}% |
| e2 | ${CLEAN_MISS_2} | ${CLEAN_OUT_2} | 去重 + 记录 | ${CLEAN_INV_2} | 无 | ${RETAIN_PCT_2}% |
| e3 | ${CLEAN_MISS_3} | ${CLEAN_OUT_3} | 去重 + 分析 | ${CLEAN_INV_3} | 无 | ${RETAIN_PCT_3}% |
| e4 | ${CLEAN_MISS_4} | ${CLEAN_OUT_4} | 去重 | ${CLEAN_INV_4} | ${MODALITY_SPECIFIC_4} | ${RETAIN_PCT_4}% |
| e5 | ${CLEAN_MISS_5} | ${CLEAN_OUT_5} | 去重 | ${CLEAN_INV_5} | 无 | ${RETAIN_PCT_5}% |

---

## 阶段 B: 编码与缩放策略

### B.1 列类型确认与编码策略选择

根据 schema_report，确认每列的最终类型并选择编码策略：

| 列名 | 最终类型 | 唯一值数 | 编码策略 | 选择理由 |
|------|---------|---------|---------|---------|
| ${COL1} | categorical | ${N1} | One-Hot / Target / Frequency / Ordinal | ${REASON1} |

### B.2 设计多组编码/缩放策略

**在已有的 5 组实验基础上**，为编码/缩放环节设计策略变化：

| 策略环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 低基数类别（≤10） | OneHot | OneHot | OneHot | **模态专属**：文本→词袋/TF-IDF；时序→周期 sin/cos 编码 | OneHot |
| 中基数类别（10-50） | Ordinal | Target(CV) | Target+平滑 | **模态专属**：文本→预训练词嵌入；图→节点类型嵌入 | Target(CV) |
| 高基数类别（>50） | Frequency | Hashing(n=128) | Target+Embedding | **模态专属**：文本→BERT CLS(768维)；图→Node2Vec(64/128维) | Hashing(n=64) |
| 数值缩放 | 不缩放 | Standard+Robust | MinMax+Power | **模态专属**：文本→L2归一化；时序→差分后缩放 | RobustScaler（统一） |
| 偏态修正 | 不处理 | log1p | Yeo-Johnson+Quantile | **模态专属**：时序→对数差分；文本→TF-IDF天然抗偏态 | Yeo-Johnson |

### B.3 编码/缩放策略记录表

| 策略组 | 低基数编码 | 中基数编码 | 高基数编码 | 数值缩放 | 偏态修正 | 模态专属 | 预期列数变化 |
|--------|-----------|-----------|-----------|---------|---------|---------|-------------|
| e1 | OneHot | Ordinal | Frequency | 不缩放 | 不处理 | 无 | ${COLS_1} |
| e2 | OneHot | Target(CV) | Hashing | Standard/Robust | log1p | 无 | ${COLS_2} |
| e3 | OneHot | Target+平滑 | Embedding | MinMax+Power | Yeo-Johnson | 无 | ${COLS_3} |
| e4 | ${ENC_4_LOW} | ${ENC_4_MED} | ${ENC_4_HIGH} | ${ENC_4_NUM} | ${ENC_4_SKEW} | ${MODALITY_SPECIFIC_4} | ${COLS_4} |
| e5 | OneHot | Target(CV) | Hashing(n=64) | RobustScaler | Yeo-Johnson | 无 | ${COLS_5} |

---

## 阶段 C: 特征构造策略

### C.1 确定特征构造策略

根据数据模态和任务类型，选择特征构造策略：

| 数据模态 | 任务类型 | 构造策略 | 优先级 |
|---------|---------|---------|--------|
| 表格 | 分类/回归 | 交互特征 + 多项式 + 业务衍生 | 高 |
| 时序 | 分类/回归 | 滞后 + 滚动统计 + 季节性 | 高 |
| 文本 | 分类 | TF-IDF / 预训练嵌入 | 高 |
| 图 | 分类/回归 | 节点结构 + 图嵌入 | 中 |

### C.2 设计多组特征构造策略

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

### C.3 特征构造策略记录表

| 策略组 | 行级统计 | 比率特征 | 多项式 | 分箱 | 模态专属特征 | 预期构造特征数 |
|--------|---------|---------|--------|------|-------------|---------------|
| e1 | 不构造 | 业务定义 | 不构造 | 不构造 | 无 | ${N_1} |
| e2 | row_mean/std | 业务+Top3 MI | 2阶(Top5) | 等频5 | 基础模态特征 | ${N_2} |
| e3 | 全部4种 | 全部对 | 2阶(Top10) | 决策树+等频 | 增强模态特征 | ${N_3} |
| e4 | ${STATS_4} | ${RATIO_4} | ${POLY_4} | ${BIN_4} | **完整模态体系** | ${N_4} |
| e5 | row_mean | 业务定义 | 不构造 | 不构造 | 最小模态特征 | ${N_5} |

---

## 代码片段模板

为每组策略生成三段可复用的代码片段，后续将合并到完整实验代码中：

### 清洗代码模板

```python
def clean_{experiment_id}(train_df, val_df, test_df, quality_report):
    """
    实验 {experiment_id} 的数据清洗函数。
    策略：{STRATEGY_DESCRIPTION}
    依据：quality_report 中的 {FINDING_REF}
    """
    import pandas as pd
    import numpy as np
    from sklearn.impute import KNNImputer, SimpleImputer
    from sklearn.pipeline import Pipeline

    # === 清洗管道定义 ===
    # 1. 缺失值处理
    # 2. 异常值处理
    # 3. 重复值处理
    # 4. 不合理值修正
    # fit on train only, transform on val/test

    return train_clean, val_clean, test_clean, cleaning_pipeline
```

### 编码/缩放代码模板

```python
def encode_scale_{experiment_id}(train_df, val_df, test_df, schema_report):
    """
    实验 {experiment_id} 的编码与缩放函数。
    策略：{ENCODING_DESCRIPTION}
    依据：data_profile_report 中的分布分析
    """
    from sklearn.preprocessing import (
        OneHotEncoder, StandardScaler, RobustScaler,
        MinMaxScaler, PowerTransformer, QuantileTransformer,
        OrdinalEncoder
    )
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline

    # === 类别编码管道 ===
    # Target Encoding 必须使用 k-fold CV

    # === 数值缩放管道 ===
    # fit on train only, transform on val/test

    return train_encoded, val_encoded, test_encoded, encoding_pipeline
```

### 特征构造代码模板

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
    # === 比率特征 ===
    # === 多项式/交互特征 ===
    # === 分箱特征 ===
    # === 模态专属特征（e4 重点）===
    # === 时序特征（若适用）===（严格遵守时间因果，无未来信息）
    # === 构造后共线性检查 ===（VIF < 10, |r| < 0.95）

    return train_constructed, val_constructed, test_constructed, construction_log
```

---

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 清洗策略卡片 | `lab/strategies/cleaning_strategy.md` | lab |
| 编码/缩放策略卡片 | `lab/strategies/encoding_scaling_strategy.md` | lab |
| 特征构造策略卡片 | `lab/strategies/construction_strategy.md` | lab |
| 清洗代码片段 | `lab/scripts/cleaning_snippets/` (e1_clean.py ~ e5_clean.py, 共 5 个) | lab |
| 编码/缩放代码片段 | `lab/scripts/encoding_scaling_snippets/` (e1_encode.py ~ e5_encode.py, 共 5 个) | lab |
| 特征构造代码片段 | `lab/scripts/construction_snippets/` (e1_construct.py ~ e5_construct.py, 共 5 个) | lab |
| 清洗策略记录表 | `lab/configs/cleaning_strategies.yaml` | lab |
| 编码/缩放策略记录表 | `lab/configs/encoding_scaling_strategies.yaml` | lab |
| 特征构造策略记录表 | `lab/configs/construction_strategies.yaml` | lab |

## 闸门确认 (Gate Check)
- [ ] `lab/strategies/cleaning_strategy.md`、`encoding_scaling_strategy.md`、`construction_strategy.md` 已生成
- [ ] `lab/scripts/cleaning_snippets/` (e1~e5)、`encoding_scaling_snippets/` (e1~e5)、`construction_snippets/` (e1~e5) 共 15 个代码片段已生成
- [ ] `lab/configs/cleaning_strategies.yaml`、`encoding_scaling_strategies.yaml`、`construction_strategies.yaml` 已生成
- [ ] 清洗策略已设计完成，引用了 quality_report 的具体发现
- [ ] 编码/缩放策略已设计完成，Target Encoding 使用 k-fold CV
- [ ] 特征构造策略已设计完成，引用了 correlation_report/pattern_report 的具体发现
- [ ] 时序特征无前向泄漏（仅用 t 及之前信息）
- [ ] 5 组策略在至少一个环节上与其他组不同，覆盖"保守→标准→激进"范围
- [ ] 可进入下一 Workflow
