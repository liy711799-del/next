# Workflow 02: 编码与缩放策略设计 (Encoding & Scaling Strategy Design)

> 根据列类型和数据分布设计编码/缩放策略，生成对应的代码片段。不执行编码、不产出编码后数据。

## 前置依赖

- `lab/strategies/cleaning_strategy.md`（Workflow 01 清洗策略）
- `products/reports/data_profile_report.md`（数据画像，列类型确认）

## 执行步骤

### Step 1: 列类型确认与编码策略选择

根据 schema_report，确认每列的最终类型并选择编码策略：

| 列名 | 最终类型 | 唯一值数 | 编码策略 | 选择理由 |
|------|---------|---------|---------|---------|
| ${COL1} | categorical | ${N1} | One-Hot / Target / Frequency / Ordinal | ${REASON1} |

### Step 2: 设计多组编码/缩放策略

**在已有的 5 组实验基础上**，为编码/缩放环节设计策略变化：

| 策略环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 低基数类别（≤10） | OneHot | OneHot | OneHot | **模态专属**：文本→词袋/TF-IDF；时序→周期 sin/cos 编码 | OneHot |
| 中基数类别（10-50） | Ordinal | Target(CV) | Target+平滑 | **模态专属**：文本→预训练词嵌入；图→节点类型嵌入 | Target(CV) |
| 高基数类别（>50） | Frequency | Hashing(n=128) | Target+Embedding | **模态专属**：文本→BERT CLS(768维)；图→Node2Vec(64/128维) | Hashing(n=64) |
| 数值缩放 | 不缩放 | Standard+Robust | MinMax+Power | **模态专属**：文本→L2归一化；时序→差分后缩放 | RobustScaler（统一） |
| 偏态修正 | 不处理 | log1p | Yeo-Johnson+Quantile | **模态专属**：时序→对数差分；文本→TF-IDF天然抗偏态 | Yeo-Johnson |

### Step 3: 生成编码/缩放代码片段

为每组策略生成编码/缩放代码片段：

**代码模板结构**：

```python
def encode_scale_{experiment_id}(train_df, val_df, test_df, schema_report):
    """
    实验 {experiment_id} 的编码与缩放函数。
    策略：{ENCODING_DESCRIPTION}
    依据：data_profile_report 中的分布分析
    """
    import pandas as pd
    from sklearn.preprocessing import (
        OneHotEncoder, StandardScaler, RobustScaler,
        MinMaxScaler, PowerTransformer, QuantileTransformer,
        OrdinalEncoder
    )
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.impute import SimpleImputer  # Target Encoding CV
    
    # === 类别编码管道 ===
    # {根据策略组选择 encoder}
    # Target Encoding 必须使用 k-fold CV
    
    # === 数值缩放管道 ===
    # {根据策略组选择 scaler}
    # fit on train only, transform on val/test
    
    return train_encoded, val_encoded, test_encoded, encoding_pipeline
```

### Step 4: 编码/缩放策略记录表

| 策略组 | 低基数编码 | 中基数编码 | 高基数编码 | 数值缩放 | 偏态修正 | 模态专属 | 预期列数变化 |
|--------|-----------|-----------|-----------|---------|---------|---------|-------------|
| e1 | OneHot | Ordinal | Frequency | 不缩放 | 不处理 | 无 | ${COLS_1} |
| e2 | OneHot | Target(CV) | Hashing | Standard/Robust | log1p | 无 | ${COLS_2} |
| e3 | OneHot | Target+平滑 | Embedding | MinMax+Power | Yeo-Johnson | 无 | ${COLS_3} |
| e4 | ${ENC_4_LOW} | ${ENC_4_MED} | ${ENC_4_HIGH} | ${ENC_4_NUM} | ${ENC_4_SKEW} | ${MODALITY_SPECIFIC_4} | ${COLS_4} |
| e5 | OneHot | Target(CV) | Hashing(n=64) | RobustScaler | Yeo-Johnson | 无 | ${COLS_5} |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 编码/缩放策略卡片 | `lab/strategies/encoding_scaling_strategy.md` | lab |
| 编码/缩放代码片段 | `lab/scripts/encoding_scaling_snippets/` (e1_encode.py ~ e5_encode.py, 共 5 个) | lab |
| 编码/缩放策略记录表 | `products/configs/encoding_scaling_strategies.yaml` | lab |

## 闸门（确认后进入下一 Workflow）

进入 Workflow 03 前，必须确认：

- [ ] 5 组编码/缩放策略已设计完成，e1-e3 按保守→激进，e4 模态特化，e5 降维特化
- [ ] e4 的编码策略按数据模态定制（文本/时序/图各有专属编码）
- [ ] Target Encoding 策略必须使用 k-fold CV 方式（代码中包含 CV 逻辑）
- [ ] 编码/缩放代码片段已生成（e1~e5，共 5 个）
- [ ] 编码/缩放策略卡片已输出
- [ ] 确认记录已填写
