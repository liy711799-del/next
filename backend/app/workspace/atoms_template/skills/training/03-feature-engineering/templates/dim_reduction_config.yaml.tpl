# Dimension Reduction Configuration

# 方法选择: pca / svd / umap / lda / nmf / kernel_pca
method: ${METHOD}

# 通用参数
random_state: 42
fit_only_train: true  # 强制：仅训练集 fit

# PCA 参数
pca:
  n_components: 0.95  # 累计解释方差阈值，或固定整数如 50
  whiten: true
  svd_solver: auto    # auto / full / randomized / arpack

# Truncated SVD 参数
svd:
  n_components: 100   # 固定维度，TF-IDF 推荐 100-200
  algorithm: randomized
  n_iter: 10

# UMAP 参数
umap:
  n_components: 10    # 可视化=2, 建模=10-50
  n_neighbors: 15     # 局部结构(小) vs 全局结构(大)
  min_dist: 0.1
  metric: euclidean

# LDA 参数
lda:
  n_components: auto  # auto = n_classes - 1
  solver: svd         # svd / lsqr / eigen
  shrinkage: auto     # auto / None / float(0-1)

# NMF 参数
nmf:
  n_components: 20
  init: nndsvdar      # nndsvdar / random / nndsvda
  max_iter: 200
  alpha_W: 0.0
  alpha_H: 0.0

# Kernel PCA 参数
kernel_pca:
  n_components: 20
  kernel: rbf         # rbf / poly / sigmoid / linear
  gamma: scale        # scale / auto / float
  alpha: 0.1

# 回退策略
fallback:
  baseline_threshold: -5.0  # 基线分数下降超过此百分比则回退（负值）
  action: revert_to_original  # revert_to_original / keep_both

# 特征命名前缀
naming_prefix:
  pca: PC_
  svd: SVD_
  umap: UMAP_
  lda: LDA_
  nmf: NMF_
  kernel_pca: KPCA_

# 评估指标
evaluation:
  metric: cv_r2       # cv_r2 / cv_auc / cv_accuracy
  cv_folds: 5
  compare_with_baseline: true
