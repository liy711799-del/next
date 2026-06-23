"""
特征工程实验 e{N}：{EXPERIMENT_NAME}
==========================================
实验组定位：
  e1（保守）：最小改动，保留原始信息
  e2（标准）：平衡修复与保留
  e3（激进）：充分工程化，最大信息提取
  e4（模态特化）：按数据模态（文本/时序/图）定制
  e5（降维特化）：重降维（PCA→UMAP 两阶段），针对超高维
策略概述：
  清洗：{CLEANING_STRATEGY}
  编码/缩放：{ENCODING_SCALING_STRATEGY}
  构造：{CONSTRUCTION_STRATEGY}
  降维：{DIM_REDUCTION_STRATEGY}
  选择：{SELECTION_STRATEGY}
预期效果：{EXPECTED_OUTCOME}

依据：
  - quality_report: {QUALITY_REF}
  - correlation_report: {CORRELATION_REF}
  - pattern_report: {PATTERN_REF}
  - baseline_report: {BASELINE_REF}
"""

import os
import sys
import json
import logging
import pandas as pd
import numpy as np
import joblib
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import (
    OneHotEncoder, StandardScaler, RobustScaler,
    MinMaxScaler, PowerTransformer, OrdinalEncoder,
    FunctionTransformer
)
from sklearn.impute import SimpleImputer, KNNImputer
from sklearn.feature_selection import (
    mutual_info_classif, f_classif, f_regression,
    RFE, SelectFromModel, VarianceThreshold
)
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import Lasso, LogisticRegression
from sklearn.model_selection import KFold

# === 配置 ===
SEED = 42
RANDOM_STATE = 42

def setup_logging(output_dir, experiment_id):
    """设置日志"""
    log_file = os.path.join(output_dir, f"fe_e{experiment_id}_log.txt")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(asctime)s] %(levelname)s: %(message)s',
        handlers=[logging.FileHandler(log_file), logging.StreamHandler()]
    )
    return logging.getLogger(__name__)


def run(data_dir, output_dir, seed=42):
    """
    主入口函数。

    参数：
        data_dir: 原始数据目录（包含 train.csv, val.csv, test.csv）
        output_dir: 输出目录
        seed: 随机种子

    输出：
        {output_dir}/fe_e{N}_train.csv
        {output_dir}/fe_e{N}_val.csv
        {output_dir}/fe_e{N}_test.csv
        {output_dir}/fe_e{N}_features.json
        {output_dir}/fe_e{N}_pipeline.pkl
    """
    logger = setup_logging(output_dir, {N})
    logger.info(f"开始实验 e{N}：{EXPERIMENT_NAME}")

    # 固定随机种子
    np.random.seed(seed)

    # ==========================================
    # Step 1: 加载原始数据
    # ==========================================
    train_df = pd.read_csv(os.path.join(data_dir, "train.csv"))
    val_df = pd.read_csv(os.path.join(data_dir, "val.csv"))
    test_df = pd.read_csv(os.path.join(data_dir, "test.csv"))
    logger.info(f"数据加载完成：train={len(train_df)}, val={len(val_df)}, test={len(test_df)}")
    logger.info(f"特征数：{train_df.shape[1]-1}")  # -1 for target

    # 分离 X 和 y
    target_col = "{TARGET_COL}"
    X_train = train_df.drop(columns=[target_col])
    y_train = train_df[target_col]
    X_val = val_df.drop(columns=[target_col])
    y_val = val_df[target_col]
    X_test = test_df.drop(columns=[target_col])
    y_test = test_df[target_col]

    # ==========================================
    # Step 2: 数据清洗
    # ==========================================
    logger.info("=== 开始数据清洗 ===")

    # [清洗策略 e{N}：{CLEANING_STRATEGY_DESCRIPTION}]
    # 依据：quality_report 中的 {QUALITY_FINDINGS}

    {CLEANING_CODE_BLOCK}

    logger.info(f"清洗完成：{X_train.shape[1]} 列")

    # ==========================================
    # Step 3: 编码与缩放
    # ==========================================
    logger.info("=== 开始编码与缩放 ===")

    # [编码/缩放策略 e{N}：{ENCODING_SCALING_DESCRIPTION}]

    {ENCODING_SCALING_CODE_BLOCK}

    logger.info(f"编码/缩放完成：{X_train.shape[1]} 列")

    # ==========================================
    # Step 4: 特征构造
    # ==========================================
    logger.info("=== 开始特征构造 ===")

    # [特征构造策略 e{N}：{CONSTRUCTION_DESCRIPTION}]
    # 依据：correlation_report 中的 {CORR_FINDINGS}

    {CONSTRUCTION_CODE_BLOCK}

    logger.info(f"特征构造完成：{X_train.shape[1]} 列（新增 {ADDED_FEATURES} 个构造特征）")

    # ==========================================
    # Step 5: 降维（若适用）
    # ==========================================
    {DIM_REDUCTION_BLOCK}

    # ==========================================
    # Step 6: 特征选择
    # ==========================================
    logger.info("=== 开始特征选择 ===")

    # [特征选择策略 e{N}：{SELECTION_DESCRIPTION}]

    {SELECTION_CODE_BLOCK}

    logger.info(f"特征选择完成：{X_train.shape[1]} 列（最终保留 {FINAL_COUNT} 个特征）")

    # ==========================================
    # Step 7: 输出结果
    # ==========================================
    os.makedirs(output_dir, exist_ok=True)

    # 保存处理后的数据
    train_out = pd.concat([X_train, y_train.reset_index(drop=True)], axis=1)
    val_out = pd.concat([X_val, y_val.reset_index(drop=True)], axis=1)
    test_out = pd.concat([X_test, y_test.reset_index(drop=True)], axis=1)

    train_out.to_csv(os.path.join(output_dir, f"fe_e{N}_train.csv"), index=False)
    val_out.to_csv(os.path.join(output_dir, f"fe_e{N}_val.csv"), index=False)
    test_out.to_csv(os.path.join(output_dir, f"fe_e{N}_test.csv"), index=False)

    # 保存特征列表
    feature_names = list(X_train.columns)
    with open(os.path.join(output_dir, f"fe_e{N}_features.json"), "w") as f:
        json.dump(feature_names, f, indent=2)

    # 保存完整 pipeline
    joblib.dump(full_pipeline, os.path.join(output_dir, f"fe_e{N}_pipeline.pkl"))

    logger.info(f"实验 e{N} 完成！输出到 {output_dir}")
    logger.info(f"最终特征数：{len(feature_names)}")
    logger.info(f"特征列表：{feature_names[:10]}... ({len(feature_names)} total)")

    return X_train, X_val, X_test, y_train, y_val, y_test, feature_names, full_pipeline


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="特征工程实验 e{N}")
    parser.add_argument("--data-dir", required=True, help="原始数据目录")
    parser.add_argument("--output-dir", required=True, help="输出目录")
    parser.add_argument("--seed", type=int, default=42, help="随机种子")
    args = parser.parse_args()
    run(args.data_dir, args.output_dir, args.seed)
