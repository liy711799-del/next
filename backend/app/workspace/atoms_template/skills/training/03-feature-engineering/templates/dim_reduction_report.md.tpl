# Dimension Reduction Report

> 降维评估与执行报告

## 1. 基本信息

| 项目 | 值 |
|---|---|
| 报告生成时间 | ${TIMESTAMP} |
| 原始特征数 | ${P_ORIGINAL} |
| 样本量 (N) | ${N_SAMPLES} |
| N/p 比 | ${RATIO} |

## 2. 降维必要性评估

| 检查项 | 阈值 | 当前值 | 是否触发 |
|---|---|---|---|
| 特征数 p | > 100 | ${P} | ${TRIGGERED1} |
| N/p 比 | < 10 | ${RATIO} | ${TRIGGERED2} |
| 文本 TF-IDF 特征 | 存在 | ${HAS_TEXT} | ${TRIGGERED3} |
| 构造特征 > 原始 2 倍 | 是 | ${RATIO_CONSTRUCTED} | ${TRIGGERED4} |

**最终决策**：${DECISION}（执行 / 跳过）

> 若决策为"跳过"，以下章节留空，直接记录"降维评估：不需要"。

## 3. 降维方法选择

| 项目 | 值 |
|---|---|
| 选择方法 | ${METHOD}（PCA / SVD / UMAP / LDA / NMF / Kernel PCA） |
| 选择理由 | ${REASON} |
| 输入特征类型 | 数值 / 文本 TF-IDF / 混合 |
| 预处理 | 已标准化 (StandardScaler) / 稀疏矩阵 / 非负缩放 (MinMaxScaler) |

## 4. 降维参数

| 参数 | 值 | 说明 |
|---|---|---|
| n_components | ${N_COMP} | ${COMP_DESC} |
| 其他参数 | ${OTHER_PARAMS} | - |
| 随机种子 | ${RANDOM_STATE} | 固定为 42 |

## 5. 降维结果

### 5.1 维度变化

| 指标 | 值 |
|---|---|
| 降维前维度 | ${P_BEFORE} |
| 降维后维度 | ${P_AFTER} |
| 压缩比 | ${COMPRESSION_RATIO}% |

### 5.2 解释方差（PCA/SVD）

| 主成分 | 解释方差比 | 累计解释方差 |
|---|---|---|
| PC_0 | ${V0}% | ${V0}% |
| PC_1 | ${V1}% | ${V0+V1}% |
| PC_2 | ${V2}% | ${V0+V1+V2}% |
| ... | ... | ... |
| Top-${N} | - | ${V_N}% |

### 5.3 降维组件命名

| 组件名 | 对应原始主成分 | 说明 |
|---|---|---|
| ${NAME_0} | ${COMP_0} | ${DESC_0} |
| ${NAME_1} | ${COMP_1} | ${DESC_1} |
| ... | ... | ... |

## 6. 基线对比

| 指标 | 降维前 | 降维后 | 变化 |
|---|---|---|---|
| CV ${METRIC} | ${SCORE_BEFORE} | ${SCORE_AFTER} | ${Δ}% |

**决策**：${DECISION}
- 保留降维特征（改善 ${ABS(Δ)}%）
- 或：回退到原始特征（下降 ${ABS(Δ)}% > 5% 阈值）

## 7. 泄露防护验证

| 检查项 | 要求 | 验证结果 |
|---|---|---|
| Scaler fit 仅训练集 | scaler.fit(X_train) | Pass/Fail |
| Reducer fit 仅训练集 | reducer.fit(X_train) | Pass/Fail |
| Val/test 仅 transform | reducer.transform(X_val/test) | Pass/Fail |
| 随机种子固定 | random_state=${SEED} | Pass/Fail |

## 8. 产出物清单

| 文件 | 路径 | 说明 |
|---|---|---|
| 降维管道 | `lab/models/dim_reduction_pipeline.pkl` | scaler + reducer |
| 降维配置 | `products/configs/dim_reduction_config.yaml` | 方法 + 参数 |
| 降维后训练数据 | `lab/data/dim_reduced_train.csv` | 可选 |
| 降维后验证数据 | `lab/data/dim_reduced_val.csv` | 可选 |
| 降维后测试数据 | `lab/data/dim_reduced_test.csv` | 可选 |

## 9. 备注与发现

${NOTES}
