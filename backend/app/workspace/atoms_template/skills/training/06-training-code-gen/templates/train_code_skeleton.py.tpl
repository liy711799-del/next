"""
训练脚本: exp_{FE_ID}_{MODEL_ID}
==========================================
FE 策略: {FE_DESCRIPTION}
模型: {MODEL_NAME}
角色: {ROLE}（基线/主力/探索）
预期特征数: {EXPECTED_FEATURES}

依据:
  - experiment_plan.json: {EXPERIMENT_REF}
  - fe_report.md: {FE_REF}
  - model_selection_report.md: {MODEL_REF}
"""

import os
import sys
import json
import logging
import random
import numpy as np
import pandas as pd
import joblib
from datetime import datetime

# === 模型相关 import ===
{MODEL_IMPORTS}

# === 配置 ===
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

def setup_logging(log_dir):
    """设置日志"""
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "train.log")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)

def fix_random_seed(seed=42):
    """固定所有随机源"""
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.use_deterministic_algorithms(True)
    except ImportError:
        pass
    try:
        import tensorflow as tf
        tf.random.set_seed(seed)
    except ImportError:
        pass

def load_config(config_path):
    """加载实验配置"""
    with open(config_path, "r") as f:
        return json.load(f)

def fe_pipeline(raw_train, raw_val, raw_test, config):
    """
    {FE_STRATEGY} 特征工程 pipeline
    策略描述: {FE_DESCRIPTION}
    依据: fe_report.md 中的 {FE_REF}

    包含环节:
    1. 数据清洗: {CLEANING_METHOD}
    2. 编码/缩放: {ENCODING_METHOD}
    3. 特征构造: {CONSTRUCTION_METHOD}
    4. 降维: {DIM_REDUCTION_METHOD}
    5. 特征选择: {SELECTION_METHOD}
    """
    # === FE pipeline 代码内嵌（根据 fe_strategy 从 fe_eX.py 提取）===
    # {FE_PIPELINE_CODE}
    pass

def run(config_path=None, output_dir=None):
    """
    主训练入口。

    参数：
        config_path: 配置文件路径
        output_dir: 输出目录（checkpoint/metrics/log）
    """
    config = load_config(config_path or CONFIG_PATH)
    seed = config.get("seed", 42)
    fix_random_seed(seed)

    exp_name = config["experiment_id"]
    save_dir = output_dir or os.path.join(os.path.dirname(__file__), "output")
    os.makedirs(save_dir, exist_ok=True)

    logger = setup_logging(save_dir)
    logger.info(f"=== 开始实验 {exp_name} ===")
    logger.info(f"模型: {config['model_name']}")
    logger.info(f"FE 策略: {config['fe_strategy']}")
    logger.info(f"随机种子: {seed}")
    logger.info(f"数据 SHA256: {config['data_sha256']}")

    start_time = datetime.now()

    # === 1. 加载原始数据 ===
    raw_dir = config.get("raw_data_dir", "input/raw")
    raw_train = pd.read_csv(os.path.join(raw_dir, config.get("train_file", "train.csv")))
    raw_val = pd.read_csv(os.path.join(raw_dir, config.get("val_file", "val.csv")))
    raw_test = pd.read_csv(os.path.join(raw_dir, config.get("test_file", "test.csv")))

    target_col = config["target_column"]
    y_train = raw_train.pop(target_col)
    y_val = raw_val.pop(target_col)
    y_test = raw_test.pop(target_col)

    logger.info(f"原始数据加载完成: train={len(raw_train)}, val={len(raw_val)}, test={len(raw_test)}")

    # === 2. 执行特征工程 pipeline ===
    logger.info("=== 开始特征工程 ===")
    X_train, X_val, X_test, pipeline = fe_pipeline(raw_train.copy(), raw_val.copy(), raw_test.copy(), config)

    logger.info(f"特征工程完成: train={X_train.shape[0]}×{X_train.shape[1]}, "
                f"val={X_val.shape[0]}×{X_val.shape[1]}, test={X_test.shape[0]}×{X_test.shape[1]}")

    # 保存特征 pipeline
    pipeline_path = os.path.join(save_dir, "feature_pipeline.pkl")
    joblib.dump(pipeline, pipeline_path)
    logger.info(f"特征 Pipeline 已保存: {pipeline_path}")

    # === 3. 初始化模型 ===
    model_params = config["model_params"]
    model = {MODEL_INIT_CODE}
    logger.info(f"模型初始化完成: {config['model_name']}")
    logger.info(f"模型超参: {model_params}")

    # === 4. 训练 ===
    logger.info("=== 开始训练 ===")
    {TRAINING_CODE}

    train_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"训练完成，耗时: {train_time:.1f}s")

    # === 5. 验证集评估 ===
    logger.info("=== 验证集评估 ===")
    {EVALUATION_CODE}

    # === 6. 保存结果 ===
    metrics = {
        "experiment_id": exp_name,
        "model_name": config["model_name"],
        "fe_strategy": config["fe_strategy"],
        "seed": seed,
        "data_sha256": config["data_sha256"],
        "train_time_sec": train_time,
        "val_metrics": {METRICS_DICT},
        "checkpoint_path": os.path.join(save_dir, "best_model.pkl"),
    }

    with open(os.path.join(save_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    {MODEL_SAVE_CODE}

    logger.info(f"结果已保存到 {save_dir}")
    logger.info(f"验证集指标: {METRICS_DICT}")

    return model, metrics

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="训练脚本: exp_{FE_ID}_{MODEL_ID}")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.config, args.output_dir)
