# Training Framework Reference

> 训练框架参考指南，供 Skill 6 生成训练代码时参考。

## 1. 传统 ML 训练框架

### 1.1 XGBoost

```python
import xgboost as xgb
import joblib

# 初始化
model = xgb.XGBClassifier(
    n_estimators=100,
    max_depth=5,
    learning_rate=0.1,
    subsample=0.8,
    colsample_bytree=0.8,
    random_state=42,
    eval_metric='logloss'
)

# 训练
model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)

# 验证
y_pred = model.predict(X_val)
y_proba = model.predict_proba(X_val)

# 保存
joblib.dump(model, os.path.join(save_dir, "best_model.pkl"))
```

### 1.2 LightGBM

```python
import lightgbm as lgb
import joblib

# 初始化
model = lgb.LGBMClassifier(
    n_estimators=100,
    max_depth=6,
    learning_rate=0.1,
    num_leaves=31,
    min_child_samples=20,
    random_state=42
)

# 训练
model.fit(X_train, y_train, eval_set=[(X_val, y_val)])

# 保存
joblib.dump(model, os.path.join(save_dir, "best_model.pkl"))
```

### 1.3 RandomForest

```python
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
import joblib

# 初始化
model = RandomForestClassifier(
    n_estimators=100,
    max_depth=None,
    min_samples_split=2,
    random_state=42,
    n_jobs=-1
)

# 训练
model.fit(X_train, y_train)

# 保存
joblib.dump(model, os.path.join(save_dir, "best_model.pkl"))
```

## 2. 深度学习训练框架

参考 `pytorch_best_practices.md`。

## 3. 指标计算

### 3.1 分类指标

```python
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, log_loss

def compute_classification_metrics(y_true, y_pred, y_proba):
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, average='macro'),
        "recall": recall_score(y_true, y_pred, average='macro'),
        "f1": f1_score(y_true, y_pred, average='macro'),
        "auc_roc": roc_auc_score(y_true, y_proba, multi_class='ovr') if y_proba is not None else None,
        "log_loss": log_loss(y_true, y_proba) if y_proba is not None else None,
    }
```

### 3.2 回归指标

```python
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score

def compute_regression_metrics(y_true, y_pred):
    return {
        "rmse": mean_squared_error(y_true, y_pred, squared=False),
        "mae": mean_absolute_error(y_true, y_pred),
        "r2": r2_score(y_true, y_pred),
    }
```
