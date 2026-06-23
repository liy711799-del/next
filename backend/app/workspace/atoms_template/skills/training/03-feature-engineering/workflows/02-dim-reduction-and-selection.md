# Workflow 02: 降维与特征选择 (Dimension Reduction & Feature Selection)

> 当特征维度过高时设计降维策略；然后设计特征选择策略。两个环节作为实验变量引入已有实验组，生成对应代码片段和策略记录表。不执行代码、不产出最终数据。

## 前置依赖

- `lab/strategies/construction_strategy.md`（WF01 特征构造策略）
- `products/reports/data_profile_report.md`（数据画像，样本量 N 和特征数 p）
- `products/reports/correlation_report.md`（相关性分析）
- `products/reports/baseline_report.md`（基线表现）

---

## 阶段 A: 降维策略设计（可选，高维场景触发）

### A.1 降维必要性评估

根据预计的特征总数评估是否需要降维：

| 检查项 | 阈值 | 当前值 | 是否触发 |
|---|---|---|---|
| 构造后特征数 p（预计） | > 100 | ${P} | Yes/No |
| N/p 比（预计） | < 10 | ${RATIO} | Yes/No |
| 文本 TF-IDF 特征 | 存在 | ${HAS_TEXT} | Yes/No |
| **最终决策** | - | - | **执行/跳过** |

> 若决策为"跳过"，记录"降维评估：不需要"，各实验组默认不降维，直接进入阶段 B。

### A.2 降维方法选择（作为实验变量）

若需要降维，将其作为实验变量之一引入已有实验组：

| 实验组 | 降维方法 | 参数 | 适用场景 | 说明 |
|--------|---------|------|---------|------|
| e1 | 不降维 | - | 保留全部特征 | 保守策略 |
| e2 | PCA | 累计方差 ≥ 95% | 数值特征、线性关系 | 标准策略 |
| e3 | Truncated SVD（主）/ UMAP（探索用） | n_components=50-100 | 文本/非线性 | 激进策略（UMAP仅用于探索性分析，非生产管道） |
| **e4** | **模态专属降维** | 文本→SVD(100)；时序→PCA(95%)；图→Node2Vec(64) | **按数据模态选择** | **模态特化** |
| **e5** | **两阶段重降维** | PCA(95%) → 选择 Top-K 主成分（保留95%方差的主成分数） | **超高维（p > 500, N/p < 5）** | **降维特化** |

> **注意**：UMAP 的 transform 方法为近似计算，不适合生产 ML 管道。UMAP 应仅用于探索性可视化分析（如高维数据分布检查），不应作为生产预处理策略。e3 中 UMAP 标注为探索用；e5 已改为 PCA + Top-K 主成分选择，避免 UMAP 在生产中使用。

### A.3 降维代码模板

```python
def reduce_dim_{experiment_id}(train_df, val_df, test_df):
    """
    实验 {experiment_id} 的降维函数。
    方法：{METHOD}（{PARAMS}）
    依据：dim_reduction必要性评估结果
    """
    from sklearn.decomposition import PCA, TruncatedSVD
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline

    # === 降维管道 ===
    # e5 特殊逻辑：PCA → Top-K 主成分选择
    # fit on train only, transform on val/test

    return train_reduced, val_reduced, test_reduced, reducer_pipeline
```

### A.4 降维策略记录表

| 实验组 | 降维方法 | 输入维度（预计） | 输出维度 | 累计解释方差 | 备注 |
|--------|---------|---------------|---------|-------------|------|
| e1 | 不降维 | ${P1} | ${P1} | 100% | 保守策略 |
| e2 | PCA | ${P2} | ${P2_RED} | ≥95% | 标准策略 |
| e3 | ${METHOD3} | ${P3} | ${P3_RED} | ${VAR3}% | 激进策略 |
| **e4** | **模态专属** | ${P4} | ${P4_RED} | ${VAR4}% | 文本→SVD / 时序→PCA / 图→Node2Vec |
| **e5** | **PCA→Top-K 主成分** | ${P5} | ${P5_RED} | ≥95%（PCA后保留的主成分） | 重降维特化 |

---

## 阶段 B: 特征选择策略

### B.1 设计多组特征选择策略

**在已有的 5 组实验基础上**，为选择环节设计策略变化：

| 选择环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| 方差过滤 | 不过滤（方差 > 0 保留） | < 0.01 删除 | < 0.05 删除 | < 0.01 删除 | < 0.02 删除 |
| 过滤法 | MI top 50% | MI+ANOVA+Pearson 投票 | 三者投票 | **模态专属**：文本→卡方+MI；时序→ACF筛选 | MI+ANOVA |
| 嵌入法 | RF > mean | RF+LGBM+Lasso | RF+LGBM+Lasso+Boruta | **模态专属**：按模态选择嵌入模型 | RF+LGBM+Lasso |
| 包装法 | 不使用 | 稳定性(n=100) | RFE+Boruta+稳定性 | 稳定性(n=50) | RFE+Boruta+稳定性 |
| 投票阈值 | 2/3 | 2/3 | 3/4（严格） | 2/3 | **3/4（最严格）** |
| 共线处理 | 不处理 | VIF > 10 | VIF > 5 + \|r\|>0.9 | VIF > 10 | **VIF > 5 + \|r\|>0.8（最严格）** |

### B.2 特征选择代码模板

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
    # === 过滤法 ===
    # === 嵌入法 ===
    # === 包装法 ===
    # === 投票汇总 ===（投票阈值：≥2/3 或 ≥3/4）
    # === 共线性最终检查 ===

    return train_selected, val_selected, test_selected, selected_features, selection_pipeline
```

### B.3 特征选择策略记录表

| 策略组 | 方差过滤 | 过滤法 | 嵌入法 | 包装法 | 投票阈值 | 共线 VIF 阈值 | 预期保留特征数 |
|--------|---------|--------|--------|--------|---------|-------------|---------------|
| e1 | 不过滤 | MI top50% | RF > mean | 不使用 | 2/3 | 不处理 | ${N_1} |
| e2 | < 0.01 | 三者投票 | 三法投票 | 稳定性(n=100) | 2/3 | VIF > 10 | ${N_2} |
| e3 | < 0.05 | 三者投票 | 四法投票 | RFE+Boruta+稳定性 | 3/4 | VIF > 5 + \|r\|>0.9 | ${N_3} |
| e4 | < 0.01 | ${FILTER_4} | ${EMBED_4} | 稳定性(n=50) | 2/3 | VIF > 10 | ${N_4} |
| e5 | < 0.02 | MI+ANOVA | 三法投票 | RFE+Boruta+稳定性 | **3/4** | **VIF > 5 + \|r\|>0.8** | ${N_5} |

---

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 降维策略卡片 | `lab/strategies/dim_reduction_strategy.md` | lab |
| 特征选择策略卡片 | `lab/strategies/selection_strategy.md` | lab |
| 降维代码片段 | `lab/scripts/dim_reduction_snippets/` (e2~e5_reduce.py, 共 4 个) | lab |
| 特征选择代码片段 | `lab/scripts/selection_snippets/` (e1_select.py ~ e5_select.py, 共 5 个) | lab |
| 降维策略记录表 | `lab/configs/dim_reduction_strategies.yaml` | lab |
| 特征选择策略记录表 | `lab/configs/selection_strategies.yaml` | lab |

## 闸门确认 (Gate Check)
- [ ] `lab/strategies/dim_reduction_strategy.md`、`selection_strategy.md` 已生成
- [ ] `lab/scripts/dim_reduction_snippets/` (e2~e5) 和 `lab/scripts/selection_snippets/` (e1~e5) 已生成
- [ ] `lab/configs/dim_reduction_strategies.yaml`、`selection_strategies.yaml` 已生成
- [ ] 降维必要性评估已完成（执行或跳过均有记录）
- [ ] 若执行降维，已作为实验变量引入实验组
- [ ] 特征选择策略已设计完成，引用了 correlation_report 的共线发现
- [ ] 5 组策略在至少一个环节上与其他组不同
- [ ] 可进入下一 Workflow
