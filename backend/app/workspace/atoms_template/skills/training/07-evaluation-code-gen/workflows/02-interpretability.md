# Workflow 02: SHAP 可解释性分析代码生成 (Interpretability Code Generation)

> 为每个实验组生成 SHAP 可解释性分析脚本（shap_analysis.py），实现全局和局部特征重要性分析，回答"模型为什么做出这个预测"。

## 前置依赖

- `lab/scripts/exp_*/`（Phase 6 生成的所有代码包目录）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的配置文件）
- `lab/scripts/exp_*/evaluate.py`（Workflow 01 生成的评估脚本）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含任务类型和评估指标）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含特征列表）

## 执行步骤

### Step 1: 确定 SHAP Explainer 类型

根据每个实验的模型类型选择正确的 SHAP explainer，选错会导致错误结果或极慢计算：

| 模型类别 | Explainer | 计算速度 | 近似/精确 | 背景样本需求 | 选择理由 |
|:---|:---|:---|:---|:---|:---|
| 树模型（XGBoost/LightGBM/CatBoost/RF/ET） | `TreeExplainer` | 快（O(T·L·D)） | 精确 | 不需要 | 利用树结构直接计算，精确且高效 |
| 线性模型（LR/Ridge/Lasso/ElasticNet） | `LinearExplainer` | 快 | 精确 | 不需要 | 利用线性模型权重直接计算 |
| 深度学习（PyTorch） | `DeepExplainer` | 中 | 近似 | 需要 100-500 背景样本 | 利用梯度加速，比 KernelExplainer 快 100× |
| 深度学习（TensorFlow/Keras） | `DeepExplainer` | 中 | 近似 | 需要 100-500 背景样本 | 同上 |
| 任何模型（通用但慢） | `KernelExplainer` | 很慢（O(n·M²)） | 近似 | 需要 ~100 背景样本 | 模型无关，当无专用 explainer 时的 fallback |
| SVM/核方法 | `KernelExplainer` | 很慢 | 近似 | 需要 ~100 背景样本 | 无专用 explainer，只能用 KernelExplainer |

**选择规则**（嵌入每个 shap_analysis.py 中的逻辑）：
1. 优先检测树模型（XGBoost/LightGBM/CatBoost/RF）→ TreeExplainer
2. 其次检测线性模型 → LinearExplainer
3. DL 模型优先用 DeepExplainer（利用梯度加速）
4. 不可用时用 KernelExplainer（限制背景样本 ≤ 100，否则计算时间过长）
5. KernelExplainer 仅限小样本场景，否则计算时间 O(n·M²) 过长

### Step 2: 生成 SHAP Summary Plot（全局解释）

蜂群图（Beeswarm plot），展示每个特征对预测的影响：
- X 轴：SHAP 值（正 = 推高预测值，负 = 推低预测值）
- Y 轴：特征按 mean|SHAP| 排序（最重要的在最上方）
- 颜色：特征值（红色 = 高特征值，蓝色 = 低特征值）
- 标注 Top-3 最强特征的均值 SHAP 值和影响方向（正向/负向）

**代码模板**（嵌入 shap_analysis.py）：

```python
def generate_summary_plot(
    shap_values: np.ndarray,
    X: pd.DataFrame,
    save_path: str,
    top_n: int = 3,
):
    """
    生成 SHAP Summary Plot（蜂群图）。
    
    展示每个特征对预测的影响，按重要性排序。
    红色 = 高特征值推高/推低预测，蓝色 = 低特征值推高/推低预测。
    """
    import shap
    
    # Top-N 特征
    mean_abs_shap = np.abs(shap_values).mean(axis=0)
    top_indices = np.argsort(mean_abs_shap)[-top_n:][::-1]
    top_features = [X.columns[i] for i in top_indices]
    top_values = [mean_abs_shap[i] for i in top_indices]
    
    plt.figure(figsize=(12, max(8, len(X.columns) * 0.4)))
    shap.summary_plot(
        shap_values,
        X,
        show=False,
        plot_size=(12, max(8, len(X.columns) * 0.4)),
        plot_type="dot",
    )
    plt.title(f"SHAP Summary Plot — Top-3: {', '.join(top_features)}")
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close()
    
    logger.info(f"Summary plot saved: {save_path}")
    logger.info(f"Top-{top_n} features: {list(zip(top_features, [round(v, 4) for v in top_values]))}")
```

### Step 3: 生成 SHAP Waterfall Plot（局部解释）

对至少 4 个典型样本生成 Waterfall 图，展示从基线值到最终预测的逐步贡献：

| 样本类型 | 选择标准 | 目的 |
|:---|:---|:---|
| 典型正样本 | 预测值 > 均值 + 1 std | 展示模型如何推高预测 |
| 典型负样本 | 预测值 < 均值 - 1 std | 展示模型如何推低预测 |
| 最大误差样本 | |y_true - y_pred| 最大 | 分析模型犯错原因 |
| 边界样本（分类） | 预测概率 ∈ [0.45, 0.55] | 展示模型为何犹豫不决 |

**代码模板**：

```python
def generate_waterfall_plots(
    shap_values: np.ndarray,
    X: pd.DataFrame,
    y_pred: np.ndarray,
    y_true: np.ndarray = None,
    save_dir: str = ".",
    n_samples: int = 4,
    base_value: float = 0,
):
    """
    为典型样本生成 Waterfall 图（从基线到预测的逐步贡献）。
    
    选择的样本:
    1. 预测值最高的样本
    2. 预测值最低的样本
    3. 预测误差最大的样本
    4. 预测最接近阈值的样本（分类）
    """
    import shap
    
    # 选择典型样本
    n = len(y_pred)
    selected_indices = []
    
    # 1. 预测值最高
    selected_indices.append(int(np.argmax(y_pred)))
    # 2. 预测值最低
    selected_indices.append(int(np.argmin(y_pred)))
    # 3. 最大误差
    if y_true is not None:
        selected_indices.append(int(np.argmax(np.abs(y_true - y_pred))))
    # 4. 最接近均值（边界样本）
    selected_indices.append(int(np.argmin(np.abs(y_pred - np.mean(y_pred)))))
    
    # 去重
    selected_indices = list(dict.fromkeys(selected_indices))[:n_samples]
    
    for idx in selected_indices:
        sample_shap = shap_values[idx]
        sample_features = X.iloc[idx].values
        feature_names = X.columns.tolist()
        
        explanation = shap.Explanation(
            values=sample_shap,
            base_values=base_value,
            data=sample_features,
            feature_names=feature_names,
        )
        
        save_path = os.path.join(save_dir, f"shap_waterfall_sample_{idx}.png")
        plt.figure(figsize=(12, 6))
        shap.plots.waterfall(explanation, show=False, max_display=15)
        plt.title(f"Sample #{idx}: pred={y_pred[idx]:.4f}" + 
                  (f", actual={y_true[idx]:.4f}" if y_true is not None else ""))
        plt.tight_layout()
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.close()
        logger.info(f"Waterfall plot saved: {save_path}")
```

### Step 4: 生成 SHAP Dependence Plot（特征效应）

对 Top-5 特征生成 Dependence plot，可视化特征值与 SHAP 值的非线性关系：

- X 轴：特征值
- Y 轴：该特征的 SHAP 值
- 颜色：第二个最强交互特征的值（用于检测交互效应）
- 目的：识别非线性关系和特征交互

**代码模板**：

```python
def generate_dependence_plots(
    shap_values: np.ndarray,
    X: pd.DataFrame,
    save_dir: str = ".",
    top_n: int = 5,
):
    """为 Top-N 特征生成 SHAP Dependence Plot。"""
    import shap
    
    # Top-N 特征（按 mean|SHAP| 排序）
    mean_abs_shap = np.abs(shap_values).mean(axis=0)
    top_indices = np.argsort(mean_abs_shap)[-top_n:][::-1]
    
    for idx in top_indices:
        feature_name = X.columns[idx]
        save_path = os.path.join(save_dir, f"shap_dependence_{feature_name}.png")
        
        plt.figure(figsize=(8, 6))
        shap.dependence_plot(
            idx,
            shap_values,
            X,
            show=False,
            ax=plt.gca(),
        )
        plt.title(f"SHAP Dependence: {feature_name}")
        plt.tight_layout()
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.close()
        logger.info(f"Dependence plot saved: {save_path}")
```

### Step 5: 排列重要性 (Permutation Importance)

计算排列重要性，与 SHAP 重要性交叉验证：

| 对比项 | 方法 | 何时一致 | 何时不一致 | 不一致时处理 |
|:---|:---|:---|:---|:---|
| 特征排名 | SHAP mean\|value\| vs Permutation mean drop | 特征独立时 | 特征共线性高时 | 进一步调查共线性，两者都报告 |
| 重要性方向 | SHAP 符号 vs Permutation drop | 单调关系时 | 非线性交互时 | 两者都报告，标注"需调查" |

**参数**：`n_repeats=10, random_state=42, scoring=主指标`，在测试集上计算。

### Step 6: 生成 shap_analysis.py 文件

为每个实验组生成完整的 `shap_analysis.py`，输出到 `lab/scripts/exp_{FE_ID}_{MODEL_ID}/shap_analysis.py`。

**脚本结构**：
- 文件头：实验标识、模型类型、explainer 类型
- Explainer 选择函数（自动匹配模型类型）
- SHAP 值计算函数
- Summary plot 生成函数
- Waterfall plot 生成函数
- Dependence plot 生成函数
- 排列重要性计算函数
- SHAP vs Permutation 对比函数
- 主分析函数 `run()`（加载模型 → 加载数据 → 计算 SHAP → 生成图表 → 保存报告）
- CLI 入口（argparse）

### Step 7: 防错检查逻辑

在每个 shap_analysis.py 中嵌入防错检查：

| 检查项 | 要求 | 验证结果 |
|:---|:---|:---|
| Explainer 类型 | 与模型类型匹配（参考 Step 1 表格） | Pass/Fail + 日志记录 |
| 背景样本数 | DL 模型 ≥ 100，KernelExplainer ≤ 100 | Pass/Fail |
| SHAP 值求和验证 | sum(SHAP) ≈ prediction - base_value（误差 < 0.01） | Pass/Fail，超阈值则告警 |
| 特征名对齐 | SHAP 计算使用的特征名与 config.json 中的 feature_list 一致 | Pass/Fail |
| 数据集 | SHAP 在测试集上计算，非训练集 | Pass/Fail |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| SHAP 分析脚本（每个实验一个） | `lab/scripts/exp_{FE_ID}_{MODEL_ID}/shap_analysis.py` | lab |

## 闸门（确认后进入下一 Workflow）

进入 `workflows/03-uncertainty-visualization.md` 前，必须确认：

- [ ] 每个实验组的 shap_analysis.py 已生成，放在正确的代码包目录中
- [ ] SHAP explainer 选择逻辑正确（参考 Step 1 表格），支持自动匹配模型类型
- [ ] Summary plot 生成代码已包含，将标注 Top-3 最强特征及其影响方向
- [ ] Waterfall plot 生成代码已包含，至少 4 个典型样本（最高/最低/最大误差/边界）
- [ ] Dependence plot 生成代码已包含，覆盖 Top-5 特征
- [ ] 排列重要性计算代码已包含（n_repeats=10, random_state=42）
- [ ] SHAP vs Permutation 对比逻辑已实现，排名差异 > 3 位的特征标注"需调查"
- [ ] 防错检查逻辑已嵌入（explainer 匹配、背景样本数、SHAP 值求和验证、特征名对齐）
- [ ] 每个 shap_analysis.py 支持 CLI 参数：`--model-path`、`--pipeline-path`、`--config`、`--output-dir`、`--n-samples`
- [ ] 确认记录已填写
- [ ] 确认：未执行任何 SHAP 分析代码、未产出任何分析结果
