# Workflow 01: 数据清洗策略设计 (Data Cleaning Strategy Design)

> 基于 Phase 1 质量评估报告的发现，设计数据清洗策略并生成可复用的清洗代码。不执行清洗、不产出清洗后数据。

## 前置依赖

- `products/reports/quality_report.md`（质量评估，含缺陷清单）
- `products/reports/data_profile_report.md`（数据画像）
- `products/reports/data_split_plan.md`（切分方案，已切分的 train/val/test）

## 执行步骤

### Step 1: 读取质量报告并提取清洗需求

从 `quality_report.md` 中提取以下信息，填入清洗需求表：

| 缺陷类型 | 涉及列 | 严重程度 | 报告中的具体发现 | 建议策略 |
|----------|--------|----------|-----------------|---------|
| 缺失值 | ${COL} | Critical/Warning/Info | ${FINDING} | ${STRATEGY} |
| 异常值 | ${COL} | Critical/Warning/Info | ${FINDING} | ${STRATEGY} |
| 重复值 | - | Warning | ${COUNT} 行重复 | 去重 |
| 不合理值 | ${COL} | Critical | ${CONSTRAINT_VIOLATION} | 修正/删除 |

### Step 2: 设计多组清洗策略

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

**每组策略必须有预期效果说明**：

| 策略组 | 定位 | 预期效果 | 适用场景 |
|--------|------|---------|---------|
| e1 | 保守基线 | 最小化数据修改，保留原始信息 | 数据质量较高、模型鲁棒（树模型） |
| e2 | 标准策略 | 平衡修复与保留 | 一般数据质量、线性/距离模型 |
| e3 | 激进策略 | 最大化数据清洗，去除噪声 | 数据质量差、异常值多 |
| e4 | 模态特化 | 按数据模态（文本/时序/图）定制清洗策略 | 数据模态非表格（文本/时序/图） |
| e5 | 降维特化 | 抗异常 + 为后续重降维做准备 | 超高维（p > 500）、含大量异常值 |

### Step 3: 生成清洗代码片段

为每组策略生成可复用的清洗代码片段，最终将合并到完整实验代码中。

**代码模板结构**：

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
    # {根据策略组选择 imputer}
    
    # 2. 异常值处理
    # {根据策略组选择 Winsorize / IQR / 保留}
    
    # 3. 重复值处理
    # 去重
    
    # 4. 不合理值修正
    # {根据 quality_report 的约束检查}
    
    # fit on train only
    # transform on val, test
    
    return train_clean, val_clean, test_clean, cleaning_pipeline
```

### Step 4: 清洗策略记录表

输出清洗策略记录表，用于后续代码组装：

| 策略组 | 缺失值策略 | 异常值策略 | 重复值策略 | 不合理值策略 | 模态专属处理 | 预期特征保留率 |
|--------|-----------|-----------|-----------|-------------|-------------|---------------|
| e1 | ${CLEAN_MISS_1} | ${CLEAN_OUT_1} | 去重 | ${CLEAN_INV_1} | 无 | ${RETAIN_PCT_1}% |
| e2 | ${CLEAN_MISS_2} | ${CLEAN_OUT_2} | 去重 + 记录 | ${CLEAN_INV_2} | 无 | ${RETAIN_PCT_2}% |
| e3 | ${CLEAN_MISS_3} | ${CLEAN_OUT_3} | 去重 + 分析 | ${CLEAN_INV_3} | 无 | ${RETAIN_PCT_3}% |
| e4 | ${CLEAN_MISS_4} | ${CLEAN_OUT_4} | 去重 | ${CLEAN_INV_4} | ${MODALITY_SPECIFIC_4} | ${RETAIN_PCT_4}% |
| e5 | ${CLEAN_MISS_5} | ${CLEAN_OUT_5} | 去重 | ${CLEAN_INV_5} | 无 | ${RETAIN_PCT_5}% |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 清洗策略卡片 | `lab/strategies/cleaning_strategy.md` | lab |
| 清洗代码片段 | `lab/scripts/cleaning_snippets/` (e1_clean.py ~ e5_clean.py, 共 5 个) | lab |
| 清洗策略记录表 | `products/configs/cleaning_strategies.yaml` | lab |

## 闸门（确认后进入下一 Workflow）

进入 Workflow 02 前，必须确认：

- [ ] 5 组清洗策略已设计完成，e1-e3 按保守→激进，e4 模态特化，e5 降维特化
- [ ] e4 的清洗策略按数据模态定制（文本/时序/图各有专属策略）
- [ ] 清洗策略引用了 quality_report 的具体发现
- [ ] 清洗代码片段已生成（e1~e5，共 5 个）
- [ ] 清洗策略卡片已输出到 `lab/strategies/cleaning_strategy.md`
- [ ] 确认记录已填写
