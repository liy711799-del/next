"""
训练脚本: exp_l{LAYER}_{FE_ID}_{MODEL_ID}
==========================================
FE 策略: {FE_DESCRIPTION}
模型: {MODEL_NAME}
角色: {ROLE}（基线/主力/探索）
预期特征数: {EXPECTED_FEATURES}
Layer: {LAYER_ID}

依据:
  - experiment_plan.json: {EXPERIMENT_REF}
  - fe_report.md: {FE_REF}
  - model_selection_report.md: {MODEL_REF}

=============================================================
自包含规则（SELF-CONTAINMENT RULE）— 必须遵守：
1. 本脚本必须能独立运行，不 import 实验目录之外的任何本地 .py 文件
2. 允许 import 同目录（本 experiment 目录内）的其他 .py 文件
   例如：from fe_pipeline import apply_fe  ← 允许！同目录
   例如：from utils import load_config     ← 允许！同目录
3. 禁止 import 其他实验目录或上级目录的文件：
   - from fe_e1 import ...                 ← 禁止！跨目录引用
   - from architecture_code_xxx import ... ← 禁止！跨目录引用
   - sys.path.append("lab/scripts")        ← 禁止！路径 hack
   - exec(open("products/...").read())     ← 禁止！动态执行外部文件
   - open("lab/scripts/fe_e1.py")          ← 禁止！读取外部文件
4. FE pipeline 代码已完整内嵌在 fe_pipeline() 函数中（或从同目录 fe_pipeline.py 导入）
5. DL 模型类定义已完整内嵌在本文件中（如有）
6. 所有配置从同目录的 config.json 读取
7. 所有数据从 config.json 中指定的路径读取
=============================================================

=============================================================
占位符填充规范（GENERATION-TIME FILL SPEC）— 生成时必须替换：
-------------------------------------------------------------
| 占位符                  | 填充来源                                           | 示例值                          |
|------------------------|--------------------------------------------------|-------------------------------|
| {FE_ID}                | experiment_plan.json → layers[N].experiments[i].fe_strategy | "e1"                     |
| {MODEL_ID}             | experiment_plan.json → layers[N].experiments[i].model     | "xgb"                    |
| {FE_DESCRIPTION}       | fe_report.md → 策略卡片中的策略描述                         | "保守策略：KNN填充+StandardScaler" |
| {MODEL_NAME}           | model_selection_report.md → 候选模型名                     | "XGBClassifier"            |
| {ROLE}                 | model_selection_report.md → 模型角色                        | "主力"                      |
| {EXPECTED_FEATURES}    | fe_report.md → 策略卡片中的预期特征数                         | "45"                       |
| {LAYER_ID}             | experiment_plan.json → 当前层 layer_id                       | "1"                        |
| {FE_IMPORTS}           | 从 fe_e{N}.py 顶部提取的第三方库 import 语句                    | "from sklearn..."          |
| {DL_MODEL_CLASS}       | 从 architecture_code_{model_id}.py 完整复制 nn.Module 类定义    | "class MLPModel(nn.Module):" |
| {FE_CLEANING_CODE}     | 从 fe_e{N}.py 提取的清洗步骤代码                               | "imputer = KNNImputer..."  |
| {FE_ENCODING_CODE}     | 从 fe_e{N}.py 提取的编码/缩放代码                              | "preprocessor = ColumnTransformer..." |
| {FE_CONSTRUCTION_CODE} | 从 fe_e{N}.py 提取的特征构造代码                               | "df['interaction'] = ..."  |
| {FE_DIM_REDUCTION_CODE}| 从 fe_e{N}.py 提取的降维代码（若适用）                           | "pca = PCA(n_components=0.95)..." |
| {FE_SELECTION_CODE}    | 从 fe_e{N}.py 提取的特征选择代码                               | "selector = SelectKBest..." |
| {MODEL_INIT_CODE}      | 根据 model_name 生成模型初始化代码                              | "XGBClassifier(**model_params)" |
| {TRAINING_CODE}        | ML: model.fit()+predict(); DL: epoch loop+early stopping     | 参见 workflow Step 3-4      |
| {EVALUATION_CODE}      | 根据 task_type 调用 compute_*_metrics(y_val, y_pred)         | "metrics = compute_metrics()" |
| {MODEL_SAVE_CODE}      | ML: joblib.dump(); DL: torch.save()（含 arch_params）      | "joblib.dump(model, path)"  |
| model_arch.py          | DL 专用：nn.Module 类定义 + get_model_builder() 函数        | 从 {DL_MODEL_CLASS} 提取    |
|                        | 与 train.py 同目录，供 evaluate.py 导入重建模型              |                             |
=============================================================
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

# === 模型相关 import（仅允许第三方库，禁止本地模块）===
# ML 模型示例:
#   from xgboost import XGBClassifier
#   from sklearn.linear_model import Ridge
#   from sklearn.ensemble import RandomForestRegressor
# DL 模型：不 import 外部架构文件，nn.Module 类定义直接写在本文件中（见下方 DL_MODEL_CLASS 区域）
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

# === FE 依赖 import（从 fe_e{N}.py 提取的第三方库，生成时填入）===
# {FE_IMPORTS}
# 示例:
# from sklearn.compose import ColumnTransformer
# from sklearn.pipeline import Pipeline
# from sklearn.impute import KNNImputer
# from sklearn.preprocessing import StandardScaler, OneHotEncoder

# === DL 模型类定义（从 architecture_code_{model_id}.py 完整复制，生成时填入）===
# 仅当本实验使用 DL 模型时需要，传统 ML 模型留空
# {DL_MODEL_CLASS}
# 示例:
# class MLPModel(nn.Module):
#     def __init__(self, input_dim, output_dim, hidden_dims=[64, 32], dropout_rate=0.2):
#         super().__init__()
#         layers = []
#         prev_dim = input_dim
#         for h in hidden_dims:
#             layers.extend([nn.Linear(prev_dim, h), nn.ReLU(), nn.Dropout(dropout_rate)])
#             prev_dim = h
#         layers.append(nn.Linear(prev_dim, output_dim))
#         self.network = nn.Sequential(*layers)
#     def forward(self, x):
#         return self.network(x)
#
# def build_mlp_model(input_dim, output_dim, **kwargs):
#     return MLPModel(input_dim, output_dim, **kwargs)
#
# def count_parameters(model):
#     return sum(p.numel() for p in model.parameters() if p.requires_grad)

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

def validate_config(config):
    """
    验证 config.json 包含所有必需字段。
    缺失字段时给出明确错误信息，而非运行时 KeyError。
    """
    REQUIRED_KEYS = {
        "experiment_id": "实验 ID",
        "model_name": "模型名称",
        "task_type": "任务类型",
        "seed": "随机种子",
        "target_column": "目标列名",
    }
    missing = [f"{k}({desc})" for k, desc in REQUIRED_KEYS.items() if k not in config]
    if missing:
        raise ValueError(
            f"config.json 缺少必需字段: {', '.join(missing)}\n"
            f"请检查 Phase 6 WF02 是否正确生成了 config.json。"
        )
    # 数据 SHA256 存在性检查
    sha = config.get("data_sha256", {})
    if not isinstance(sha, dict) or not sha.get("train"):
        raise ValueError("config.json 的 data_sha256 缺少 train 字段")

def fe_pipeline(raw_train, raw_val, raw_test, config):
    """
    {FE_STRATEGY} 特征工程 pipeline
    策略描述: {FE_DESCRIPTION}
    来源: fe_e{N}.py（代码已在生成时完整内嵌，运行时不依赖外部文件）

    包含环节:
    1. 数据清洗: {CLEANING_METHOD}
    2. 编码/缩放: {ENCODING_METHOD}
    3. 特征构造: {CONSTRUCTION_METHOD}
    4. 降维: {DIM_REDUCTION_METHOD}
    5. 特征选择: {SELECTION_METHOD}

    参数:
        raw_train, raw_val, raw_test: 原始数据 DataFrame（不含目标列）
        config: 实验配置字典
    返回:
        X_train, X_val, X_test: 处理后的特征 ndarray
        pipeline: 已 fit 的 sklearn Pipeline（保存用于推理时复用）
    """
    target_col = config["target_column"]

    # ====================================================================
    # 以下代码从 fe_e{N}.py 完整内嵌，生成时替换此区域
    # 禁止保留 pass 或占位符 — 必须是可执行的完整 FE 代码
    # ====================================================================

    # --- 1. 数据清洗（从 fe_e{N}.py 提取）---
    # {FE_CLEANING_CODE}

    # --- 2. 编码/缩放（从 fe_e{N}.py 提取）---
    # {FE_ENCODING_CODE}

    # --- 3. 特征构造（从 fe_e{N}.py 提取）---
    # {FE_CONSTRUCTION_CODE}

    # --- 4. 降维（从 fe_e{N}.py 提取，若适用）---
    # {FE_DIM_REDUCTION_CODE}

    # --- 5. 特征选择（从 fe_e{N}.py 提取）---
    # {FE_SELECTION_CODE}

    # --- 6. 组装 Pipeline 并 fit/transform ---
    # pipeline = Pipeline(steps=[...])
    # X_train = pipeline.fit_transform(cleaned_train, y_train)
    # X_val = pipeline.transform(cleaned_val)
    # X_test = pipeline.transform(cleaned_test)
    # return X_train, X_val, X_test, pipeline

    raise NotImplementedError("FE pipeline 代码未内嵌！生成时必须替换此区域为实际代码。")

def run(config_path=None, output_dir=None):
    """
    主训练入口。

    参数：
        config_path: 配置文件路径
        output_dir: 输出目录（checkpoint/metrics/log）
    """
    config = load_config(config_path or CONFIG_PATH)
    validate_config(config)  # ← 验证必需字段，缺失时给出明确错误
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

    # === 1.5 数据校验（防御性检查）===
    if len(raw_train) == 0 or len(raw_val) == 0 or len(raw_test) == 0:
        raise ValueError(
            f"数据集为空: train={len(raw_train)}, val={len(raw_val)}, test={len(raw_test)}。"
            f"请检查数据文件路径和 config.json 中的 raw_data_dir/train_file/val_file/test_file。"
        )
    if target_col not in raw_train.columns:
        raise ValueError(f"目标列 '{target_col}' 不在训练数据中。可用列: {list(raw_train.columns[:10])}...")

    # === 2. 执行特征工程 pipeline ===
    logger.info("=== 开始特征工程 ===")
    X_train, X_val, X_test, pipeline = fe_pipeline(raw_train.copy(), raw_val.copy(), raw_test.copy(), config)

    logger.info(f"特征工程完成: train={X_train.shape[0]}×{X_train.shape[1]}, "
                f"val={X_val.shape[0]}×{X_val.shape[1]}, test={X_test.shape[0]}×{X_test.shape[1]}")

    # 保存特征 pipeline
    pipeline_path = os.path.join(save_dir, "feature_pipeline.pkl")
    joblib.dump(pipeline, pipeline_path)
    logger.info(f"特征 Pipeline 已保存: {pipeline_path}")

    # === 3. 初始化模型（生成时替换为实际初始化代码）===
    model_params = config["model_params"]
    # ML 模型示例: model = XGBClassifier(**model_params)
    # DL 模型示例: model = build_mlp_model(input_dim=X_train.shape[1], output_dim=1, **model_params)
    # {MODEL_INIT_CODE}
    model = None  # ← 生成时必须替换此行
    logger.info(f"模型初始化完成: {config['model_name']}")
    logger.info(f"模型超参: {model_params}")

    # === 4. 训练（生成时替换为实际训练代码）===
    logger.info("=== 开始训练 ===")
    # ML: model.fit(X_train, y_train)
    # DL: epoch loop with DataLoader, early stopping, save best checkpoint
    # {TRAINING_CODE}
    raise NotImplementedError("训练代码未生成！")

    train_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"训练完成，耗时: {train_time:.1f}s")

    # === 5. 验证集评估（生成时替换为实际评估代码）===
    logger.info("=== 验证集评估 ===")
    # y_pred = model.predict(X_val)  # ML
    # y_pred = model(X_val_tensor).detach().numpy()  # DL
    # val_metrics = compute_metrics(y_val, y_pred, task_type=config["task_type"])
    # {EVALUATION_CODE}
    val_metrics = {}  # ← 生成时必须替换

    # === 6. 保存结果（统一 Schema）===
    # 确定模型文件名
    model_filename = "best_model.pth" if config.get("dl_model", {}).get("is_dl") else "best_model.pkl"
    model_path = os.path.join(save_dir, model_filename)

    metrics = {
        # --- 实验标识（必须）---
        "experiment_id": exp_name,
        "layer_id": config.get("layer_id", 1),
        "model_name": config["model_name"],
        "fe_strategy": config.get("fe_strategy", ""),
        "task_type": config.get("task_type", ""),
        "seed": seed,

        # --- 可复现性（必须）---
        "data_sha256": config.get("data_sha256", {}),
        "code_sha256": config.get("code_sha256", {}),

        # --- 指标（必须）---
        "train_metrics": {},      # 生成时填入训练集指标（如适用）
        "val_metrics": val_metrics,  # 生成时必须替换为实际指标字典

        # --- 训练信息（必须）---
        "train_time_sec": train_time,
        "best_epoch": config.get("early_stopping", {}).get("best_epoch", None),

        # --- 产物路径（必须，统一列出所有产物）---
        "artifact_paths": {
            "model_checkpoint": model_path,
            "feature_pipeline": pipeline_path,
            "train_log": os.path.join(save_dir, "train.log"),
            "metrics_json": os.path.join(save_dir, "metrics.json"),
        },
    }

    with open(os.path.join(save_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    # === 保存模型（生成时替换为实际保存代码）===
    # ML: joblib.dump(model, os.path.join(save_dir, "best_model.pkl"))
    # DL: torch.save({
    #        "model_state_dict": model.state_dict(),
    #        "optimizer_state_dict": optimizer.state_dict(),
    #        "epoch": best_epoch,
    #        "best_val_metric": best_val_metric,
    #        "arch_params": {                          ← 必须保存！evaluate.py 需要用来重建模型
    #            "input_dim": X_train.shape[1],
    #            "output_dim": output_dim,
    #            "hidden_dims": [128, 64],
    #            "dropout_rate": 0.2,
    #            ... 其他传给 build_xxx_model() 的参数
    #        },
    #    }, os.path.join(save_dir, "best_model.pth"))
    #
    # 重要：DL 模型必须同时生成 model_arch.py 文件（与 train.py 同目录），
    # 包含 nn.Module 类定义和 get_model_builder() 函数，供 evaluate.py 导入。
    # {MODEL_SAVE_CODE}

    logger.info(f"结果已保存到 {save_dir}")
    logger.info(f"验证集指标: {val_metrics}")

    # === 返回标准化产物字典（供 train_runner.py 使用）===
    # train_runner 通过此 dict 的 key 来获取产物路径，不依赖 glob 猜测文件名
    return {
        "metrics_json": metrics["artifact_paths"]["metrics_json"],
        "model_checkpoint": model_path,
        "feature_pipeline": pipeline_path,
        "train_log": metrics["artifact_paths"]["train_log"],
    }

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="训练脚本: exp_l{LAYER}_{FE_ID}_{MODEL_ID}")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.config, args.output_dir)
