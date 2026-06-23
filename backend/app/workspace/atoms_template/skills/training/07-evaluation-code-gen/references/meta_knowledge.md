---
name: meta-knowledge
description: 评估代码生成 Skill 的元知识，包含指标体系、SHAP 选择规则、不确定性方法选择规则。
---

# 评估代码生成 — 元知识参考

## 1. 指标选择规则

| 任务类型 | 主指标 | 辅指标 | 何时切换 |
|---------|--------|--------|---------|
| 二分类（平衡） | AUC-ROC | F1, Accuracy, Precision, Recall | — |
| 二分类（不平衡，正类 < 20%） | AUC-PR | F1-macro, AUC-ROC, Precision@K | 正类 < 20% 时 PR-AUC 比 ROC-AUC 更可靠 |
| 多分类（平衡） | Macro F1 | Accuracy, Weighted F1 | — |
| 多分类（不平衡） | Macro F1 | Per-class Recall, Cohen's Kappa | 关注少数类表现 |
| 回归 | R² | RMSE, MAE, Adjusted R² | — |
| 时序回归 | Step-wise RMSE | sMAPE, 方向准确率, MASE | 业务需要百分比误差时用 sMAPE |

## 2. SHAP Explainer 选择规则

| 优先级 | 模型检测 | Explainer | 理由 |
|--------|---------|-----------|------|
| 1 | XGBoost/LightGBM/CatBoost/RF/ET | TreeExplainer | 精确 O(T·L·D)，最快 |
| 2 | LR/Ridge/Lasso/ElasticNet | LinearExplainer | 精确，利用权重 |
| 3 | PyTorch/TensorFlow/Keras | DeepExplainer | 近似，利用梯度，比 Kernel 快 100× |
| 4 | 其他/未知 | KernelExplainer | 通用 fallback，限制 n ≤ 100 |

## 3. 不确定性方法选择规则

| 任务 | 首选方法 | 备选方法 | 触发条件 |
|------|---------|---------|---------|
| 回归 CI | Bootstrap (1000 resamples) | 交叉验证 CI | n_test < 30 时 Bootstrap 不可靠 |
| 回归 PI | 分位数回归 | 残差法 | 无法训练分位数模型时用残差法 |
| 回归 PI（残差法） | 正态 ± zσ | 经验分位数 | Shapiro p < 0.05 时用经验分位数 |
| 分类校准 | 可靠性图 + ECE | Platt Scaling | ECE > 0.05 时需要后校准 |
| 分类不确定性 | 预测熵 | 1 - max(prob) | 多分类时用熵，二分类两者等价 |
