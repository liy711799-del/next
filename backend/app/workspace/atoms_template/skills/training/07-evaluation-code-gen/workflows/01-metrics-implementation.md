# Workflow 01: 评估指标实现与基线对比 (Metrics Implementation & Baseline Comparison)

> 为每个实验组生成独立的评估脚本（evaluate.py），覆盖当前任务类型的所有指标体系，实现基线对比逻辑。回答"模型到底比简单方法好多少"。

## 前置依赖

- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含实验矩阵、评估指标定义、任务类型）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `products/reports/baseline_report.md`（Phase 2 基线定义与可学性评分）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告，含基线模型定义）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含特征列表）
- `lab/scripts/exp_*/`（Phase 6 生成的代码包目录）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的配置文件）

## 执行步骤

### Step 1: 读取实验计划并提取评估需求

从 `experiment_plan.json` 中提取所有实验的评估需求：

| 字段 | 来源 | 示例值 |
|------|------|--------|
| 任务类型 | `experiment_plan.json.evaluation_metrics.task_type` | `binary_classification` |
| 目标列 | `experiment_plan.json.data_contract.target_column` | `AI_7011LT1102_AV` |
| 主指标 | `experiment_plan.json.evaluation_metrics.primary` | `r2` / `auc_roc` |
| 辅助指标 | `experiment_plan.json.evaluation_metrics.secondary` | `["rmse", "mae", "adjusted_r2"]` |
| 实验总数 | `experiment_plan.json.metadata.n_experiments` | 12 |
| 实验列表 | `experiment_plan.json.experiment_matrix[*].exp_id` | exp_e1_xgboost, exp_e2_mlp, ... |
| FE 策略数 | 从 fe_report.md 读取 | 3 (e1/e2/e3) |
| 候选模型数 | 从 model_selection_report.md 读取 | 4 (xgboost/rf/mlp/lstm) |

**评估需求提取表**：

| 实验 ID | FE 策略 | 模型 | 角色 | 任务类型 | 主指标 | 辅助指标 | 优先级 |
|---------|---------|------|------|---------|--------|---------|--------|
| exp_e1_xgboost | e1 (保守清洗) | XGBoost | 主力 | ${task_type} | ${primary} | ${secondary} | P2 |
| exp_e1_rf | e1 (保守清洗) | RandomForest | 主力 | ${task_type} | ${primary} | ${secondary} | P2 |
| exp_e2_xgboost | e2 (标准清洗) | XGBoost | 主力 | ${task_type} | ${primary} | ${secondary} | P2 |
| ... | ... | ... | ... | ... | ... | ... | ... |

### Step 2: 按任务类型定义评估函数

根据任务类型实现 `compute_*_metrics()` 函数。每个评估脚本必须包含**所有任务类型**的指标函数（即使当前只用一部分），确保代码框架完整。

| 任务类型 | 必含指标 | 可选指标 | 注意防错 |
|:---|:---|:---|:---|
| 二分类 | AUC-ROC, F1 (macro/weighted), Precision (macro/weighted), Recall (macro/weighted), Accuracy, PR-AUC | Matthews CC, Cohen's Kappa, Specificity | 类别不平衡时优先看 PR-AUC 而非 AUC-ROC；y_proba 必须存在才能计算 AUC |
| 多分类 | Macro/Micro/Weighted F1, Accuracy, Per-class Precision/Recall | Confusion Matrix normalized, Cohen's Kappa | 必须用 macro-average 看少数类表现；AUC 用 ovr 模式 |
| 回归(表格) | RMSE, MAE, R², MAPE, MedAE | Explained Variance, Adjusted R², Max Error | MAPE 在 y≈0 时失真 → 改用 sMAPE；R² < 0 说明模型不如均值基线 |
| 回归(时序) | 表格回归指标 + sMAPE + MASE + 方向准确率 + 分步 RMSE | Coverage Probability, Theil's U | 分步 RMSE 需按预测 horizon 逐一计算；方向准确率 = sign(Δy_pred) == sign(Δy_true) 的比例 |
| 聚类 | Silhouette, Calinski-Harabasz, Davies-Bouldin | Inertia, CH Index | Silhouette < 0.2 表示簇结构弱；k 必须在 [2, n_samples-1] 范围内 |
| 异常检测 | Precision@K, ROC-AUC, PR-AUC, F1 (最优阈值) | Average Precision, Recall@K | 正样本极少时 PR-AUC 比 ROC-AUC 更可靠；K = 预期异常数 |

**强制要求**：
- 每个指标函数必须有完整的类型注解和 docstring
- 函数签名统一为 `compute_*(y_true: np.ndarray, y_pred: np.ndarray, **kwargs) -> Dict[str, float]`
- 禁止硬编码分类阈值（如 0.5），必须作为参数传入（`threshold: float = 0.5`）
- 类别不平衡场景：必须同时报告 macro 和 weighted 版本
- 回归任务：当 y_true 包含接近 0 的值时，MAPE 自动切换为 sMAPE

**代码结构模板**（evaluate.py 的指标函数部分）：

```python
# ============================================================================
# 指标计算函数（按任务类型）
# ============================================================================

def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_val: np.ndarray = None,
    y_pred_val: np.ndarray = None,
) -> Dict[str, float]:
    """
    计算回归指标。
    
    必含指标: RMSE, MAE, R², MAPE (或 sMAPE), MedAE
    可选指标: Adjusted R², Explained Variance, Max Error
    
    参数:
        y_true: 真实值
        y_pred: 预测值
        y_val: 验证集真实值（用于 Adjusted R² 计算样本数）
        y_pred_val: 验证集预测值（可选）
    
    返回:
        包含所有指标的字典
    """
    from sklearn.metrics import (
        mean_squared_error, mean_absolute_error, r2_score,
        mean_absolute_percentage_error, median_absolute_error,
        explained_variance_score, max_error
    )
    
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    mae = mean_absolute_error(y_true, y_pred)
    r2 = r2_score(y_true, y_pred)
    
    # MAPE 防错：y 接近 0 时改用 sMAPE
    if np.min(np.abs(y_true)) < 1e-6:
        smape = 2 * np.mean(np.abs(y_true - y_pred) / (np.abs(y_true) + np.abs(y_pred) + 1e-8)) * 100
        mape = smape  # 用 sMAPE 替代
    else:
        mape = mean_absolute_percentage_error(y_true, y_pred) * 100
    
    medae = median_absolute_error(y_true, y_pred)
    
    n = len(y_true)
    p = 1  # 可根据实际特征数调整
    adj_r2 = 1 - (1 - r2) * (n - 1) / (n - p - 1) if n > p + 1 else r2
    
    return {
        "rmse": float(rmse),
        "mae": float(mae),
        "r2": float(r2),
        "mape": float(mape),
        "medae": float(medae),
        "adjusted_r2": float(adj_r2),
        "explained_variance": float(explained_variance_score(y_true, y_pred)),
        "max_error": float(max_error(y_true, y_pred)),
    }


def compute_binary_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray = None,
    threshold: float = 0.5,
) -> Dict[str, float]:
    """
    计算二分类指标。
    
    必含指标: AUC-ROC, F1 (macro/weighted), Precision (macro/weighted),
              Recall (macro/weighted), Accuracy, PR-AUC
    """
    from sklearn.metrics import (
        accuracy_score, precision_score, recall_score, f1_score,
        roc_auc_score, average_precision_score, matthews_corrcoef,
        cohen_kappa_score, confusion_matrix
    )
    
    metrics = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(precision_score(y_true, y_pred, average="macro", zero_division=0)),
        "precision_weighted": float(precision_score(y_true, y_pred, average="weighted", zero_division=0)),
        "recall_macro": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
        "recall_weighted": float(recall_score(y_true, y_pred, average="weighted", zero_division=0)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "f1_weighted": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
        "mcc": float(matthews_corrcoef(y_true, y_pred)),
        "kappa": float(cohen_kappa_score(y_true, y_pred)),
    }
    
    if y_proba is not None:
        # AUC-ROC（二分类取正类概率）
        pos_proba = y_proba[:, 1] if y_proba.ndim == 2 else y_proba
        metrics["auc_roc"] = float(roc_auc_score(y_true, pos_proba))
        metrics["auc_pr"] = float(average_precision_score(y_true, pos_proba))
    
    # 混淆矩阵
    cm = confusion_matrix(y_true, y_pred)
    metrics["confusion_matrix"] = cm.tolist()
    
    return metrics


def compute_time_series_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    horizon: int = None,
) -> Dict[str, float]:
    """
    计算时序回归指标。
    
    必含指标: RMSE, MAE, R², sMAPE, MASE, 方向准确率, 分步 RMSE
    """
    # 基础回归指标
    base = compute_regression_metrics(y_true, y_pred)
    
    # sMAPE (对称 MAPE)
    smape = 2 * np.mean(np.abs(y_true - y_pred) / (np.abs(y_true) + np.abs(y_pred) + 1e-8)) * 100
    
    # MASE (Mean Absolute Scaled Error)
    # 相对于 Naive forecast (last value) 的 MAE 比值
    naive_pred = np.roll(y_true, 1)[1:]  # y[t-1] 作为 y[t] 的预测
    naive_actual = y_true[1:]
    naive_mae = np.mean(np.abs(naive_actual - naive_pred))
    mae = base["mae"]
    mase = mae / naive_mae if naive_mae > 1e-8 else float("inf")
    
    # 方向准确率
    if len(y_true) > 1:
        actual_direction = np.sign(np.diff(y_true))
        pred_direction = np.sign(np.diff(y_pred))
        direction_accuracy = float(np.mean(actual_direction == pred_direction))
    else:
        direction_accuracy = float("nan")
    
    # 分步 RMSE（多步预测场景）
    # 对每个预测步 h，将第 h 步的预测值与第 h 步的实际值对齐比较
    stepwise_rmse = {}
    if horizon is not None:
        if y_true.ndim == 2 and y_true.shape[1] >= horizon:
            # 多步预测格式：(n_samples, horizon)，按列对应每个预测步
            for h in range(horizon):
                stepwise_rmse[f"step_{h+1}_rmse"] = float(np.sqrt(np.mean((y_true[:, h] - y_pred[:, h]) ** 2)))
        elif len(y_true) >= horizon:
            # 展平长序列格式：跳过前 h 个时间步以对齐第 h 步预测与实际值
            for h in range(1, horizon + 1):
                stepwise_rmse[f"step_{h}_rmse"] = float(np.sqrt(np.mean((y_true[h:] - y_pred[h:]) ** 2)))
    
    base.update({
        "smape": float(smape),
        "mase": float(mase),
        "direction_accuracy": direction_accuracy,
        "stepwise_rmse": stepwise_rmse,
    })
    
    return base
```

### Step 3: 基线策略定义（内嵌到各 evaluate.py 中，不再生成独立文件）

> **~~baseline_eval.py 已弃用~~**：基线计算逻辑直接内嵌到每个 evaluate.py 中（见 Step 7）。此处仅定义基线策略表，供各 evaluate.py 的 `compute_baseline_metrics()` 函数参考。

各任务类型的基线策略：

| 任务类型 | 基线策略 | 实现 | 预期表现 |
|:---|:---|:---|:---|
| 二分类 | DummyClassifier(stratified) | 按训练集类别分布随机预测 | AUC ≈ 0.5 |
| 二分类 | DummyClassifier(most_frequent) | 始终预测多数类 | Accuracy = 多数类占比 |
| 多分类 | DummyClassifier(most_frequent) | 始终预测多数类 | Accuracy = 1/n_classes (均衡时) |
| 回归(表格) | DummyRegressor(median) | 预测训练集中位数 | R² ≈ 0, MAE = 中位数绝对偏差 |
| 回归(表格) | DummyRegressor(mean) | 预测训练集均值 | R² ≈ 0 |
| 回归(表格) | Ridge(alpha=1.0) | 简单线性模型（可训练基线） | 线性信号上界 |
| 时序 | Naive (last value) | y_pred[t] = y[t-1] | sMAPE 取决于序列平稳性 |
| 时序 | Seasonal Naive | y_pred[t] = y[t-season_length] | 有季节性时优于 Naive |
| 聚类 | KMeans(k=2) | 最简单二分 | Silhouette 取决于数据结构 |
| 异常检测 | IsolationForest(default) | 默认参数 | 作为无监督基线 |

**强制要求**：
- 基线模型必须与当前模型使用相同的 train/val/test 切分（通过 config.json 中的 data_paths 加载）
- 基线模型的评估指标必须与当前模型完全一致（调用同一 compute_*_metrics 函数）
- ~~基线结果输出到 baseline_eval.py~~ → **基线计算逻辑内嵌到每个 evaluate.py 的 `compute_baseline_metrics()` 函数中**

### Step 4: 基线对比逻辑

在 `evaluate.py` 中实现基线对比函数：

| 对比项 | 公式 | 解读 | 适用场景 |
|:---|:---|:---|:---|
| 相对提升 | `(current - baseline) / |baseline| × 100%` | > 0 表示优于基线 | 基线 ≠ 0 且"越大越好"的指标 |
| 绝对提升 | `current - baseline` | 直接差值 | R²、AUC 等 [0,1] 指标；或基线 = 0 时 |
| 降低率 | `(baseline - current) / baseline × 100%` | 正数表示改善 | RMSE、MAE 等"越小越好"的指标 |

**防错规则**：
- 基线值为 0 时（如 DummyRegressor 的 R²=0），不使用相对提升公式 → 改用绝对提升
- RMSE/MAE 等"越小越好"的指标：降低率 = `(baseline - current) / baseline × 100%`（正数表示改善）
- 必须在报告中同时报告绝对值和相对改善，禁止只报告相对改善
- 基线值 < 0 时（如 R² 可能为负），使用绝对提升而非相对提升

**基线对比函数模板**：

```python
def compute_baseline_comparison(
    current_metrics: Dict[str, float],
    baseline_metrics: Dict[str, float],
    metric_direction: Dict[str, str] = None,
) -> Dict[str, Dict[str, float]]:
    """
    计算当前模型与基线的对比。
    
    参数:
        current_metrics: 当前模型的指标字典
        baseline_metrics: 基线模型的指标字典
        metric_direction: 指标方向字典，{"r2": "higher_is_better", "rmse": "lower_is_better", ...}
                         默认: RMSE/MAE/MAPE 为 lower_is_better，其余为 higher_is_better
    
    返回:
        对比结果字典: {metric: {"baseline": x, "current": y, "improvement": z, "type": "relative/absolute"}}
    """
    if metric_direction is None:
        metric_direction = {
            "rmse": "lower_is_better", "mae": "lower_is_better", "mape": "lower_is_better",
            "smape": "lower_is_better", "mase": "lower_is_better", "medae": "lower_is_better",
            "max_error": "lower_is_better",
            "r2": "higher_is_better", "adjusted_r2": "higher_is_better",
            "auc_roc": "higher_is_better", "auc_pr": "higher_is_better",
            "f1_macro": "higher_is_better", "f1_weighted": "higher_is_better",
            "accuracy": "higher_is_better", "precision_macro": "higher_is_better",
            "recall_macro": "higher_is_better",
        }
    
    comparison = {}
    for key in current_metrics:
        if key not in baseline_metrics:
            continue
        
        baseline_val = baseline_metrics[key]
        current_val = current_metrics[key]
        direction = metric_direction.get(key, "higher_is_better")
        
        if baseline_val == 0:
            # 基线为 0，使用绝对提升
            improvement = current_val - baseline_val
            comparison[key] = {
                "baseline": round(baseline_val, 6),
                "current": round(current_val, 6),
                "absolute_improvement": round(improvement, 6),
                "improvement_type": "absolute",
                "interpretation": "better" if (direction == "higher_is_better" and improvement > 0) or (direction == "lower_is_better" and improvement < 0) else "worse",
            }
        elif direction == "lower_is_better":
            # 越小越好的指标（RMSE/MAE 等）
            reduction_rate = (baseline_val - current_val) / abs(baseline_val) * 100
            comparison[key] = {
                "baseline": round(baseline_val, 6),
                "current": round(current_val, 6),
                "reduction_rate_pct": round(reduction_rate, 2),
                "absolute_reduction": round(baseline_val - current_val, 6),
                "improvement_type": "relative",
                "interpretation": "better" if reduction_rate > 0 else "worse",
            }
        else:
            # 越大越好的指标
            improvement_rate = (current_val - baseline_val) / abs(baseline_val) * 100
            comparison[key] = {
                "baseline": round(baseline_val, 6),
                "current": round(current_val, 6),
                "improvement_pct": round(improvement_rate, 2),
                "absolute_improvement": round(current_val - baseline_val, 6),
                "improvement_type": "relative",
                "interpretation": "better" if improvement_rate > 0 else "worse",
            }
    
    return comparison
```

### Step 5: 接口兼容性检查

生成接口验证逻辑到每个 evaluate.py 中：

| 检查项 | 要求 | 验证方式 |
|:---|:---|:---|
| 模型文件格式 | 与 train.py 保存格式一致（.pkl 或 .pth） | 从 config.json 读取 model_save_format，尝试 joblib.load 或 torch.load |
| 特征名顺序 | 与训练时 fit 的顺序一致 | 加载 feature_pipeline.pkl，验证 transform 后的列数与预期一致 |
| 目标列名 | 与 config.json 中 target_column 一致 | 从 config.json 读取，加载数据后验证列存在 |
| 数据预处理 | 使用同一 feature_pipeline.pkl | evaluate.py 加载 train.py 保存的 feature_pipeline.pkl |

**接口验证代码片段**（嵌入每个 evaluate.py 启动时）：

```python
def validate_interface(config: Dict) -> bool:
    """验证评估脚本与训练脚本的接口兼容性。"""
    errors = []
    
    # 1. 检查模型文件是否存在
    model_path = config.get("model_path", os.path.join(os.path.dirname(__file__), "best_model.pkl"))
    if not os.path.exists(model_path):
        errors.append(f"模型文件不存在: {model_path}")
    
    # 2. 检查特征 pipeline 是否存在
    pipeline_path = config.get("pipeline_path", os.path.join(os.path.dirname(__file__), "feature_pipeline.pkl"))
    if not os.path.exists(pipeline_path):
        errors.append(f"特征 Pipeline 文件不存在: {pipeline_path}")
    
    # 3. 检查数据文件是否存在
    for split in ["train", "val", "test"]:
        data_path = config.get(f"{split}_data_path")
        if data_path and not os.path.exists(data_path):
            errors.append(f"{split} 数据文件不存在: {data_path}")
    
    # 4. 验证 config.json 完整性
    required_keys = ["experiment_id", "model_name", "task_type", "target_column", "seed"]
    for key in required_keys:
        if key not in config:
            errors.append(f"config.json 缺少必需字段: {key}")
    
    if errors:
        for err in errors:
            logger.error(f"[INTERFACE_CHECK_FAIL] {err}")
        return False
    
    logger.info("[INTERFACE_CHECK_PASS] 所有接口兼容性检查通过")
    return True
```

### Step 6: 生成 evaluate.py 文件


为每个实验组生成完整的 `evaluate.py`，输出到 `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/evaluate.py`。

> **目录命名规范**：与 Phase 6 保持一致，使用 `exp_l{N}_{变量值缩写}` 格式（详见 `05_experiment_planning/workflows/01-layered-strategy-design.md` Step 4）。例如：`exp_l1_xgb_e1/evaluate.py`、`exp_l2_e4/evaluate.py`、`exp_l3_2l64_w60_5/evaluate.py`。

**脚本结构**：
- 文件头：实验标识、FE 策略描述、模型名称、角色（基线/主力/探索）
- 指标计算函数（覆盖全任务类型）
- 基线对比函数
- 模型加载函数（支持 .pkl 和 .pth）
- 数据加载函数（使用与 train.py 相同的路径）
- 主评估函数 `run()`（加载模型 → 加载数据 → 预测 → 计算指标 → 基线对比 → 保存结果）
- 接口验证函数
- CLI 入口（argparse）

### Step 7: 基线对比实现（自包含，不依赖外部 baseline_eval.py）

> **自包含铁律**：基线指标的计算逻辑必须内嵌在每个 evaluate.py 中，或从同目录的 config.json 中读取预计算的基线值。禁止在运行时 `import baseline_eval` 或 `from baseline_eval import ...`。

**实现方式**（二选一，生成时确定）：

**方式 A（推荐）：内嵌基线计算逻辑**
在 evaluate.py 中包含 `compute_baseline_metrics()` 函数，直接用 DummyClassifier/DummyRegressor 计算基线指标：
```python
def compute_baseline_metrics(X_train, y_train, X_val, y_val, task_type, seed=42):
    """内嵌基线计算，不依赖外部文件"""
    if task_type == "classification":
        from sklearn.dummy import DummyClassifier
        baseline = DummyClassifier(strategy="most_frequent", random_state=seed)
    else:
        from sklearn.dummy import DummyRegressor
        baseline = DummyRegressor(strategy="mean")
    baseline.fit(X_train, y_train)
    y_pred = baseline.predict(X_val)
    return compute_metrics(y_val, y_pred, task_type)
```

**方式 B：从 config.json 读取预计算基线值**
config.json 中包含 `baseline_metrics` 字段（由 Phase 5 实验计划预填入）：
```python
baseline_metrics = config.get("baseline_metrics", {})
```

> **注意**：旧版设计中 `baseline_eval.py` 作为全局共享脚本已被弃用。打包时不再需要此文件。

> **⚠️ 自包含性要求（强制执行）**
>
> **evaluate.py 是完全自包含的脚本**，所有指标计算函数、基线对比逻辑全部内嵌在 evaluate.py 中，或从**同目录**的工具文件 import（如 `from eval_utils import compute_metrics`）。**不 import 实验目录之外**的任何本地 .py 文件。
>
> 禁止的写法：
> - ❌ `from baseline_eval import ...`（baseline_eval.py 在实验目录之外）
> - ❌ `import sys; sys.path.append("lab/scripts")`（路径 hack）
> - ❌ `exec(open("lab/scripts/...").read())`（动态执行外部文件）
> - ❌ `json.load(open("lab/reports/architecture_spec.json"))`（读取外部 JSON）
>
> 允许的写法：
> - ✅ `from sklearn.dummy import DummyClassifier`（第三方库 import）
> - ✅ `import shap`（第三方库 import）
> - ✅ `from eval_utils import compute_metrics`（同目录 .py 文件 import）
> - ✅ `json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))`（读取同目录 config）
> - ✅ `joblib.load(os.path.join(os.path.dirname(__file__), "feature_pipeline.pkl"))`（读取同目录产物）
>
> **shap_analysis.py 同样自包含**：
> - DL 模型的 explainer 选择逻辑直接根据 config.json 中的 `dl_model.architecture_type` 字段判断
> - ❌ 禁止读取外部 `architecture_spec.json` 文件
> - ✅ 从同目录 config.json 的 `dl_model.architecture_type` 获取架构类型

因此，在 Phase 8 打包 package 时：
- **必须打包**：evaluate.py、shap_analysis.py、uncertainty_analysis.py（每个实验目录内，自包含）
- **不再打包**：baseline_eval.py（已弃用，基线逻辑内嵌到各 evaluate.py 中）
- **不再打包**：experiment_runner.py（本地运行器，LaunchPad 环境使用 evaluate_runner.py 代替）

**模型间统计比较**：
在生成 evaluate.py 时，除计算原始指标外，还需包含模型间比较函数：
- `compare_models(model_a_metrics, model_b_metrics, method="bootstrap")` → 返回 p-value 和显著性结论
- 多模型场景使用 `compare_all_models(metrics_dict)` → 返回 pairwise 比较矩阵
- 输出格式：`model_comparison.json`，包含每对模型的指标差异、CI、p-value、显著性标记

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 评估脚本（每个实验一个） | `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/evaluate.py` | lab |

> **注意**：baseline_eval.py 已弃用，基线逻辑内嵌到各 evaluate.py 中。

## 闸门确认 (Gate Check)
- [ ] 每个实验的 `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/evaluate.py` 已生成（对照实验计划中的实验列表逐项确认）
- [ ] 每个 evaluate.py 包含所有任务类型的指标函数（`compute_regression_metrics` / `compute_binary_classification_metrics` / `compute_time_series_metrics`），含完整类型注解和 docstring
- [ ] 基线对比逻辑已内嵌（`compute_baseline_comparison` + `compute_baseline_metrics`），无 `import baseline_eval` 外部依赖
- [ ] 接口验证函数 `validate_interface` 存在，覆盖模型文件、特征 pipeline、数据文件、config 完整性 4 项检查
- [ ] 禁止硬编码分类阈值（`threshold` 参数化）、MAPE 自动切换 sMAPE、类别不平衡同时报告 macro + weighted
- [ ] 可进入下一 Workflow
