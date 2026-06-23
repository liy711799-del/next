# Workflow 03: 不确定性量化与可视化代码生成 (Uncertainty Quantification & Visualization)

> 为每个实验组生成不确定性量化脚本（uncertainty_analysis.py），实现预测区间估计、概率校准和完整的可视化输出，回答"模型对预测有多大把握"。

## 前置依赖

- `lab/scripts/exp_*/`（Phase 6 生成的所有代码包目录）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的配置文件）
- `lab/scripts/exp_*/evaluate.py`（Workflow 01 生成的评估脚本）
- `lab/scripts/exp_*/shap_analysis.py`（Workflow 02 生成的 SHAP 分析脚本）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含任务类型）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含特征列表）

## 执行步骤

### Step 1: 不确定性量化

#### 1.1 回归任务

**Bootstrap 置信区间**：
1. 对测试集进行有放回抽样（Bootstrap resampling），n_resamples = 1000
2. 对每次 resample 计算所有指标（RMSE, MAE, R², MAPE/sMAPE）
3. 取 2.5% 和 97.5% 分位数作为 95% CI 上下限
4. 报告每个指标的：点估计 + 95% CI + CI 宽度（CI 宽度反映不确定性大小）

**预测区间**（每个样本的预测区间）：
- **方法 A**：分位数回归（Quantile Regression）— 训练 3 个模型（P10, P50, P90），得到 80% 预测区间
- **方法 B**：残差法 — 计算验证集残差的标准差 σ，预测区间 = pred ± 1.96σ
- **选择规则**：能用分位数回归优先用（捕捉异方差性），否则用残差法

**防错规则**：
- 当测试集样本数 < 30 时，Bootstrap CI 不可靠 → 改用交叉验证 CI（在 train/val/test 上分别计算）
- 当残差非正态（Shapiro-Wilk p < 0.05）时，1.96σ 区间不准 → 改用残差经验分位数（取验证集残差的 5% 和 95% 分位数）
- 当残差呈现明显异方差性（残差 vs 预测值散点图呈漏斗形）时，使用局部残差标准差而非全局 σ

**代码模板**（uncertainty_analysis.py 中的回归不确定性部分）：

```python
def compute_bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    n_resamples: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> Dict[str, Dict[str, float]]:
    """
    Bootstrap 置信区间估计。
    
    对测试集进行有放回抽样，计算每个指标的置信区间。
    
    返回:
        {
            "rmse": {"point": 0.05, "ci_lower": 0.04, "ci_upper": 0.06, "ci_width": 0.02},
            "mae": {...},
            "r2": {...},
            ...
        }
    """
    rng = np.random.RandomState(seed)
    n = len(y_true)
    
    # 存储每次 resample 的指标
    bootstrap_metrics = {"rmse": [], "mae": [], "r2": [], "mape": []}
    
    for _ in range(n_resamples):
        indices = rng.randint(0, n, size=n)
        y_boot_true = y_true[indices]
        y_boot_pred = y_pred[indices]
        
        rmse = np.sqrt(np.mean((y_boot_true - y_boot_pred) ** 2))
        mae = np.mean(np.abs(y_boot_true - y_boot_pred))
        
        ss_res = np.sum((y_boot_true - y_boot_pred) ** 2)
        ss_tot = np.sum((y_boot_true - np.mean(y_boot_true)) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0
        
        # sMAPE（MAPE 防错）
        smape = 2 * np.mean(np.abs(y_boot_true - y_boot_pred) / (np.abs(y_boot_true) + np.abs(y_boot_pred) + 1e-8)) * 100
        
        bootstrap_metrics["rmse"].append(rmse)
        bootstrap_metrics["mae"].append(mae)
        bootstrap_metrics["r2"].append(r2)
        bootstrap_metrics["mape"].append(smape)
    
    # 计算 CI
    alpha = (1 - confidence) / 2
    results = {}
    for metric, values in bootstrap_metrics.items():
        values = np.array(values)
        point = np.mean(values)
        ci_lower = np.percentile(values, alpha * 100)
        ci_upper = np.percentile(values, (1 - alpha) * 100)
        results[metric] = {
            "point": round(float(point), 6),
            "ci_lower": round(float(ci_lower), 6),
            "ci_upper": round(float(ci_upper), 6),
            "ci_width": round(float(ci_upper - ci_lower), 6),
            "ci_level": confidence,
            "n_resamples": n_resamples,
        }
    
    return results


def compute_prediction_interval_residual(
    y_val: np.ndarray,
    y_val_pred: np.ndarray,
    y_test_pred: np.ndarray,
    coverage: float = 0.90,
) -> Dict[str, Any]:
    """
    基于残差法计算预测区间。
    
    使用验证集残差分布来估计测试集的预测区间。
    当残差非正态时使用经验分位数。
    """
    residuals = y_val - y_val_pred
    
    # 正态性检验
    from scipy.stats import shapiro
    if len(residuals) > 5000:
        # Shapiro-Wilk 对大样本慢，抽样
        sample = np.random.choice(residuals, 5000, replace=False)
    else:
        sample = residuals
    
    stat, p_value = shapiro(sample)
    is_normal = p_value > 0.05
    
    if is_normal:
        # 正态残差：使用 ±z*σ
        sigma = np.std(residuals)
        z = 1.645 if coverage == 0.90 else 1.96  # 90% or 95%
        lower = y_test_pred - z * sigma
        upper = y_test_pred + z * sigma
        method = "normal_residual"
    else:
        # 非正态残差：使用经验分位数
        alpha = (1 - coverage) / 2
        lower_quantile = np.percentile(residuals, alpha * 100)
        upper_quantile = np.percentile(residuals, (1 - alpha) * 100)
        lower = y_test_pred + lower_quantile
        upper = y_test_pred + upper_quantile
        method = "empirical_quantile"
    
    # 计算实际覆盖率
    y_test_true = None  # 由 run() 函数传入
    # coverage_rate = np.mean((y_test_true >= lower) & (y_test_true <= upper))
    
    return {
        "lower": lower,
        "upper": upper,
        "method": method,
        "sigma": float(np.std(residuals)) if is_normal else None,
        "residual_p_value": float(p_value),
        "is_normal": bool(is_normal),
        "target_coverage": coverage,
    }
```

#### 1.2 分类任务

**概率校准**：
1. 绘制校准曲线（可靠性图）：将预测概率分 10 个桶，计算每个桶的实际正类比例
2. 计算校准指标：
   - ECE（Expected Calibration Error）：加权平均桶偏差，目标 < 0.05
   - MCE（Maximum Calibration Error）：最大桶偏差，目标 < 0.10
   - Brier Score：均方概率误差，越小越好
3. 如 ECE > 0.05，应用 Platt Scaling（二分类）或 Isotonic Regression（多分类）进行后校准

**预测不确定性**：
- 对每个样本计算预测熵：`-sum(p * log(p))`，熵越高 = 模型越不确定
- 标记 Top-5% 最高熵的样本为"高不确定性样本"

**代码模板**（分类不确定性部分）：

```python
def compute_calibration_metrics(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    n_bins: int = 10,
) -> Dict[str, float]:
    """
    计算概率校准指标。
    
    ECE: 期望校准误差（加权平均桶偏差），目标 < 0.05
    MCE: 最大校准误差（最大桶偏差），目标 < 0.10
    Brier Score: 均方概率误差
    """
    from sklearn.metrics import brier_score_loss
    
    # 分桶
    bin_edges = np.linspace(0, 1, n_bins + 1)
    bin_indices = np.digitize(y_proba, bin_edges[1:-1])
    
    ece = 0.0
    mce = 0.0
    n = len(y_true)
    
    for i in range(n_bins):
        mask = bin_indices == i
        if np.sum(mask) == 0:
            continue
        
        bin_accuracy = np.mean(y_true[mask])
        bin_confidence = np.mean(y_proba[mask])
        bin_weight = np.sum(mask) / n
        
        gap = np.abs(bin_accuracy - bin_confidence)
        ece += bin_weight * gap
        mce = max(mce, gap)
    
    brier = brier_score_loss(y_true, y_proba)
    
    return {
        "ece": round(float(ece), 6),
        "mce": round(float(mce), 6),
        "brier_score": round(float(brier), 6),
        "n_bins": n_bins,
        "is_well_calibrated": float(ece) < 0.05,
    }


def compute_prediction_entropy(
    y_proba: np.ndarray,
) -> np.ndarray:
    """
    计算每个样本的预测熵。
    
    熵越高 = 模型越不确定。
    二分类：最大熵 = ln(2) ≈ 0.693（p=0.5 时）
    多分类：最大熵 = ln(n_classes)（均匀分布时）
    """
    # 防止 log(0)
    y_proba_safe = np.clip(y_proba, 1e-10, 1.0)
    entropy = -np.sum(y_proba_safe * np.log(y_proba_safe), axis=1)
    return entropy
```

### Step 2: 可视化生成

根据当前任务类型生成对应图表。所有图表生成逻辑内嵌到 uncertainty_analysis.py 中。所有图表保存到 `lab/diagrams/`（由后端执行时指定输出目录），PNG 格式，dpi=150。

| 图表 | 适用任务 | 文件名模式 | 必含元素 |
|:---|:---|:---|:---|
| 预测 vs 实际散点图 | 回归(表格/时序) | `pred_vs_actual.png` | 对角线 y=x, R² 标注, 95% CI 阴影带 |
| 残差 vs 预测值图 | 回归(表格/时序) | `residual_vs_pred.png` | y=0 参考线, 异方差性标注（漏斗形检测） |
| 残差直方图 + KDE | 回归(表格/时序) | `residual_hist.png` | 正态曲线叠加, 偏度/峰度标注, Shapiro p-value |
| 残差 QQ 图 | 回归(表格/时序) | `residual_qq.png` | 理论分位数线, 偏离点标注 |
| 混淆矩阵热力图 | 分类 | `confusion_matrix.png` | 行归一化, 每格含数量和百分比, 类别标签 |
| ROC 曲线 | 二分类/异常检测 | `roc_curve.png` | 对角线参考线, AUC 标注, 95% CI 阴影带 |
| PR 曲线 | 二分类/异常检测(正样本少) | `pr_curve.png` | 随机基线标注, AP 标注 |
| 预测序列对比图 | 时序回归 | `prediction_sequence.png` | 实际值曲线, 预测值曲线, 预测区间阴影 |
| 学习曲线 | 所有 | `learning_curve.png` | train/val 两条线, x=训练样本数或 epoch |
| 校准曲线 | 分类 | `calibration_curve.png` | 完美校准对角线, 10 个桶, ECE 标注 |
| 预测区间带图 | 回归 | `prediction_interval.png` | 点预测线 + 上下界阴影带 |
| Bootstrap CI 图 | 回归 | `bootstrap_ci.png` | 点估计 + CI 误差棒, 所有指标并排 |
| 不确定性样本图 | 所有 | `uncertainty_samples.png` | 高不确定性样本高亮标注 |

**图表质量要求**：
- 所有图表必须有：标题、轴标签、图例、网格线（可选）
- 中文字体必须正确显示（先 `setup_cjk()`，helper 见 `lab/scripts/matplotlib_cjk.py`）
- 图表分辨率 ≥ 150 dpi
- 图表尺寸：单图 8×6 英寸，多子图 12×8 英寸

### Step 3: 高不确定性样本识别

1. 计算每个样本的预测不确定性得分：
   - 回归：残差绝对值 / 预测区间宽度
   - 分类：预测熵 或 1 - max(预测概率)
2. 排序并提取 Top-5 最大不确定性样本
3. 对每个样本记录：样本 ID、特征值、预测值、实际值、不确定性得分、原因推测、是否需人工审核

### Step 4: 生成 uncertainty_analysis.py 文件

为每个实验组生成完整的 `uncertainty_analysis.py`，输出到 `lab/scripts/exp_{FE_ID}_{MODEL_ID}/uncertainty_analysis.py`。

**脚本结构**：
- 文件头：实验标识、任务类型、不确定性方法
- Bootstrap CI 计算函数
- 预测区间计算函数（回归）/ 概率校准函数（分类）
- 预测熵计算函数（分类）
- 可视化生成函数（按任务类型选择）
- 高不确定性样本识别函数
- 主分析函数 `run()`（加载模型 → 加载数据 → 预测 → 不确定性量化 → 生成图表 → 保存结果）
- CLI 入口（argparse）

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 不确定性分析脚本（每个实验一个） | `lab/scripts/exp_{FE_ID}_{MODEL_ID}/uncertainty_analysis.py` | lab |

## 闸门（Skill 完成确认）

本 workflow 完成后，Skill 07 全部 workflows 执行完毕：

- [ ] Workflow 01 (评估指标实现): 完成 ✓
- [ ] Workflow 02 (SHAP 可解释性): 完成 ✓
- [ ] Workflow 03 (不确定性量化): 完成 ✓
- [ ] 每个实验组的 evaluate.py 已生成（N_FE × N_MODELS 个）
- [ ] 每个实验组的 shap_analysis.py 已生成（N_FE × N_MODELS 个）
- [ ] 每个实验组的 uncertainty_analysis.py 已生成（N_FE × N_MODELS 个）
- [ ] baseline_eval.py 已生成（全局共享）
- [ ] 评估脚本接口与 Phase 6 训练脚本兼容（模型加载、特征列名、目标列名一致）
- [ ] 每个脚本支持 CLI 参数独立运行
- [ ] 可视化图表生成逻辑已内嵌到各脚本中
- [ ] 确认记录已填写
- [ ] **确认：未执行任何评估代码、未产出任何评估结果**
- [ ] 已核对 `checklists/readiness_check.md` 全部项目
