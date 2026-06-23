#!/usr/bin/env python3
"""
基线评估脚本（全局共享）
==========================================
为每个任务类型生成简单基线模型并评估。
与当前模型使用相同的 train/val/test 切分和评估指标。

用法:
  python baseline_eval.py --config lab/scripts/exp_{FE_ID}_{MODEL_ID}/config.json \\
                          --output-dir lab/experiments/exp_{FE_ID}_{MODEL_ID}/eval/
"""

import os
import sys
import json
import logging
import numpy as np
import pandas as pd
from typing import Dict, Any

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def setup_logging(log_dir: str) -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "baseline_eval.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score, median_absolute_error
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    mae = mean_absolute_error(y_true, y_pred)
    r2 = r2_score(y_true, y_pred)
    n = len(y_true)
    adj_r2 = 1 - (1 - r2) * (n - 1) / (n - 2) if n > 2 else r2
    return {"rmse": float(rmse), "mae": float(mae), "r2": float(r2), "adjusted_r2": float(adj_r2), "medae": float(median_absolute_error(y_true, y_pred))}


def compute_classification_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_proba: np.ndarray = None) -> Dict[str, float]:
    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
    is_binary = len(np.unique(y_true)) == 2
    metrics = {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "f1_macro": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "precision_macro": float(precision_score(y_true, y_pred, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y_true, y_pred, average="macro", zero_division=0)),
    }
    if is_binary and y_proba is not None:
        pos_proba = y_proba[:, 1] if y_proba.ndim == 2 else y_proba
        metrics["auc_roc"] = float(roc_auc_score(y_true, pos_proba))
    return metrics


def train_baseline_regression(X_train, y_train, X_test, y_test) -> Dict[str, Dict[str, float]]:
    """回归基线：DummyRegressor(median) + DummyRegressor(mean) + Ridge(alpha=1.0)"""
    from sklearn.dummy import DummyRegressor
    from sklearn.linear_model import Ridge
    results = {}
    for name, model in [
        ("dummy_median", DummyRegressor(strategy="median")),
        ("dummy_mean", DummyRegressor(strategy="mean")),
        ("ridge", Ridge(alpha=1.0)),
    ]:
        model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        results[name] = compute_regression_metrics(y_test, y_pred)
    return results


def train_baseline_classification(X_train, y_train, X_test, y_test) -> Dict[str, Dict[str, float]]:
    """分类基线：DummyClassifier(most_frequent) + DummyClassifier(stratified) + LogisticRegression"""
    from sklearn.dummy import DummyClassifier
    from sklearn.linear_model import LogisticRegression
    results = {}
    for name, model in [
        ("dummy_frequent", DummyClassifier(strategy="most_frequent")),
        ("dummy_stratified", DummyClassifier(strategy="stratified")),
        ("logistic", LogisticRegression(max_iter=1000)),
    ]:
        model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test) if hasattr(model, "predict_proba") else None
        results[name] = compute_classification_metrics(y_test, y_pred, y_proba)
    return results


def run(config_path: str = None, output_dir: str = None) -> Dict[str, Any]:
    """主基线评估入口。"""
    import joblib

    config_path = config_path or CONFIG_PATH
    with open(config_path) as f:
        config = json.load(f)

    save_dir = output_dir or os.path.join(os.path.dirname(__file__), "eval")
    os.makedirs(save_dir, exist_ok=True)
    logger = setup_logging(save_dir)

    task_type = config.get("task_type", "binary_classification")
    target_col = config["target_column"]
    raw_dir = config.get("raw_data_dir", "input/raw")

    # 加载原始数据
    raw_train = pd.read_csv(os.path.join(raw_dir, config.get("train_file", "train.csv")))
    raw_test = pd.read_csv(os.path.join(raw_dir, config.get("test_file", "test.csv")))
    y_train = raw_train.pop(target_col)
    y_test = raw_test.pop(target_col)

    # 加载特征 pipeline 执行变换
    pipeline_path = os.path.join(os.path.dirname(__file__), "output", "feature_pipeline.pkl")
    if os.path.exists(pipeline_path):
        pipeline = joblib.load(pipeline_path)
        X_train = pipeline.transform(raw_train)
        X_test = pipeline.transform(raw_test)
    else:
        # 无 pipeline 时使用原始数值特征
        X_train = raw_train.select_dtypes(include=[np.number])
        X_test = raw_test.select_dtypes(include=[np.number])

    logger.info(f"基线评估: {config['experiment_id']}, 任务类型: {task_type}")

    # 根据任务类型执行对应基线
    if "classification" in task_type:
        results = train_baseline_classification(X_train, y_train, X_test, y_test)
    else:
        results = train_baseline_regression(X_train, y_train, X_test, y_test)

    # 保存结果
    output_path = os.path.join(save_dir, "baseline_metrics.json")
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)

    logger.info(f"基线评估完成: {list(results.keys())}")
    logger.info(f"结果已保存: {output_path}")
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="基线评估脚本")
    parser.add_argument("--config", type=str, default=None, help="实验配置 JSON 路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.config, args.output_dir)
