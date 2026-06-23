# 策略卡片 (Strategy Card) — 实验 {experiment_id}

> 实验定位：{POSITIONING}（保守/标准/激进/模态特化/降维特化）

## 策略总览

| 环节 | 方法 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 数据清洗 | {CLEANING_METHOD} | {CLEANING_PARAMS} | {CLEANING_EFFECT} | {CLEANING_REF} |
| 编码/缩放 | {ENCODING_METHOD} | {ENCODING_PARAMS} | {ENCODING_EFFECT} | {ENCODING_REF} |
| 特征构造 | {CONSTRUCTION_METHOD} | {CONSTRUCTION_PARAMS} | {CONSTRUCTION_EFFECT} | {CONSTRUCTION_REF} |
| 降维 | {DIM_METHOD} | {DIM_PARAMS} | {DIM_EFFECT} | {DIM_REF} |
| 特征选择 | {SELECTION_METHOD} | {SELECTION_PARAMS} | {SELECTION_EFFECT} | {SELECTION_REF} |

## 详细策略

### 1. 数据清洗

- **缺失值**：{MISSING_STRATEGY}
- **异常值**：{OUTLIER_STRATEGY}
- **重复值**：{DUPLICATE_STRATEGY}
- **不合理值**：{INVALID_STRATEGY}

### 2. 编码/缩放

- **低基数类别（≤10）**：{LOW_CARD_ENCODING}
- **中基数类别（10-50）**：{MED_CARD_ENCODING}
- **高基数类别（>50）**：{HIGH_CARD_ENCODING}
- **数值缩放**：{NUMERICAL_SCALING}
- **偏态修正**：{SKEW_TRANSFORM}

### 3. 特征构造

- **行级统计**：{ROW_STATS}
- **比率特征**：{RATIO_FEATURES}
- **多项式/交互**：{POLYNOMIAL}
- **分箱**：{BINNING}
- **模态特征**：{MODALITY_FEATURES}

### 4. 降维

- **方法**：{DIM_METHOD}
- **参数**：{DIM_PARAMS}
- **输入维度**：{DIM_INPUT}
- **输出维度**：{DIM_OUTPUT}

### 5. 特征选择

- **方差过滤**：{VARIANCE_FILTER}
- **过滤法**：{FILTER_METHOD}
- **嵌入法**：{EMBEDDED_METHOD}
- **包装法**：{WRAPPER_METHOD}
- **投票阈值**：{VOTE_THRESHOLD}
- **共线处理**：{COLLINEARITY_HANDLING}

## 预期结果

- **最终特征数**：{FINAL_COUNT}
- **过拟合风险**：{OVERFIT_RISK}（低/中/高）
- **适用模型**：{SUITABLE_MODELS}
- **代码执行时间（预计）**：{ESTIMATED_TIME}
