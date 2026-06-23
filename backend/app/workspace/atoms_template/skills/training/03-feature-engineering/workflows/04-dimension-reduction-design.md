# Workflow 04: 降维策略设计（可选，高维场景触发）(Dimension Reduction Strategy Design)

> 当特征维度过高或 N/p 比过低时，设计降维策略并生成对应的代码片段。不执行降维、不产出降维后数据。

## 前置依赖

- `lab/strategies/construction_strategy.md`（Workflow 03 特征构造策略）
- `products/reports/data_profile_report.md`（数据画像，样本量 N 和特征数 p）
- `products/reports/baseline_report.md`（基线表现，用于降维后对比评估）

## 执行步骤

### Step 1: 降维必要性评估

根据预计的特征总数评估是否需要降维：

| 检查项 | 阈值 | 当前值 | 是否触发 |
|---|---|---|---|
| 构造后特征数 p（预计） | > 100 | ${P} | Yes/No |
| N/p 比（预计） | < 10 | ${RATIO} | Yes/No |
| 文本 TF-IDF 特征 | 存在 | ${HAS_TEXT} | Yes/No |
| **最终决策** | - | - | **执行/跳过** |

> 若决策为"跳过"，记录"降维评估：不需要"，各实验组默认不降维。

### Step 2: 降维方法选择（作为实验变量）

若需要降维，将其作为实验变量之一引入已有实验组：

| 实验组 | 降维方法 | 参数 | 适用场景 | 说明 |
|--------|---------|------|---------|------|
| e1 | 不降维 | - | 保留全部特征 | 保守策略 |
| e2 | PCA | 累计方差 ≥ 95% | 数值特征、线性关系 | 标准策略 |
| e3 | Truncated SVD / UMAP | n_components=50-100 | 文本/非线性 | 激进策略 |
| **e4** | **模态专属降维** | 文本→SVD(100)；时序→PCA(95%)；图→Node2Vec(64) | **按数据模态选择** | **模态特化** |
| **e5** | **两阶段重降维** | PCA(95%) → UMAP(10-20) | **超高维（p > 500, N/p < 5）** | **降维特化** |

### Step 3: 生成降维代码片段

为需要降维的实验组生成降维代码片段：

**代码模板结构**：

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
    # {根据实验组选择方法}
    # e5 特殊逻辑：PCA → UMAP 两阶段
    # fit on train only, transform on val/test
    
    return train_reduced, val_reduced, test_reduced, reducer_pipeline
```

### Step 4: 降维策略记录表

| 实验组 | 降维方法 | 输入维度（预计） | 输出维度 | 累计解释方差 | 备注 |
|--------|---------|---------------|---------|-------------|------|
| e1 | 不降维 | ${P1} | ${P1} | 100% | 保守策略 |
| e2 | PCA | ${P2} | ${P2_RED} | ≥95% | 标准策略 |
| e3 | ${METHOD3} | ${P3} | ${P3_RED} | ${VAR3}% | 激进策略 |
| **e4** | **模态专属** | ${P4} | ${P4_RED} | ${VAR4}% | 文本→SVD / 时序→PCA / 图→Node2Vec |
| **e5** | **PCA→UMAP 两阶段** | ${P5} | ${P5_RED} | ≥85%（两阶段后） | 重降维特化 |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 降维策略卡片 | `lab/strategies/dim_reduction_strategy.md` | lab |
| 降维代码片段 | `lab/scripts/dim_reduction_snippets/` (e2~e5_reduce.py, 共 4 个) | lab |
| 降维策略记录表 | `products/configs/dim_reduction_strategies.yaml` | lab |

## 闸门（确认后进入下一 Workflow）

进入 Workflow 05 前，必须确认：

- [ ] 降维必要性评估已完成（执行或跳过均有记录）
- [ ] e4 降维策略按数据模态定制（文本→SVD、时序→PCA、图→Node2Vec）
- [ ] e5 降维策略为两阶段重降维（PCA → UMAP）
- [ ] 降维代码片段已生成（e2~e5，共 4 个）
- [ ] 降维策略卡片已输出
- [ ] 确认记录已填写
