# Workflow 05: 特征选择策略设计 (Feature Selection Strategy Design)

> 设计特征选择策略，生成对应的代码片段。不执行选择、不产出最终特征数据集。

## 前置依赖

- `lab/strategies/construction_strategy.md`（Workflow 03 特征构造策略）
- `lab/strategies/dim_reduction_strategy.md`（Workflow 04 降维策略，若执行）
- `products/reports/correlation_report.md`（相关性分析）
- `products/reports/baseline_report.md`（基线表现）

## 执行步骤

### Step 1: 设计多组特征选择策略

**在已有的 5 组实验基础上**，为选择环节设计策略变化：

| 选择环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 方差过滤 | 不过滤（方差 > 0 保留） | < 0.01 删除 | < 0.05 删除 | < 0.01 删除 | < 0.02 删除 |
| 过滤法 | MI top 50% | MI+ANOVA+Pearson 投票 | 三者投票 | **模态专属**：文本→卡方+MI；时序→ACF筛选 | MI+ANOVA |
| 嵌入法 | RF > mean | RF+LGBM+Lasso | RF+LGBM+Lasso+Boruta | **模态专属**：按模态选择嵌入模型 | RF+LGBM+Lasso |
| 包装法 | 不使用 | 稳定性(n=100) | RFE+Boruta+稳定性 | 稳定性(n=50) | RFE+Boruta+稳定性 |
| 投票阈值 | 2/3 | 2/3 | 3/4（严格） | 2/3 | **3/4（最严格）** |
| 共线处理 | 不处理 | VIF > 10 | VIF > 5 + \|r\|>0.9 | VIF > 10 | **VIF > 5 + \|r\|>0.8（最严格）** |

### Step 2: 生成特征选择代码片段

为每组策略生成选择代码片段：

**代码模板结构**：

```python
def select_{experiment_id}(train_df, val_df, test_df, correlation_report):
    """
    实验 {experiment_id} 的特征选择函数。
    策略：{SELECTION_DESCRIPTION}
    依据：correlation_report 中的共线发现
    """
    import pandas as pd
    import numpy as np
    from sklearn.feature_selection import (
        mutual_info_classif, f_classif, f_regression,
        RFE, SelectFromModel, VarianceThreshold
    )
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
    from sklearn.linear_model import Lasso, LogisticRegression
    import lightgbm as lgb
    
    # === 方差过滤 ===
    # {根据策略组选择阈值}
    
    # === 过滤法 ===
    # {根据策略组选择子方法}
    
    # === 嵌入法 ===
    # {根据策略组选择模型}
    
    # === 包装法 ===
    # {根据策略组选择方法}
    
    # === 投票汇总 ===
    # {投票阈值：≥2/3 或 ≥3/4}
    
    # === 共线性最终检查 ===
    # {根据策略组选择 VIF 阈值}
    
    return train_selected, val_selected, test_selected, selected_features, selection_pipeline
```

### Step 3: 特征选择策略记录表

| 策略组 | 方差过滤 | 过滤法 | 嵌入法 | 包装法 | 投票阈值 | 共线 VIF 阈值 | 预期保留特征数 |
|--------|---------|--------|--------|--------|---------|-------------|---------------|
| e1 | 不过滤 | MI top50% | RF > mean | 不使用 | 2/3 | 不处理 | ${N_1} |
| e2 | < 0.01 | 三者投票 | 三法投票 | 稳定性(n=100) | 2/3 | VIF > 10 | ${N_2} |
| e3 | < 0.05 | 三者投票 | 四法投票 | RFE+Boruta+稳定性 | 3/4 | VIF > 5 + \|r\|>0.9 | ${N_3} |
| e4 | < 0.01 | ${FILTER_4} | ${EMBED_4} | 稳定性(n=50) | 2/3 | VIF > 10 | ${N_4} |
| e5 | < 0.02 | MI+ANOVA | 三法投票 | RFE+Boruta+稳定性 | **3/4** | **VIF > 5 + \|r\|>0.8** | ${N_5} |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 特征选择策略卡片 | `lab/strategies/selection_strategy.md` | lab |
| 特征选择代码片段 | `lab/scripts/selection_snippets/` (e1_select.py ~ e5_select.py, 共 5 个) | lab |
| 特征选择策略记录表 | `products/configs/selection_strategies.yaml` | lab |

## 闸门（确认后进入下一 Workflow）

进入 Workflow 06 前，必须确认：

- [ ] 5 组特征选择策略已设计完成，e1-e3 按保守→激进，e4 模态特化，e5 降维特化（最严格）
- [ ] e5 的特征选择最严格：VIF > 5 + \|r\|>0.8 + 3/4 投票
- [ ] 选择策略引用了 correlation_report 的共线发现
- [ ] 特征选择代码片段已生成（e1~e5，共 5 个）
- [ ] 特征选择策略卡片已输出
- [ ] 确认记录已填写
