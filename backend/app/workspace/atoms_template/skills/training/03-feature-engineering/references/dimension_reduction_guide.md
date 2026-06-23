# Dimension Reduction Guide

> 降维方法选择、参数建议和代码示例参考。

## 1. PCA（主成分分析）

**适用场景**：数值特征、线性关系主导、需要保留最大方差的场景。

### 原理

找到一组正交方向（主成分），使得数据在这些方向上的投影方差最大。第 k 个主成分与前面 k-1 个主成分正交。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | 0.95 | 保留累计方差 ≥ 95% |
| whiten | True | 使各成分方差为单位，适合下游模型 |
| svd_solver | 'auto' (N<10K) / 'randomized' (N≥10K) | 大规模用 randomized |
| random_state | 42 | 固定随机种子 |

### 代码示例

```python
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
import joblib

# PCA 必须先用 StandardScaler 标准化
pca_pipeline = Pipeline([
    ('scaler', StandardScaler()),
    ('pca', PCA(n_components=0.95, whiten=True, random_state=42))
])

# fit 仅训练集
X_train_pca = pca_pipeline.fit_transform(X_train)
X_val_pca = pca_pipeline.transform(X_val)
X_test_pca = pca_pipeline.transform(X_test)

# 查看解释方差
pca = pca_pipeline.named_steps['pca']
print(f"保留维度: {pca.n_components_}")
print(f"累计解释方差: {pca.explained_variance_ratio_.cumsum()}")

# 保存管道
joblib.dump(pca_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **必须标准化**：PCA 对方差敏感，未标准化的特征会主导主成分方向
- **不处理类别特征**：类别特征需先编码为数值
- **不处理缺失值**：PCA 不支持缺失值，需先填充
- **线性方法**：只能捕捉线性关系，非线性流形用 Kernel PCA 或 UMAP

---

## 2. Truncated SVD（截断奇异值分解 / LSA）

**适用场景**：稀疏矩阵（TF-IDF）、文本数据、高维稀疏特征。

### 原理

对稀疏矩阵直接进行 SVD 分解，提取前 k 个奇异向量。与 PCA 不同，SVD 不需要数据中心化，因此兼容稀疏矩阵。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | 50-200 | TF-IDF 场景推荐 100-200 |
| algorithm | 'randomized' | 默认，适合大规模 |
| n_iter | 5-10 | 迭代次数，影响精度 |
| random_state | 42 | 固定随机种子 |

### 代码示例

```python
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
import joblib

# SVD 不需要标准化，直接作用于稀疏矩阵
svd_pipeline = Pipeline([
    ('svd', TruncatedSVD(n_components=100, n_iter=10, random_state=42))
])

X_train_svd = svd_pipeline.fit_transform(X_train_sparse)
X_val_svd = svd_pipeline.transform(X_val_sparse)
X_test_svd = svd_pipeline.transform(X_test_sparse)

# 查看解释方差比
svd = svd_pipeline.named_steps['svd']
print(f"解释方差比: {svd.explained_variance_ratio_.sum():.4f}")

joblib.dump(svd_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **不需要标准化**：SVD 直接作用于原始（或 TF-IDF）矩阵
- **兼容稀疏矩阵**：可接受 scipy.sparse 输入
- **文本首选**：TF-IDF 后接 Truncated SVD 即 LSA（潜在语义分析）

---

## 3. UMAP（Uniform Manifold Approximation and Projection）

**适用场景**：高维可视化（2D/3D）、非线性结构保留、聚类预处理。

### 原理

基于流形学习和拓扑数据分析，同时保留局部结构（近邻关系）和全局结构（远距离关系）。比 t-SNE 快且保留全局结构更好。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | 2（可视化）/ 10-50（建模） | 根据用途选择 |
| n_neighbors | 15 | 小值=局部结构，大值=全局结构 |
| min_dist | 0.1 | 嵌入点最小距离，控制紧密度 |
| metric | 'euclidean' | 距离度量（可选 'cosine', 'manhattan'） |
| random_state | 42 | 固定随机种子 |

### 代码示例

```python
import umap
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
import joblib

umap_pipeline = Pipeline([
    ('scaler', StandardScaler()),
    ('umap', umap.UMAP(n_components=10, n_neighbors=15, min_dist=0.1, random_state=42))
])

X_train_umap = umap_pipeline.fit_transform(X_train)
X_val_umap = umap_pipeline.transform(X_val)
X_test_umap = umap_pipeline.transform(X_test)

joblib.dump(umap_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **需要安装 umap-learn**：`pip install umap-learn`
- **必须标准化**：UMAP 对距离敏感
- **transform 需要 fit 过的数据**：UMAP 支持 transform，但新数据点可能有偏差
- **非确定性**：即使固定 random_state，不同版本可能有微小差异

---

## 4. LDA（线性判别分析）

**适用场景**：有监督降维、分类任务、需要最大化类间分离度。

### 原理

找到一组投影方向，使得类间方差最大化、类内方差最小化。最多产生 n_classes - 1 个判别方向。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | n_classes - 1 | 最多 n_classes-1 个方向 |
| solver | 'svd' | 'svd'/'lsqr'/'eigen'，svd 不需要协方差矩阵 |
| shrinkage | 'auto' | 正则化，防止协方差矩阵奇异 |
| tol | 1e-4 | 收敛阈值 |

### 代码示例

```python
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
import joblib

lda_pipeline = Pipeline([
    ('scaler', StandardScaler()),
    ('lda', LinearDiscriminantAnalysis(n_components=n_classes-1, solver='svd', shrinkage='auto'))
])

# LDA 是有监督的，需要 y_train
X_train_lda = lda_pipeline.fit_transform(X_train, y_train)
X_val_lda = lda_pipeline.transform(X_val)
X_test_lda = lda_pipeline.transform(X_test)

joblib.dump(lda_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **仅适用于分类任务**：回归任务不能用 LDA
- **有监督方法**：fit 时需要 y 标签
- **维度上限**：最多 n_classes - 1 维
- **协方差矩阵奇异**：高维小样本时建议用 shrinkage='auto'

---

## 5. NMF（非负矩阵分解）

**适用场景**：非负数据（图像、光谱、文本计数）、需要可解释的主题分解。

### 原理

将非负矩阵 V 分解为两个非负矩阵 W 和 H（V ≈ WH），使得重构误差最小。分解结果天然具有可解释性（无非负值）。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | 10-50 | 主题数/成分数 |
| init | 'nndsvdar' | 初始化方法，nndsvdar 效果最好 |
| max_iter | 200 | 最大迭代次数 |
| random_state | 42 | 固定随机种子 |
| alpha_W / alpha_H | 0.0（默认） | L1 正则化系数，控制稀疏性 |

### 代码示例

```python
from sklearn.decomposition import NMF
from sklearn.preprocessing import MinMaxScaler
from sklearn.pipeline import Pipeline
import joblib

# NMF 需要非负输入，用 MinMaxScaler 缩放到 [0, 1]
nmf_pipeline = Pipeline([
    ('scaler', MinMaxScaler()),
    ('nmf', NMF(n_components=20, init='nndsvdar', max_iter=200, random_state=42))
])

X_train_nmf = nmf_pipeline.fit_transform(X_train)
X_val_nmf = nmf_pipeline.transform(X_val)
X_test_nmf = nmf_pipeline.transform(X_test)

joblib.dump(nmf_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **输入必须非负**：用 MinMaxScaler 确保所有值 ≥ 0
- **可解释性强**：每个成分可以理解为"主题"或"模式"
- **不适用于负值数据**：已标准化的正态分布数据不适用

---

## 6. Kernel PCA（核主成分分析）

**适用场景**：非线性关系、数据存在非线性流形结构。

### 原理

通过核函数将数据映射到高维空间，然后在高维空间执行 PCA。常用核函数：rbf（径向基）、poly（多项式）、sigmoid。

### 参数建议

| 参数 | 推荐值 | 说明 |
|---|---|---|
| n_components | 10-50 | 保留的主成分数 |
| kernel | 'rbf' | 'rbf'/'poly'/'sigmoid'/'linear' |
| gamma | 'scale' | 核系数，'scale'=1/(n_features*X.var()) |
| alpha | 0.1 | 正则化系数 |
| random_state | 42 | 固定随机种子 |

### 代码示例

```python
from sklearn.decomposition import KernelPCA
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
import joblib

kpca_pipeline = Pipeline([
    ('scaler', StandardScaler()),
    ('kpca', KernelPCA(n_components=20, kernel='rbf', gamma='scale', alpha=0.1, random_state=42))
])

X_train_kpca = kpca_pipeline.fit_transform(X_train)
X_val_kpca = kpca_pipeline.transform(X_val)
X_test_kpca = kpca_pipeline.transform(X_test)

joblib.dump(kpca_pipeline, 'lab/models/dim_reduction_pipeline.pkl')
```

### 注意事项

- **计算成本高**：O(n²) 或 O(n³)，N > 10K 时不推荐
- **需要调参**：gamma 对 rbf 核影响很大，建议网格搜索
- **无 transform 的精确实现**：KernelPCA 的 transform 是近似，可能有偏差

---

## 7. 方法对比速查表

| 方法 | 线性/非线性 | 有监督 | 输入要求 | 速度 | 可解释性 | 推荐场景 |
|---|---|---|---|---|---|---|
| **PCA** | 线性 | 否 | 已标准化数值 | 快 | 低 | 通用数值降维 |
| **Truncated SVD** | 线性 | 否 | 稀疏矩阵 | 快 | 中 | 文本 TF-IDF |
| **UMAP** | 非线性 | 否 | 已标准化数值 | 中 | 低 | 可视化/聚类预处理 |
| **LDA** | 线性 | 是 | 已标准化 + 类别标签 | 快 | 中 | 分类任务 |
| **NMF** | 线性 | 否 | 非负矩阵 | 中 | 中 | 图像/光谱/文本 |
| **Kernel PCA** | 非线性 | 否 | 已标准化数值 | 慢 | 低 | 非线性流形 |

---

## 8. 降维决策流程

```
特征数 p > 100 或 N/p < 10？
├── 是 → 是否有文本 TF-IDF 特征？
│       ├── 是 → Truncated SVD（LSA）
│       └── 否 → 是否是分类任务？
│               ├── 是 → LDA（n_classes-1 维）
│               └── 否 → 是否需要可视化？
│                       ├── 是 → UMAP（2-3 维）
│                       └── 否 → 数据是否非线性？
│                               ├── 是 → Kernel PCA / UMAP
│                               └── 否 → PCA（累计方差 ≥ 95%）
└── 否 → 不需要降维，跳过
```

---

## 9. 降维回退策略

| 情况 | 回退动作 |
|---|---|
| 降维后基线分数下降 > 5% | 丢弃降维特征，使用原始特征 |
| PCA 累计方差 < 80% 就需要大量维度 | 说明数据噪声多，考虑先做特征选择 |
| LDA 仅产生 1 个方向（二分类） | 维度太低，改用 PCA |
| UMAP transform 结果不稳定 | 改用 PCA 作为替代 |
| NMF 收敛失败（max_iter 到达） | 增加 max_iter 或减小 n_components |
| Kernel PCA 训练时间 > 10min | N 太大，改用 PCA 或 UMAP |
