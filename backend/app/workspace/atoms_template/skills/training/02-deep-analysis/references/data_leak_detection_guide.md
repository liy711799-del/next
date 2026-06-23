# 数据泄露检测参考手册

> 参考文件，被 `@deep-analysis` 引用。

## 泄露类型

| 类型 | 说明 | 检测难度 |
|------|------|---------|
| 直接泄露 | 某个特征与 Y 高度相关（r > 0.99） | 容易 |
| 间接泄露 | 多个特征组合后可以推导 Y | 中等 |
| 时序泄露 | 训练时用了未来数据（前向泄露） | 中等 |
| 交叉验证泄露 | 目标编码/标准化时用了验证集信息 | 容易（但常被忽略） |

## 检测方法

### 1. 高相关特征检测

```python
# 特征与目标相关性超过阈值 → 疑似泄露
corr_threshold = 0.99
for col in numeric_features:
    corr = df[col].corr(df[target])
    if abs(corr) > corr_threshold:
        print(f"⚠️ {col}: correlation with target = {corr:.4f} (疑似泄露)")
```

### 2. 互信息泄露检测

```python
from sklearn.feature_selection import mutual_info_regression

for col in features:
    mi = mutual_info_regression(df[[col]], df[target])[0]
    max_mi = mutual_info_regression(df[['noise']], df[target])[0]  # 随机噪声基线
    if mi > max_mi * 50:  # 远超随机基线
        print(f"⚠️ {col}: mutual information = {mi:.4f} (疑似泄露)")
```

### 3. 树模型特征重要性异常

```python
from sklearn.ensemble import RandomForestClassifier
rf = RandomForestClassifier(n_estimators=10, random_state=42)
rf.fit(X, y)
importances = pd.Series(rf.feature_importances_, index=X.columns)
top = importances.sort_values(ascending=False).head(3)
if top.iloc[0] > 0.5:  # 单个特征重要性 > 50%
    print(f"⚠️ {top.index[0]}: importance = {top.iloc[0]:.4f} (疑似泄露)")
```

### 4. 时序前向泄露检测

| 检查项 | 方法 | 判定 |
|--------|------|------|
| 滚动窗口包含未来值 | 检查窗口边界 | 如果 `rolling(window=w).mean()` 包含 t+1 数据 |
| 差分使用未来数据 | 检查差分方向 | 如果 `X[t] - X[t+1]` 而非 `X[t] - X[t-1]` |
| 特征构造跨越分割点 | 检查训练/测试时间范围 | 如果训练集特征用到了测试集时间的数据 |
| 目标编码使用全局统计 | 检查编码范围 | 如果 Target Encoding 用了全量数据而非仅训练集 |

### 5. 交叉验证泄露检测

| 操作 | 正确做法 | 错误做法（泄露） |
|------|---------|----------------|
| Target Encoding | 用 CV fold 内训练集统计 | 用全量数据统计 |
| StandardScaler | `fit` 仅训练集 | `fit` 全量数据 |
| 缺失值填充 | 用训练集中位数 | 用全量中位数 |
| 特征选择 | 在训练集上选特征 | 在全量数据上选特征 |

### 6. PSI (Population Stability Index) 分布偏移检测

```python
def calculate_psi(expected, actual, bins=10):
    """计算 PSI 值，检测训练集与测试集的分布偏移"""
    # 分箱
    breakpoints = np.histogram_bin_edges(expected, bins=bins)
    expected_counts = np.histogram(expected, bins=breakpoints)[0]
    actual_counts = np.histogram(actual, bins=breakpoints)[0]
    
    # 加平滑避免 log(0)
    expected_pct = (expected_counts + 0.0001) / (sum(expected_counts) + 0.0001 * len(breakpoints))
    actual_pct = (actual_counts + 0.0001) / (sum(actual_counts) + 0.0001 * len(breakpoints))
    
    psi = np.sum((actual_pct - expected_pct) * np.log(actual_pct / expected_pct))
    return psi
```

**判定阈值**：

| PSI 值 | 含义 | 行动 |
|--------|------|------|
| < 0.1 | 无显著偏移 | 正常 |
| 0.1 - 0.25 | 轻微偏移 | 关注 |
| > 0.25 | 显著偏移 | 需要处理（重采样/加权/重新划分） |

### 7. KS 检验分布偏移检测

```python
from scipy.stats import ks_2samp

def check_distribution_shift(train_col, test_col, alpha=0.05):
    """KS 检验：两组数据是否来自同一分布"""
    stat, p_value = ks_2samp(train_col, test_col)
    if p_value < alpha:
        return f"⚠️ 分布偏移 (KS stat={stat:.4f}, p={p_value:.4f})"
    return f"✓ 分布一致 (KS stat={stat:.4f}, p={p_value:.4f})"
```

## 泄露处理策略

| 泄露类型 | 处理方式 |
|---------|---------|
| 直接高相关特征 | 删除该特征，记录到 `lab/configs/feature_config.yaml` 的 `to_drop` |
| 间接泄露特征 | 用 SHAP 分析确认，确认后删除 |
| 时序前向泄露 | 重新构造特征，确保仅使用 t 及之前的信息 |
| CV 泄露 | 用 Pipeline 包装预处理，确保 fit 仅在训练 fold |
