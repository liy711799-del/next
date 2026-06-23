#!/usr/bin/env python3
"""
不确定性量化分析脚本: exp_l{LAYER}_{FE_ID}_{MODEL_ID}
==========================================
任务类型: {TASK_TYPE}
方法: Bootstrap CI + 预测区间(回归) / 概率校准(分类)

依据:
  - experiment_plan.json: {EXPERIMENT_REF}

用法:
  python uncertainty_analysis.py --model-path lab/experiments/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/best_model.pkl \\
                                 --pipeline-path lab/experiments/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/feature_pipeline.pkl \\
                                 --config lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/config.json \\
                                 --output-dir lab/experiments/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/eval/
"""

import os
import sys
import json
import logging
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def setup_logging(log_dir: str) -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "uncertainty_analysis.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)


# ============================================================================
# 回归不确定性
# ============================================================================

def compute_bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    n_resamples: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> Dict[str, Dict[str, float]]:
    """Bootstrap 置信区间估计。"""
    rng = np.random.RandomState(seed)
    n = len(y_true)
    bootstrap_metrics = {"rmse": [], "mae": [], "r2": []}

    for _ in range(n_resamples):
        indices = rng.randint(0, n, size=n)
        yt, yp = y_true[indices], y_pred[indices]
        bootstrap_metrics["rmse"].append(float(np.sqrt(np.mean((yt - yp) ** 2))))
        bootstrap_metrics["mae"].append(float(np.mean(np.abs(yt - yp))))
        ss_res = np.sum((yt - yp) ** 2)
        ss_tot = np.sum((yt - np.mean(yt)) ** 2)
        bootstrap_metrics["r2"].append(float(1 - ss_res / ss_tot) if ss_tot > 0 else 0.0)

    alpha = (1 - confidence) / 2
    results = {}
    for metric, values in bootstrap_metrics.items():
        values = np.array(values)
        results[metric] = {
            "point": round(float(np.mean(values)), 6),
            "ci_lower": round(float(np.percentile(values, alpha * 100)), 6),
            "ci_upper": round(float(np.percentile(values, (1 - alpha) * 100)), 6),
            "ci_width": round(float(np.percentile(values, (1 - alpha) * 100) - np.percentile(values, alpha * 100)), 6),
            "ci_level": confidence,
            "n_resamples": n_resamples,
        }
    return results


def compute_prediction_interval_residual(
    y_val: np.ndarray, y_val_pred: np.ndarray, y_test_pred: np.ndarray,
    coverage: float = 0.90,
) -> Dict[str, Any]:
    """基于残差法计算预测区间。"""
    residuals = y_val - y_val_pred
    is_normal = True

    if len(residuals) > 100:
        from scipy.stats import shapiro
        sample = np.random.choice(residuals, min(5000, len(residuals)), replace=False)
        stat, p_value = shapiro(sample)
        is_normal = p_value > 0.05

    if is_normal:
        sigma = np.std(residuals)
        z = 1.645 if coverage == 0.90 else 1.96
        lower = y_test_pred - z * sigma
        upper = y_test_pred + z * sigma
        method = "normal_residual"
    else:
        alpha = (1 - coverage) / 2
        lower_q = np.percentile(residuals, alpha * 100)
        upper_q = np.percentile(residuals, (1 - alpha) * 100)
        lower = y_test_pred + lower_q
        upper = y_test_pred + upper_q
        method = "empirical_quantile"
        sigma = None

    return {"lower": lower, "upper": upper, "method": method, "sigma": float(sigma) if sigma else None, "is_normal": is_normal}


# ============================================================================
# 分类不确定性
# ============================================================================

def compute_calibration_metrics(y_true: np.ndarray, y_proba: np.ndarray, n_bins: int = 10) -> Dict[str, float]:
    """计算概率校准指标：ECE, MCE, Brier Score。"""
    from sklearn.metrics import brier_score_loss
    bin_edges = np.linspace(0, 1, n_bins + 1)
    bin_indices = np.digitize(y_proba, bin_edges[1:-1])
    ece = 0.0
    mce = 0.0
    n = len(y_true)
    for i in range(n_bins):
        mask = bin_indices == i
        if np.sum(mask) == 0:
            continue
        bin_acc = np.mean(y_true[mask])
        bin_conf = np.mean(y_proba[mask])
        gap = np.abs(bin_acc - bin_conf)
        ece += (np.sum(mask) / n) * gap
        mce = max(mce, gap)
    return {
        "ece": round(float(ece), 6),
        "mce": round(float(mce), 6),
        "brier_score": round(float(brier_score_loss(y_true, y_proba)), 6),
        "n_bins": n_bins,
        "is_well_calibrated": float(ece) < 0.05,
    }


def compute_prediction_entropy(y_proba: np.ndarray) -> np.ndarray:
    """计算每个样本的预测熵。"""
    y_proba_safe = np.clip(y_proba, 1e-10, 1.0)
    return -np.sum(y_proba_safe * np.log(y_proba_safe), axis=1)


# ============================================================================
# 主入口
# ============================================================================

def run(model_path: str = None, pipeline_path: str = None, config_path: str = None,
        output_dir: str = None) -> Dict[str, Any]:
    """主不确定性分析入口。"""
    import joblib

    config_path = config_path or CONFIG_PATH
    with open(config_path) as f:
        config = json.load(f)

    save_dir = output_dir or os.path.join(os.path.dirname(__file__), "eval")
    os.makedirs(save_dir, exist_ok=True)

    logger = setup_logging(save_dir)
    exp_name = config["experiment_id"]
    task_type = config.get("task_type", "binary_classification")
    logger.info(f"=== 不确定性分析: {exp_name}, 任务类型: {task_type} ===")

    # 加载模型、pipeline、数据
    model_path = model_path or os.path.join(os.path.dirname(__file__), "output", "best_model.pkl")
    pipeline_path = pipeline_path or os.path.join(os.path.dirname(__file__), "output", "feature_pipeline.pkl")
    model = joblib.load(model_path)
    pipeline = joblib.load(pipeline_path)

    raw_dir = config.get("raw_data_dir", "input/raw")
    raw_test = pd.read_csv(os.path.join(raw_dir, config.get("test_file", "test.csv")))
    raw_val = pd.read_csv(os.path.join(raw_dir, config.get("val_file", "val.csv")))
    target_col = config["target_column"]
    y_test = raw_test.pop(target_col)
    y_val = raw_val.pop(target_col)

    X_test = pipeline.transform(raw_test)
    X_val = pipeline.transform(raw_val)

    # 预测
    if hasattr(model, "predict_proba"):
        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test)
        y_val_pred = model.predict(X_val)
    else:
        y_pred = model.predict(X_test)
        y_proba = None
        y_val_pred = model.predict(X_val)

    results = {"experiment_id": exp_name, "task_type": task_type}

    if "classification" in task_type and y_proba is not None:
        # 分类：概率校准 + 熵
        cal = compute_calibration_metrics(y_test, y_proba[:, 1] if y_proba.ndim == 2 else y_proba)
        results["calibration"] = cal
        logger.info(f"校准指标: ECE={cal['ece']:.4f}, Brier={cal['brier_score']:.4f}")

        entropy = compute_prediction_entropy(y_proba)
        results["entropy"] = {
            "mean": float(np.mean(entropy)),
            "std": float(np.std(entropy)),
            "max": float(np.max(entropy)),
            "top_5pct_threshold": float(np.percentile(entropy, 95)),
        }

        # 高不确定性样本
        top5_indices = np.argsort(entropy)[-5:][::-1]
        results["high_uncertainty_samples"] = [
            {"index": int(i), "entropy": float(entropy[i]), "pred": float(y_pred[i]), "actual": float(y_test[i])}
            for i in top5_indices
        ]

    else:
        # 回归：Bootstrap CI + 预测区间
        ci = compute_bootstrap_ci(y_test, y_pred)
        results["bootstrap_ci"] = ci
        logger.info(f"Bootstrap CI: {ci}")

        pi = compute_prediction_interval_residual(y_val, y_val_pred, y_pred)
        coverage = np.mean((y_test >= pi["lower"]) & (y_test <= pi["upper"]))
        results["prediction_interval"] = {"coverage": float(coverage), "method": pi["method"]}

    # 保存结果
    output_path = os.path.join(save_dir, "uncertainty_results.json")
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2, default=str)
    logger.info(f"不确定性分析完成，结果已保存: {output_path}")
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=f"不确定性分析: {os.path.basename(os.path.dirname(os.path.abspath(__file__)))}")
    parser.add_argument("--model-path", type=str, default=None, help="模型文件路径")
    parser.add_argument("--pipeline-path", type=str, default=None, help="特征 pipeline 路径")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.model_path, args.pipeline_path, args.config, args.output_dir)
