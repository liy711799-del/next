# 编码与缩放方法选择指南

## 类别编码方法

| 方法 | 适用场景 | 优点 | 缺点 | 泄漏风险 |
|------|---------|------|------|---------|
| One-Hot | 基数 ≤ 10 | 简单、无信息损失 | 维度膨胀 | 无 |
| Target Encoding | 基数 10-50，有监督 | 保留信息、维度不膨胀 | 需 CV 防泄漏 | **高**（必须 CV） |
| Frequency Encoding | 基数 > 50 | 维度不膨胀、简单 | 丢失类别语义 | 无 |
| Ordinal Encoding | 有序类别 | 保留顺序 | 间距不等距 | 无 |
| Hashing | 超高基数（ID 类） | 固定维度 | Hash 冲突 | 无 |
| WOE Encoding | 二分类、风控 | 与 log-odds 线性 | 仅适用于二分类 | 中（需 CV） |

## 数值缩放方法

| 方法 | 公式 | 适用分布 | 对离群值 | 树模型需要 |
|------|------|---------|---------|-----------|
| StandardScaler | (x-mean)/std | 近似正态 | 敏感 | 否 |
| RobustScaler | (x-median)/IQR | 任意 | 鲁棒 | 否 |
| MinMaxScaler | (x-min)/(max-min) | 任意 | 敏感 | 否 |
| PowerTransformer | Yeo-Johnson/Box-Cox | 偏态 | 中等 | 否 |
| QuantileTransformer | 映射到均匀分布 | 任意 | 鲁棒 | 否 |
| None | - | 任意 | - | 是（树模型） |

## Target Encoding CV 实现要点

```python
from sklearn.model_selection import KFold
import numpy as np

def target_encode_cv(X, y, col, n_splits=5, smoothing=1.0, random_state=42):
    """Target Encoding with K-Fold CV to prevent leakage."""
    kf = KFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    encodings = np.zeros(len(X))

    for train_idx, val_idx in kf.split(X):
        train_fold = X.iloc[train_idx]
        # 计算训练 fold 的目标统计量
        means = train_fold.groupby(col)[target_col].mean()
        # 平滑处理
        counts = train_fold.groupby(col).size()
        smoothed = (counts * means + smoothing * global_mean) / (counts + smoothing)
        encodings[val_idx] = X.iloc[val_idx][col].map(smoothed).fillna(global_mean)

    return encodings
```

## 选择决策树

```
列是类别型?
├─ Yes → 唯一值数?
│  ├─ ≤ 10 → One-Hot Encoding
│  ├─ 10-50 → 有目标变量?
│  │  ├─ Yes → Target Encoding (CV fold)
│  │  └─ No → Frequency / Ordinal Encoding
│  └─ > 50 → Hashing Trick (n=256)
└─ No → 分布形态?
   ├─ 近似正态 + 无离群 → StandardScaler
   ├─ 含离群值 → RobustScaler
   ├─ 严重偏态 → PowerTransformer → StandardScaler
   ├─ 需要 [0,1] → MinMaxScaler
   └─ 树模型 → 可跳过
```
