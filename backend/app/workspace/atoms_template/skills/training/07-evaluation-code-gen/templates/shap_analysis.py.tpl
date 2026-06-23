#!/usr/bin/env python3
"""
SHAP 可解释性分析脚本: exp_{FE_ID}_{MODEL_ID}
==========================================
模型: {MODEL_NAME}
Explainer 类型: {EXPLAINER_TYPE}（自动匹配）

依据:
  - model_selection_report.md: {MODEL_REF}

用法:
  python shap_analysis.py --model-path lab/experiments/exp_{FE_ID}_{MODEL_ID}/best_model.pkl \\
                          --pipeline-path lab/experiments/exp_{FE_ID}_{MODEL_ID}/feature_pipeline.pkl \\
                          --config lab/scripts/exp_{FE_ID}_{MODEL_ID}/config.json \\
                          --output-dir lab/experiments/exp_{FE_ID}_{MODEL_ID}/eval/
"""

import os
import sys
import json
import logging
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from typing import Any, Dict

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def setup_logging(log_dir: str) -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "shap_analysis.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)


def get_explainer(model: Any, X_background: pd.DataFrame) -> Any:
    """
    根据模型类型自动选择正确的 SHAP explainer。

    选择优先级:
    1. 树模型 → TreeExplainer（精确且快）
    2. 线性模型 → LinearExplainer（精确且快）
    3. DL 模型 → DeepExplainer（利用梯度加速）
    4. fallback → KernelExplainer（通用但慢，限制背景样本 ≤ 100）
    """
    import shap

    model_type = type(model).__name__.lower()
    model_module = str(type(model).__module__)
    is_sklearn = "sklearn" in model_module
    is_xgboost = "xgboost" in model_module
    is_lightgbm = "lightgbm" in model_module
    is_catboost = "catboost" in model_module
    is_tree = is_xgboost or is_lightgbm or is_catboost or (
        is_sklearn and any(t in model_type for t in [
            "randomforest", "gradientboosting", "extratrees",
            "histgradientboosting", "bagging"
        ])
    )
    is_linear = is_sklearn and any(t in model_type for t in [
        "logistic", "ridge", "lasso", "elasticnet", "linear"
    ])
    is_pytorch = "torch" in model_module
    is_tensorflow = "tensorflow" in model_module or "keras" in model_module
    is_dl = is_pytorch or is_tensorflow

    if is_tree:
        logger.info("SHAP Explainer: TreeExplainer（树模型）")
        return shap.TreeExplainer(model)
    elif is_linear:
        logger.info("SHAP Explainer: LinearExplainer（线性模型）")
        return shap.LinearExplainer(model, X_background)
    elif is_dl:
        # DL 模型优先 DeepExplainer
        try:
            # 限制背景样本到 100-500
            if len(X_background) > 500:
                X_bg_sample = X_background.sample(500, random_state=42)
            else:
                X_bg_sample = X_background
            logger.info("SHAP Explainer: DeepExplainer（深度学习）")
            return shap.DeepExplainer(model, X_bg_sample.values)
        except Exception as e:
            logger.warning(f"DeepExplainer 失败，回退到 KernelExplainer: {e}")
            # KernelExplainer 限制背景样本到 100
            X_bg_small = X_background.sample(min(100, len(X_background)), random_state=42)
            logger.info("SHAP Explainer: KernelExplainer（fallback）")
            return shap.KernelExplainer(model.predict, X_bg_small)
    else:
        # fallback: KernelExplainer
        X_bg_small = X_background.sample(min(100, len(X_background)), random_state=42)
        logger.info("SHAP Explainer: KernelExplainer（fallback，模型类型未识别）")
        return shap.KernelExplainer(model.predict, X_bg_small)


def compute_shap_values(explainer: Any, X: pd.DataFrame) -> np.ndarray:
    """计算 SHAP 值。"""
    import shap
    shap_values = explainer.shap_values(X)
    # TreeExplainer 可能返回 list（多类），取第一个或求和
    if isinstance(shap_values, list):
        shap_values = np.sum(shap_values, axis=0) if len(shap_values) > 1 else shap_values[0]
    return shap_values


def validate_shap_sum(shap_values: np.ndarray, X: pd.DataFrame, predictions: np.ndarray,
                      base_value: float, tolerance: float = 0.01) -> bool:
    """验证 SHAP 值求和: sum(SHAP) ≈ prediction - base_value"""
    shap_sum = base_value + shap_values.sum(axis=1)
    diff = np.mean(np.abs(shap_sum - predictions))
    passed = diff < tolerance
    logger.info(f"SHAP 值求和验证: mean_diff={diff:.6f}, tolerance={tolerance}, {'PASS' if passed else 'FAIL'}")
    return passed


def generate_summary_plot(shap_values: np.ndarray, X: pd.DataFrame, save_path: str, top_n: int = 3):
    """生成 SHAP Summary Plot（蜂群图）。"""
    import shap
    mean_abs_shap = np.abs(shap_values).mean(axis=0)
    top_indices = np.argsort(mean_abs_shap)[-top_n:][::-1]
    top_features = [X.columns[i] for i in top_indices]

    plt.figure(figsize=(12, max(8, len(X.columns) * 0.4)))
    shap.summary_plot(shap_values, X, show=False, plot_type="dot")
    plt.title(f"SHAP Summary — Top-{top_n}: {', '.join(top_features)}")
    plt.tight_layout()
    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close()
    logger.info(f"Summary plot saved: {save_path}")


def generate_waterfall_plots(shap_values: np.ndarray, X: pd.DataFrame, y_pred: np.ndarray,
                              y_true: np.ndarray = None, base_value: float = 0,
                              save_dir: str = ".", n_samples: int = 4):
    """为典型样本生成 Waterfall 图。"""
    import shap
    n = len(y_pred)
    selected = []
    selected.append(int(np.argmax(y_pred)))
    selected.append(int(np.argmin(y_pred)))
    if y_true is not None:
        selected.append(int(np.argmax(np.abs(y_true - y_pred))))
    selected.append(int(np.argmin(np.abs(y_pred - np.mean(y_pred)))))
    selected = list(dict.fromkeys(selected))[:n_samples]

    for idx in selected:
        explanation = shap.Explanation(
            values=shap_values[idx],
            base_values=base_value,
            data=X.iloc[idx].values,
            feature_names=X.columns.tolist(),
        )
        save_path = os.path.join(save_dir, f"shap_waterfall_sample_{idx}.png")
        plt.figure(figsize=(12, 6))
        shap.plots.waterfall(explanation, show=False, max_display=15)
        actual_str = f", actual={y_true[idx]:.4f}" if y_true is not None else ""
        plt.title(f"Sample #{idx}: pred={y_pred[idx]:.4f}{actual_str}")
        plt.tight_layout()
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.close()
        logger.info(f"Waterfall plot saved: {save_path}")


def generate_dependence_plots(shap_values: np.ndarray, X: pd.DataFrame, save_dir: str = ".", top_n: int = 5):
    """为 Top-N 特征生成 SHAP Dependence Plot。"""
    import shap
    mean_abs_shap = np.abs(shap_values).mean(axis=0)
    top_indices = np.argsort(mean_abs_shap)[-top_n:][::-1]
    for idx in top_indices:
        feature_name = X.columns[idx]
        save_path = os.path.join(save_dir, f"shap_dependence_{feature_name}.png")
        plt.figure(figsize=(8, 6))
        shap.dependence_plot(idx, shap_values, X, show=False)
        plt.title(f"SHAP Dependence: {feature_name}")
        plt.tight_layout()
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        plt.close()
        logger.info(f"Dependence plot saved: {save_path}")


def compute_permutation_importance(model, X: pd.DataFrame, y: pd.Series, n_repeats: int = 10) -> pd.DataFrame:
    """计算排列重要性（与 SHAP 交叉验证）。"""
    from sklearn.inspection import permutation_importance
    result = permutation_importance(model, X, y, n_repeats=n_repeats, random_state=42, n_jobs=-1)
    return pd.DataFrame({
        "feature": X.columns,
        "mean_importance": result.importances_mean,
        "std_importance": result.importances_std,
    }).sort_values("mean_importance", ascending=False)


def run(model_path: str = None, pipeline_path: str = None, config_path: str = None,
        output_dir: str = None, n_samples: int = 100) -> Dict[str, Any]:
    """
    主 SHAP 分析入口。
    """
    import joblib
    import shap

    config_path = config_path or CONFIG_PATH
    with open(config_path) as f:
        config = json.load(f)

    exp_name = config["experiment_id"]
    save_dir = output_dir or os.path.join(os.path.dirname(__file__), "eval")
    fig_dir = os.path.join(save_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)

    global logger
    logger = setup_logging(save_dir)
    logger.info(f"=== SHAP 分析: {exp_name} ===")

    # 加载模型、pipeline、数据
    model_path = model_path or os.path.join(os.path.dirname(__file__), "output", "best_model.pkl")
    pipeline_path = pipeline_path or os.path.join(os.path.dirname(__file__), "output", "feature_pipeline.pkl")
    model = joblib.load(model_path)
    pipeline = joblib.load(pipeline_path)

    raw_dir = config.get("raw_data_dir", "input/raw")
    raw_test = pd.read_csv(os.path.join(raw_dir, config.get("test_file", "test.csv")))
    target_col = config["target_column"]
    y_test = raw_test.pop(target_col)

    X_test = pipeline.transform(raw_test)
    sample = X_test.head(n_samples) if len(X_test) > n_samples else X_test
    y_sample = y_test.head(n_samples) if len(y_test) > n_samples else y_test

    # 选择 explainer
    explainer = get_explainer(model, sample)
    shap_values = compute_shap_values(explainer, sample)
    base_value = explainer.expected_value if hasattr(explainer, "expected_value") else 0

    # SHAP 值求和验证
    y_pred_sample = model.predict(sample)
    validate_shap_sum(shap_values, sample, y_pred_sample, base_value)

    # 生成图表
    generate_summary_plot(shap_values, sample, os.path.join(fig_dir, "shap_summary.png"))
    generate_waterfall_plots(shap_values, sample, y_pred_sample, y_sample, base_value, fig_dir)
    generate_dependence_plots(shap_values, sample, fig_dir)

    # 排列重要性
    perm_imp = compute_permutation_importance(model, sample, y_sample)
    perm_imp.to_csv(os.path.join(fig_dir, "permutation_importance.csv"), index=False)
    logger.info("Permutation importance saved")

    # Top-10 特征重要性
    top_features = pd.DataFrame(
        {"feature": X_test.columns, "mean_abs_shap": np.abs(shap_values).mean(axis=0)}
    ).sort_values("mean_abs_shap", ascending=False).head(10)
    top_features.to_csv(os.path.join(fig_dir, "top10_features_shap.csv"), index=False)
    logger.info("Top-10 features saved")

    logger.info("SHAP analysis complete.")
    return {"top_features": top_features.to_dict("records")}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=f"SHAP 分析: {os.path.basename(os.path.dirname(os.path.abspath(__file__)))}")
    parser.add_argument("--model-path", type=str, default=None, help="模型文件路径")
    parser.add_argument("--pipeline-path", type=str, default=None, help="特征 pipeline 路径")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    parser.add_argument("--n-samples", type=int, default=100, help="SHAP 计算样本数")
    args = parser.parse_args()
    run(args.model_path, args.pipeline_path, args.config, args.output_dir, args.n_samples)
