#!/usr/bin/env python3
"""
评估脚本: exp_l{LAYER}_{FE}_{MODEL}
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
  python evaluate.py --model-path lab/experiments/exp_l{LAYER}_{FE}_{MODEL}/best_model.pkl \\
                     --pipeline-path lab/experiments/exp_l{LAYER}_{FE}_{MODEL}/feature_pipeline.pkl \\
                     --config lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json \\
                     --output-dir lab/experiments/exp_l{LAYER}_{FE}_{MODEL}/eval/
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


def validate_eval_config(config: Dict) -> None:
    """
    验证评估 config 包含所有必需字段。
    """
    REQUIRED_KEYS = {
        "experiment_id": "实验 ID",
        "model_name": "模型名称",
        "task_type": "任务类型",
        "target_column": "目标列名",
    }
    missing = [f"{k}({desc})" for k, desc in REQUIRED_KEYS.items() if k not in config]
    if missing:
        raise ValueError(f"评估 config.json 缺少必需字段: {', '.join(missing)}")


def load_model(model_path: str, config: Dict = None):
    """
    加载训练好的模型（支持 .pkl 和 .pth）。

    对于 .pkl（传统 ML）：直接反序列化返回模型对象。
    对于 .pth（DL）：从同目录 model_arch.py 导入模型类，重建模型后加载权重。

    model_arch.py 由 Phase 6 代码生成时与 train.py 一同生成，
    包含 nn.Module 类定义和 build_{model}_model() 工厂函数。
    """
    import joblib
    if model_path.endswith(".pkl"):
        model = joblib.load(model_path)
        logger.info(f"ML 模型已加载 (.pkl): {type(model).__name__}")
        return model

    elif model_path.endswith(".pth"):
        import torch

        checkpoint = torch.load(model_path, map_location="cpu")

        # 从同目录的 model_arch.py 导入模型构建函数
        script_dir = os.path.dirname(os.path.abspath(__file__))
        model_arch_path = os.path.join(script_dir, "model_arch.py")

        if not os.path.exists(model_arch_path):
            raise FileNotFoundError(
                f"DL 模型评估需要 model_arch.py（与 evaluate.py 同目录），"
                f"但未找到: {model_arch_path}。"
                f"请确认 Phase 6 代码生成时已为 DL 模型生成 model_arch.py。"
            )

        # 动态导入 model_arch 模块
        import importlib.util
        spec = importlib.util.spec_from_file_location("model_arch", model_arch_path)
        model_arch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(model_arch)

        # 查找 build 函数（约定：build_{model_name}_model 或 get_model_builder）
        model_name = (config or {}).get("model_name", "").lower()
        builder = None

        # 优先查找 get_model_builder() 通用接口
        if hasattr(model_arch, "get_model_builder"):
            builder = model_arch.get_model_builder()
        else:
            # 按模型名匹配 build_xxx_model 函数
            for attr_name in dir(model_arch):
                if attr_name.startswith("build_") and attr_name.endswith("_model"):
                    builder = getattr(model_arch, attr_name)
                    break

        if builder is None:
            raise RuntimeError(
                f"model_arch.py 中未找到模型构建函数。"
                f"需要 get_model_builder() 或 build_{{model}}_model() 函数。"
            )

        # 从 checkpoint 读取架构参数并构建模型
        arch_params = checkpoint.get("arch_params", {})
        input_dim = arch_params.get("input_dim", config.get("n_features", 12) if config else 12)
        output_dim = arch_params.get("output_dim", 1)

        model = builder(input_dim=input_dim, output_dim=output_dim, **arch_params)
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()

        logger.info(f"DL 模型已加载 (.pth): {type(model).__name__}, 参数量: {sum(p.numel() for p in model.parameters()):,}")
        return model

    else:
        # fallback：尝试 joblib 加载
        model = joblib.load(model_path)
        logger.info(f"模型已加载 (fallback): {type(model).__name__}")
        return model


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
    validate_eval_config(config)  # ← 验证必需字段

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

    model = load_model(model_path, config)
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

    # === 5.5 数据校验 ===
    if len(raw_test) == 0:
        raise ValueError("测试数据集为空。请检查数据文件路径。")
    if target_col not in raw_test.columns:
        raise ValueError(f"目标列 '{target_col}' 不在测试数据中。可用列: {list(raw_test.columns[:10])}...")

    # === 6. 特征变换 ===
    X_test = pipeline.transform(raw_test)
    logger.info(f"特征变换完成: test={X_test.shape[0]}×{X_test.shape[1]}")

    # === 7. 预测 ===
    is_dl_model = hasattr(model, "parameters") and not hasattr(model, "fit")  # PyTorch 模型检测

    if is_dl_model:
        # DL 模型：通过 PyTorch forward pass 预测
        import torch
        model.eval()
        with torch.no_grad():
            X_tensor = torch.FloatTensor(X_test.values if hasattr(X_test, 'values') else X_test)
            output = model(X_tensor)
            if output.dim() > 1 and output.shape[-1] > 1:
                # 多输出（分类或多步回归）
                if task_type and "classification" in task_type:
                    y_proba_all = torch.softmax(output, dim=-1).numpy()
                    y_pred = np.argmax(y_proba_all, axis=-1)
                    y_proba = y_proba_all[:, 1] if y_proba_all.shape[-1] == 2 else y_proba_all
                else:
                    y_pred = output.numpy().flatten() if output.shape[-1] == 1 else output.numpy()
                    y_proba = None
            else:
                # 单输出（回归或二分类 logits）
                y_pred = output.numpy().flatten()
                if task_type and "classification" in task_type:
                    y_proba = 1 / (1 + np.exp(-y_pred))  # sigmoid
                    y_pred = (y_proba > 0.5).astype(int)
                else:
                    y_proba = None
    elif hasattr(model, "predict_proba"):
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

    # === 10. 保存结果（统一 Schema，与 train.py 的 metrics.json 结构对齐）===
    eval_results = {
        # --- 实验标识（与 train.py 一致）---
        "experiment_id": exp_name,
        "layer_id": config.get("layer_id", 1),
        "model_name": config["model_name"],
        "fe_strategy": config.get("fe_strategy", ""),
        "task_type": task_type,
        "seed": config.get("seed", 42),

        # --- 可复现性（与 train.py 一致）---
        "data_sha256": config.get("data_sha256", {}),
        "code_sha256": config.get("code_sha256", {}),

        # --- 指标（在 train.py 基础上追加 test 指标）---
        "train_metrics": config.get("train_metrics", {}),  # 从 config 中获取（如有）
        "val_metrics": config.get("val_metrics", {}),      # 从 config 中获取（如有）
        "test_metrics": metrics,                            # 本次评估填入

        # --- 基线对比（evaluate.py 独有）---
        "baseline_comparison": comparison,

        # --- 评估信息（evaluate.py 独有）---
        "evaluated_at": datetime.now().isoformat(),
        "n_test_samples": len(y_test),
        "n_features": X_test.shape[1],

        # --- 产物路径（统一列出）---
        "artifact_paths": {
            "test_metrics_json": os.path.join(save_dir, "test_metrics.json"),
            "evaluate_log": os.path.join(save_dir, "evaluate.log"),
            "shap_plots": os.path.join(save_dir, "shap"),
            "uncertainty_report": os.path.join(save_dir, "uncertainty"),
        },
    }

    output_path = os.path.join(save_dir, "test_metrics.json")
    with open(output_path, "w") as f:
        json.dump(eval_results, f, indent=2, ensure_ascii=False, default=str)

    logger.info(f"评估结果已保存: {output_path}")

    # === 返回标准化产物字典（供 evaluate_runner.py 使用）===
    return {
        "test_metrics_json": output_path,
        "shap_plots": eval_results["artifact_paths"]["shap_plots"],
        "uncertainty_report": eval_results["artifact_paths"]["uncertainty_report"],
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=f"评估脚本: exp_{os.path.basename(os.path.dirname(os.path.abspath(__file__)))}")
    parser.add_argument("--model-path", type=str, default=None, help="模型文件路径")
    parser.add_argument("--pipeline-path", type=str, default=None, help="特征 pipeline 路径")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.model_path, args.pipeline_path, args.config, args.output_dir)
