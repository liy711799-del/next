# 可解释性分析参考手册

> 参考文件，被 `@evaluation-code-gen` 引用。

## SHAP Explainer 选择

| 模型类别 | Explainer | 计算速度 | 近似/精确 | 背景样本需求 |
|:---|:---|:---|:---|:---|
| 树模型（XGBoost/LightGBM/CatBoost/RF） | `TreeExplainer` | 快 O(T·L·D) | 精确 | 不需要 |
| 线性模型（LR/Ridge/Lasso） | `LinearExplainer` | 快 | 精确 | 不需要 |
| 深度学习（PyTorch/TF） | `DeepExplainer` | 中 | 近似 | 需要 100-500 背景样本 |
| 深度学习（无梯度访问） | `KernelExplainer` | 慢 | 近似 | 需要 100 背景样本 |
| 任何模型（通用但慢） | `KernelExplainer` | 很慢 O(n·M²) | 近似 | 需要 100 背景样本 |

**选择规则**：
- 能用 TreeExplainer 优先用（精确且快）
- DL 模型优先用 DeepExplainer（利用梯度加速），不可用时用 KernelExplainer
- KernelExplainer 仅限小样本（≤100），否则计算时间过长

## SHAP 分析输出

| 分析输出 | 用途 | 内容说明 |
|------|------|---------|
| Summary Values | 全局特征重要性 + 影响方向 | Top-3 最强特征标注、SHAP 值统计 |
| Waterfall Values | 单样本预测解释 | 从基线值到预测的逐步贡献 |
| Dependence Values | 特征-SHAP 关系 | 特征值 vs SHAP 值数据、交互特征分析 |
| Force Values | 单样本动态解释 | 特征推高/推低的贡献分解 |

## 排列重要性

| 参数 | 默认值 | 说明 |
|------|--------|------|
| n_repeats | 10 | 排列次数，越多越稳定 |
| random_state | 42 | 固定随机种子 |
| scoring | 主指标 | 如 "r2", "roc_auc", "f1_macro" |
| n_jobs | -1 | 并行线程数 |

## SHAP vs Permutation 对比

| 对比项 | 方法 | 何时一致 | 何时不一致 | 不一致时处理 |
|:---|:---|:---|:---|:---|
| 特征排名 | SHAP mean\|value\| vs Permutation mean drop | 特征独立时 | 特征共线性高时 | 进一步调查共线性 |
| 重要性方向 | SHAP 符号 vs Permutation drop | 单调关系时 | 非线性交互时 | 两者都报告 |

## SHAP 值求和验证

**公式**：`f(x) = base_value + sum(SHAP values)`

**验证**：`abs(sum(SHAP) + base_value - prediction) < tolerance`（默认 tolerance = 0.01）

**不通过时处理**：
- 检查 explainer 类型是否正确
- 检查多类 SHAP 值是否正确求和
- 检查特征是否对齐（训练时 vs 推理时）
