"""
inference.py — 模型推理脚本

用法:
    # 单样本推理
    python inference.py --model-dir products/models/model_v1/ --input '{"col1": 1.0, "col2": "A"}'

    # 批量推理
    python inference.py --model-dir products/models/model_v1/ --input-file new_data.csv --output predictions.csv
"""

import json
import argparse
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


def load_model(model_path: str) -> object:
    """加载模型权重和配置"""
    model_dir = Path(model_path).parent

    # 加载模型卡片
    with open(model_dir / 'model_card.json', 'r') as f:
        model_card = json.load(f)

    task_type = model_card['task_type']
    model_type = model_card['model_type']

    # TODO: 根据 model_type 加载模型权重
    # if model_type in ['xgboost', 'lightgbm', 'sklearn']:
    #     model = joblib.load(model_path)
    # elif model_type == 'pytorch':
    #     model = build_model_from_config(model_card)
    #     model.load_state_dict(torch.load(model_path, map_location='cpu'))

    model = None  # TODO
    return model, model_card, task_type


def preprocess_input(df: pd.DataFrame, model_card: Dict) -> pd.DataFrame:
    """使用保存的特征管道预处理新数据"""
    # TODO: 加载 feature_pipeline.pkl
    # pipeline = joblib.load(model_card['artifacts']['feature_pipeline'])
    # return pipeline.transform(df)
    return df  # TODO


def predict(model, X, task_type: str) -> np.ndarray:
    """模型推理"""
    # TODO: 根据模型类型调用对应预测方法
    # if task_type == 'classification':
    #     return model.predict(X), model.predict_proba(X)
    # else:
    #     return model.predict(X)
    return np.array([])  # TODO


def main():
    parser = argparse.ArgumentParser(description='模型推理')
    parser.add_argument('--model-path', type=str, required=True, help='模型权重路径')
    parser.add_argument('--input', type=str, help='JSON 格式单样本输入')
    parser.add_argument('--input-file', type=str, help='CSV 批量输入文件')
    parser.add_argument('--output', type=str, default='predictions.csv', help='输出文件路径')
    args = parser.parse_args()

    # 加载模型
    model, model_card, task_type = load_model(args.model_path)

    # 加载输入数据
    if args.input:
        df = pd.DataFrame([json.loads(args.input)])
    elif args.input_file:
        df = pd.read_csv(args.input_file)
    else:
        raise ValueError('请提供 --input 或 --input-file')

    # 预处理
    X = preprocess_input(df, model_card)

    # 推理
    predictions = predict(model, X, task_type)

    # 保存结果
    output_df = df.copy()
    output_df['prediction'] = predictions
    output_df.to_csv(args.output, index=False)
    print(f"预测结果已保存到 {args.output}")


if __name__ == '__main__':
    main()
