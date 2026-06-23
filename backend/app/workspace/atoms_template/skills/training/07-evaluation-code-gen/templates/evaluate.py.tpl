#!/usr/bin/env python3
"""
评估脚本: exp_{FE_ID}_{MODEL_ID}
==========================================
FE 策略: {FE_DESCRIPTION}
模型: {MODEL_NAME}
角色: {ROLE}（基线/主力/探索）
任务类型: {TASK_TYPE}

依据:
  - experiment_plan.json: {EXPERIMENT_REF}
  - fe_report.md: {FE_REF}
  - model_selection_report.md: {MODEL_REF}

用法:
  python evaluate.py --model-path lab/experiments/exp_{FE_ID}_{MODEL_ID}/best_model.pkl \\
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
from typing import Dict, Any, Optional
from datetime import datetime

# === 配置 ===
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def setup_logging(log_dir: str) -> logging.Logger:
    """设置日志"""
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "evaluate.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)


def load_config(config_path: str) -> Dict:
    """加载实验配置"""
    with open(config_path, "r") as f:
        return json.load(f)


def load_model(model_path: str):
    """加载训练好的模型（支持 .pkl 和 .pth）"""
    import joblib
    if model_path.endswith(".pkl"):
        return joblib.load(model_path)
    elif model_path.endswith(".pth"):
        import torch
        checkpoint = torch.load(model_path, map_location="cpu")
        return checkpoint  # 返回 checkpoint dict
    else:
        return joblib.load(model_path)


def load_pipeline(pipeline_path: str):
    """加载特征 pipeline"""
    import joblib
    return joblib.load(pipeline_path)


# ============================================================================
# 指标计算函数（覆盖全任务类型）
# ============================================================================

def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> Dict[str, float]:
    """计算回归指标：RMSE, MAE, R², MAPE/sMAPE, MedAE, Adjusted R²"""
    from sklearn.metrics import (
        mean_squared_error, mean_absolute_error, r2_score,
        mean_absolute_percentage_error, median_absolute_error,
        explained_variance_score, max_error
    )
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    mae = mean_absolute_error(y_true, y_pred)
    r2 = r2_score(y_true, y_pred)

    # MAPE 防错
    if np.min(np.abs(y_true)) < 1e-6:
        smape = 2 * np.mean(np.abs(y_true - y_pred) / (np.abs(y_true) + np.abs(y_pred) + 1e-8)) * 100
        mape = smape
    else:
        mape = mean_absolute_percentage_error(y_true, y_pred) * 100

    n = len(y_true)
    adj_r2 = 1 - (1 - r2) * (n - 1) / (n - 2) if n > 2 else r2

    return {
        "rmse": float(rmse),
        "mae": float(mae),
        "r2": float(r2),
        "mape": float(mape),
        "medae": float(median_absolute_error(y_true, y_pred)),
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
    """计算二分类指标：AUC-ROC, F1, Precision, Recall, Accuracy, PR-AUC"""
    from sklearn.metrics import (
        accuracy_score, precision_score, recall_score, f1_score,
        roc_auc_score, average_precision_score, matthews_corrcoef,
        confusion_matrix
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
    }
    if y_proba is not None:
        pos_proba = y_proba[:, 1] if y_proba.ndim == 2 else y_proba
        metrics["auc_roc"] = float(roc_auc_score(y_true, pos_proba))
        metrics["auc_pr"] = float(average_precision_score(y_true, pos_proba))
    metrics["confusion_matrix"] = confusion_matrix(y_true, y_pred).tolist()
    return metrics


def compute_baseline_comparison(
    current_metrics: Dict[str, float],
    baseline_metrics: Dict[str, float],
) -> Dict[str, Dict[str, float]]:
    """计算当前模型与基线的对比。"""
    lower_is_better = {"rmse", "mae", "mape", "smape", "mase", "medae", "max_error"}
    comparison = {}
    for key in current_metrics:
        if key not in baseline_metrics or baseline_metrics[key] == 0:
            if key in baseline_metrics:
                comparison[key] = {
                    "baseline": round(baseline_metrics[key], 6),
                    "current": round(current_metrics[key], 6),
                    "absolute_improvement": round(current_metrics[key] - baseline_metrics[key], 6),
                    "improvement_type": "absolute",
                }
            continue
        baseline_val = baseline_metrics[key]
        current_val = current_metrics[key]
        if key in lower_is_better:
            reduction = (baseline_val - current_val) / abs(baseline_val) * 100
            comparison[key] = {
                "baseline": round(baseline_val, 6),
                "current": round(current_val, 6),
                "reduction_rate_pct": round(reduction, 2),
                "improvement_type": "relative",
                "interpretation": "better" if reduction > 0 else "worse",
            }
        else:
            improvement = (current_val - baseline_val) / abs(baseline_val) * 100
            comparison[key] = {
                "baseline": round(baseline_val, 6),
                "current": round(current_val, 6),
                "improvement_pct": round(improvement, 2),
                "improvement_type": "relative",
                "interpretation": "better" if improvement > 0 else "worse",
            }
    return comparison


def validate_interface(config: Dict, logger: logging.Logger) -> bool:
    """验证评估脚本与训练脚本的接口兼容性。"""
    errors = []
    model_path = config.get("model_path", os.path.join(os.path.dirname(__file__), "output", "best_model.pkl"))
    if not os.path.exists(model_path):
        errors.append(f"模型文件不存在: {model_path}")
    pipeline_path = config.get("pipeline_path", os.path.join(os.path.dirname(__file__), "output", "feature_pipeline.pkl"))
    if not os.path.exists(pipeline_path):
        errors.append(f"特征 Pipeline 文件不存在: {pipeline_path}")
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


def run(
    model_path: str = None,
    pipeline_path: str = None,
    config_path: str = None,
    output_dir: str = None,
    baseline_metrics: Dict[str, float] = None,
) -> Dict[str, Any]:
    """
    主评估入口。

    参数：
        model_path: 模型文件路径
        pipeline_path: 特征 pipeline 路径
        config_path: 配置文件路径
        output_dir: 输出目录
        baseline_metrics: 基线模型指标（可选）

    返回：
        评估结果字典
    """
    # === 1. 加载配置 ===
    config = load_config(config_path or CONFIG_PATH)

    # === 2. 设置输出目录 ===
    exp_name = config["experiment_id"]
    save_dir = output_dir or os.path.join(os.path.dirname(__file__), "eval")
    os.makedirs(save_dir, exist_ok=True)

    logger = setup_logging(save_dir)
    logger.info(f"=== 开始评估 {exp_name} ===")
    logger.info(f"模型: {config['model_name']}")
    logger.info(f"任务类型: {config['task_type']}")

    # === 3. 接口验证 ===
    if not validate_interface(config, logger):
        raise RuntimeError("接口兼容性检查失败，无法继续评估")

    # === 4. 加载模型和 pipeline ===
    model_path = model_path or config.get("model_path", os.path.join(os.path.dirname(__file__), "output", "best_model.pkl"))
    pipeline_path = pipeline_path or config.get("pipeline_path", os.path.join(os.path.dirname(__file__), "output", "feature_pipeline.pkl"))

    model = load_model(model_path)
    logger.info(f"模型已加载: {model_path}")

    pipeline = load_pipeline(pipeline_path)
    logger.info(f"特征 Pipeline 已加载: {pipeline_path}")

    # === 5. 加载原始测试数据 ===
    raw_dir = config.get("raw_data_dir", "input/raw")
    test_file = config.get("test_file", "test.csv")
    target_col = config["target_column"]

    raw_test = pd.read_csv(os.path.join(raw_dir, test_file))
    y_test = raw_test.pop(target_col)
    logger.info(f"测试数据加载完成: test={len(raw_test)}")

    # === 6. 特征变换 ===
    X_test = pipeline.transform(raw_test)
    logger.info(f"特征变换完成: test={X_test.shape[0]}×{X_test.shape[1]}")

    # === 7. 预测 ===
    if hasattr(model, "predict_proba"):
        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test)
    else:
        y_pred = model.predict(X_test)
        y_proba = None

    # === 8. 计算指标 ===
    task_type = config.get("task_type", "binary_classification")

    if "classification" in task_type:
        is_binary = len(np.unique(y_test)) == 2
        metrics = compute_binary_classification_metrics(y_test, y_pred, y_proba) if is_binary else compute_binary_classification_metrics(y_test, y_pred, y_proba)
    else:
        metrics = compute_regression_metrics(y_test, y_pred)

    logger.info(f"测试集评估完成: {metrics}")

    # === 9. 基线对比 ===
    comparison = {}
    if baseline_metrics:
        comparison = compute_baseline_comparison(metrics, baseline_metrics)
        logger.info(f"基线对比完成: {comparison}")

    # === 10. 保存结果 ===
    eval_results = {
        "experiment_id": exp_name,
        "model_name": config["model_name"],
        "fe_strategy": config.get("fe_strategy", ""),
        "task_type": task_type,
        "test_metrics": metrics,
        "baseline_comparison": comparison,
        "evaluated_at": datetime.now().isoformat(),
        "n_test_samples": len(y_test),
        "n_features": X_test.shape[1],
    }

    output_path = os.path.join(save_dir, "test_metrics.json")
    with open(output_path, "w") as f:
        json.dump(eval_results, f, indent=2, default=str)

    logger.info(f"评估结果已保存: {output_path}")
    return eval_results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=f"评估脚本: exp_{os.path.basename(os.path.dirname(os.path.abspath(__file__)))}")
    parser.add_argument("--model-path", type=str, default=None, help="模型文件路径")
    parser.add_argument("--pipeline-path", type=str, default=None, help="特征 pipeline 路径")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.model_path, args.pipeline_path, args.config, args.output_dir)
