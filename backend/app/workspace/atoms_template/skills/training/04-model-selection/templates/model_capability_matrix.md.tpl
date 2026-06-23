# 模型能力矩阵 (Model Capability Matrix)

**参考文档版本**: v${VERSION}
**更新日期**: ${DATE}

> 本文档作为 Phase 4 模型选型的参考矩阵，用于匹配任务特征与模型能力。

---

## 1. 模型能力总览

### 1.1 任务适配矩阵
| 模型 | 二分类 | 多分类 | 回归 | 时序 | 小样本 (<1K) | 中样本 (1K-50K) | 大样本 (>50K) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| LogisticRegression | ✅ | ✅ | ❌ | ❌ | ✅ | ✅ | ⚠️ |
| Ridge/Lasso/ElasticNet | ❌ | ❌ | ✅ | ❌ | ✅ | ✅ | ✅ |
| SVM | ✅ | ✅ | ✅ | ❌ | ✅ | ⚠️ | ❌ |
| RandomForest | ✅ | ✅ | ✅ | ⚠️ | ✅ | ✅ | ✅ |
| XGBoost | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| LightGBM | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| CatBoost | ✅ | ✅ | ✅ | ⚠️ | ✅ | ✅ | ✅ |
| MLP | ✅ | ✅ | ✅ | ❌ | ⚠️ | ✅ | ✅ |
| LSTM/GRU | ❌ | ❌ | ❌ | ✅ | ❌ | ⚠️ | ✅ |
| TCN | ❌ | ❌ | ❌ | ✅ | ❌ | ⚠️ | ✅ |
| Transformer | ❌ | ❌ | ❌ | ✅ | ❌ | ❌ | ✅ |
| iTransformer | ❌ | ❌ | ✅ | ✅ | ❌ | ❌ | ✅ |

### 1.2 特性对比矩阵
| 模型 | 可解释性 | 训练速度 | 推理速度 | 非线性能力 | 抗过拟合 | 类别特征原生支持 |
|:---|:---|:---|:---|:---|:---|:---|
| LogisticRegression | ⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | ⭐ | ⭐⭐ | ❌ |
| RandomForest | ⭐⭐ | ⭐⭐ | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | ❌ |
| XGBoost | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐ | ❌ |
| LightGBM | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐ | ✅ |
| CatBoost | ⭐⭐ | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | ✅ |
| MLP | ⭐ | ⭐⭐ | ⭐⭐ | ⭐⭐⭐ | ⭐ | ❌ |
| LSTM | ⭐ | ⭐ | ⭐ | ⭐⭐⭐ | ⭐ | ❌ |
| Transformer | ⭐ | ⭐ | ⭐ | ⭐⭐⭐ | ⭐ | ❌ |

---

## 2. 数据规模推荐

### 2.1 样本量 → 模型推荐
| 样本量范围 | 推荐模型 | 慎用模型 |
|:---|:---|:---|
| < 500 | LR, Ridge, RF, SVM (线性核) | 深度学习, XGBoost (深度 > 6) |
| 500 - 5K | XGBoost, LightGBM, CatBoost, MLP | Transformer, LSTM |
| 5K - 50K | XGBoost, LightGBM, MLP, TCN | Transformer (除非预训练) |
| 50K - 500K | LightGBM, XGBoost, LSTM, TCN | SVM, kNN |
| > 500K | LightGBM, 深度学习 | SVM, RF (内存消耗大) |

### 2.2 特征数 → 模型推荐
| 特征数范围 | 推荐模型 | 慎用模型 |
|:---|:---|:---|
| < 10 | 所有模型 | — |
| 10 - 100 | XGBoost, LightGBM, MLP | kNN (维度灾难) |
| 100 - 1000 | LightGBM, 线性模型 + L1, MLP | RF (树深度受限) |
| > 1000 | 线性模型 + 正则化, 深度学习 | RF, kNN |

---

## 3. 信号特性匹配

### 3.1 线性 vs 非线性
| 信号类型 | 判定条件 | 推荐模型 |
|:---|:---|:---|
| 强线性 | Pearson |r| > 0.7 且线性模型 R² > 0.6 | Ridge, LR, ElasticNet |
| 中度非线性 | 树模型显著优于线性 (gap > 10%) | XGBoost, LightGBM, RF |
| 强非线性 | MLP/DL 显著优于树模型 (gap > 5%) | MLP, 深度学习 |
| 时序依赖 | 滞后特征显著提升 ACF/PACF 显著 | LSTM, TCN, iTransformer |

### 3.2 特殊场景
| 场景 | 推荐方案 |
|:---|:---|
| 高维稀疏数据（类别编码后 > 500 列） | 线性模型 + L1 / Factorization Machine |
| 严重类别不平衡 (< 5%) | LightGBM (scale_pos_weight) / XGBoost |
| 需要概率校准 | 树模型 + Platt/Isotonic 后处理 |
| 需要特征重要性解释 | XGBoost, LightGBM, RF (SHAP 兼容) |
| 低延迟推理 (< 10ms) | 线性模型, 浅树模型, 小型 MLP |
| 多输出预测 | MultiOutputRegressor / 深度学习 |

---

## 4. 计算资源约束

### 4.1 GPU 依赖
| 模型 | CPU 友好 | GPU 加速 | 最低内存 |
|:---|:---|:---|:---|
| XGBoost | ✅ | ✅ (可选) | 2GB |
| LightGBM | ✅ | ❌ | 1GB |
| MLP (≤ 3 层) | ✅ | ✅ | 1GB |
| LSTM/TCN | ⚠️ (慢) | ✅ | 4GB |
| Transformer | ❌ | ✅ | 8GB+ |

### 4.2 训练时间估算
| 模型 | N=10K, p=20 | N=100K, p=50 | N=500K, p=100 |
|:---|:---|:---|:---|
| LR | < 1s | < 5s | ~30s |
| XGBoost | ~5s | ~30s | ~5min |
| LightGBM | ~3s | ~15s | ~3min |
| MLP (3层) | ~10s | ~1min | ~10min |
| LSTM | ~30s | ~5min | ~1hr |

---

## 5. 排除模型记录模板

> 在模型选型报告中排除模型时，引用本矩阵的具体条目作为依据。

| 排除模型 | 排除原因 | 矩阵引用 |
|:---|:---|:---|
| SVM | N=50K, 训练复杂度 O(n²) 过高 | §2.1: 大样本慎用 |
| kNN | p=200, 维度灾难 | §2.2: >100 特征慎用 |
| Transformer | N=5K, 数据量不足 | §2.1: 除非预训练 |
