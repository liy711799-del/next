# Workflow 01: 按层生成训练脚本骨架 + FE 内嵌 (Layer-by-Layer Training Skeleton + FE Pipeline Embedded)

> 读取 experiment_plan.json 的 experiment_strategy.layers，为当前层的每个实验组合生成完整的可执行训练脚本骨架，内嵌该组对应的特征工程 pipeline。每层代码生成后等待后端执行，通过后再生成下一层代码。

## 前置依赖

- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含 experiment_strategy.layers 分层结构）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 FE pipeline 路径和特征列表）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告，含候选模型默认超参）
- `products/reports/data_split_plan.md`（Phase 1 切分计划，含随机种子、数据 SHA256）

## 执行步骤

### Step 1: 读取分层策略

从 `experiment_plan.json` 的 `experiment_strategy` 中提取分层结构：

| 提取项 | 来源 | 值 |
|--------|------|----|
| 分层类型 | experiment_plan.json §experiment_strategy.type | layered_sequential |
| 总层数 | experiment_plan.json §experiment_strategy.total_layers | ${N_LAYERS} |
| 当前层 ID | 运行时状态或用户指定 | ${CURRENT_LAYER} |
| 当前层实验列表 | experiment_plan.json §experiment_strategy.layers[${CURRENT_LAYER}].experiments | exp_l1_linear, exp_l1_mlp, ... |
| 当前层固定配置 | experiment_plan.json §experiment_strategy.layers[${CURRENT_LAYER}].fixed_configs | model=layer_1_best, target=T-A2, ... |
| 任务类型 | experiment_plan.json §evaluation_metrics.task_type | ${TASK_TYPE} |
| 数据模态 | experiment_plan.json §metadata.data_modality | ${MODALITY} |

**层间决策逻辑**：
- 如果是 Layer 1：直接开始生成代码
- 如果是 Layer 2+：检查上一层实验结果是否通过 decision_gate
  - 通过 → 生成当前层代码
  - 不通过 → 触发回退，不生成当前层代码，返回 Phase 5 修改计划

### Step 2: 内嵌 FE 策略代码（自包含，禁止运行时引用外部文件）

> **自包含铁律**：FE pipeline 代码必须在代码生成时**物理复制**到 train.py 中（或提取到同目录的 `fe_pipeline.py` 后 import）。运行时禁止 `import fe_e1` 或 `from fe_eX import ...` 等任何对**实验目录之外** .py 文件的引用。同目录内的 import（如 `from fe_pipeline import apply_fe`）是允许的。

**内嵌操作规范**（对每个 FE 策略 e1/e2/e3... 逐一执行）：

**2a. 读取源文件**：读取 `lab/scripts/fe_e{N}.py` 的全部内容。

**2b. 提取以下 4 部分代码并嵌入到 train.py 的 `fe_pipeline()` 函数体中**：

| 部分 | 提取规则 | 嵌入位置 |
|------|---------|---------|
| ① import 语句 | 提取 fe_e{N}.py 中 `from sklearn...` / `import category_encoders...` 等第三方库 import（不复制 `import os/sys/json` 等已在 train.py 顶部存在的标准库） | train.py 顶部 `# === FE 依赖 import ===` 区域 |
| ② 辅助函数/类 | 提取 fe_e{N}.py 中自定义的 `def` / `class`（如 `class CustomTransformer(BaseEstimator, TransformerMixin)`） | train.py 的 `fe_pipeline()` 函数之前 |
| ③ Pipeline 构建逻辑 | 提取 `ColumnTransformer` / `Pipeline` / `make_pipeline` 的构建代码 | `fe_pipeline()` 函数体内 |
| ④ fit/transform 逻辑 | 提取 `pipeline.fit(X_train)` + `pipeline.transform(X_val/X_test)` 的调用逻辑，适配 `fe_pipeline(raw_train, raw_val, raw_test, config)` 签名 | `fe_pipeline()` 函数体内 |

**2c. 禁止保留的内容**：
- ❌ `from fe_e1 import ...`（运行时跨目录 import）
- ❌ `sys.path.append(os.path.join(..., "lab/scripts"))`（路径 hack）
- ❌ `exec(open("lab/scripts/fe_e1.py").read())`（动态执行外部文件）
- ❌ 任何 `open("lab/...")` 或 `open("products/...")` 的硬编码路径读取

**2d. 内嵌后 fe_pipeline() 示例结构**：

```python
# === FE 依赖 import（从 fe_e{N}.py 提取的第三方库）===
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import KNNImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
# ... 其他 fe_e{N}.py 中使用的第三方 import

# === FE 辅助类/函数（从 fe_e{N}.py 提取）===
class OutlierClipper(BaseEstimator, TransformerMixin):
    """从 fe_e{N}.py 提取的自定义 Transformer"""
    def __init__(self, lower_pct=0.01, upper_pct=0.99): ...
    def fit(self, X, y=None): ...
    def transform(self, X): ...

def fe_pipeline(raw_train, raw_val, raw_test, config):
    """
    FE 策略 e{N}: {策略描述}
    来源: fe_e{N}.py（代码已在生成时完整内嵌，运行时不依赖外部文件）
    """
    target_col = config["target_column"]
    
    # --- 1. 数据清洗（从 fe_e{N}.py 提取）---
    # ... 具体的清洗代码 ...
    
    # --- 2. 编码/缩放（从 fe_e{N}.py 提取）---
    numeric_features = [...]
    categorical_features = [...]
    preprocessor = ColumnTransformer(transformers=[...])
    
    # --- 3. 特征构造（从 fe_e{N}.py 提取）---
    # ... 具体的构造代码 ...
    
    # --- 4. 降维（从 fe_e{N}.py 提取，若适用）---
    # ...
    
    # --- 5. 特征选择（从 fe_e{N}.py 提取）---
    # ...
    
    # --- 6. 组装 Pipeline 并 fit/transform ---
    pipeline = Pipeline(steps=[...])
    X_train = pipeline.fit_transform(raw_train, y_train)
    X_val = pipeline.transform(raw_val)
    X_test = pipeline.transform(raw_test)
    
    return X_train, X_val, X_test, pipeline
```

### Step 2.5: 内嵌 DL 网络架构代码（条件执行，自包含）

> **自包含铁律**：DL 架构代码（nn.Module 类 + 工厂函数）必须在代码生成时**物理复制**到 train.py 中（或提取到同目录的 `model_arch.py` 后 import）。运行时禁止 `from architecture_code_mlp import MLPModel` 等任何对**实验目录之外** .py 文件的引用。同目录内的 import 是允许的。config.json 中禁止存储外部文件路径。

**触发条件**：experiment_plan.json 的 `hyperparameter_spaces` 中，当前层实验涉及的模型包含 `architecture_file` 字段时执行。

从 Phase 4（model_selection）生成的架构代码中读取网络类定义：

| 模型 | 架构代码文件 | 架构规格 | 提取内容 |
|------|-------------|---------|---------|
| MLP | `architecture_code_mlp.py` | `architecture_spec.json` | `nn.Module` 类定义 + `build_mlp_model()` 工厂函数 |
| LSTM | `architecture_code_lstm.py` | 同上 | `nn.Module` 类定义 + `build_lstm_model()` 工厂函数 |
| TCN | `architecture_code_tcn.py` | 同上 | `nn.Module` 类定义 + `build_tcn_model()` 工厂函数 |
| Transformer | `architecture_code_transformer.py` | 同上 | `nn.Module` 类定义 + `build_transformer_model()` 工厂函数 |
| GCN | `architecture_code_gcn.py` | 同上 | `nn.Module` 类定义 + `build_gcn_model()` 工厂函数 |

**内嵌步骤**：

1. 从 `experiment_plan.json` 的 `hyperparameter_spaces` 中读取该模型的 `architecture_file` 字段
2. 读取对应的 `architecture_code_{model_id}.py` 文件
3. 提取其中的 `nn.Module` 类定义和 `build_*_model()` 工厂函数
4. 将代码完整复制到 `train.py` 的 `# === 模型相关 import ===` 部分
5. 在 `train.py` 的 `# === 5. 初始化模型 ===` 部分，使用 `build_{model_id}_model()` 函数初始化模型

**DL 训练脚本中的模型初始化代码**：

```python
# === 5. 初始化模型 ===
model_params = config["model_params"]

# DL 模型：使用 build_*_model() 工厂函数
if config.get("architecture_file"):
    # 架构代码已内嵌，调用工厂函数
    model = build_{MODEL_ID}_model(
        input_dim=X_train.shape[1],
        output_dim=config.get("output_dim", 1),
        hidden_dims=model_params.get("hidden_dims", [64, 32]),
        dropout_rate=model_params.get("dropout_rate", 0.2),
        **model_params.get("arch_kwargs", {})
    )
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    logger.info(f"DL 模型初始化完成: {config['model_name']}")
    logger.info(f"架构类型: {model_params.get('architecture_type', 'unknown')}")
    logger.info(f"架构文件: {config.get('architecture_file', 'N/A')}")
    logger.info(f"总参数量: {n_params:,}")
else:
    # 传统 ML 模型
    model = {MODEL_INIT_CODE}
    logger.info(f"模型初始化完成: {config['model_name']}")
```

**DL 实验组 config.json 额外字段**：

| 字段 | 示例值 | 说明 |
|------|--------|------|
| `architecture_type` | `"MLP"` | 架构类型（用于 SHAP explainer 选择） |
| `architecture_inlined` | `true` | **架构代码已内嵌到 train.py 中**（不再引用外部文件） |
| `total_parameters` | `12543` | 网络参数总量 |
| `output_dim` | `1` 或 `n_classes` | 输出维度 |
| `batch_size` | `64` | 批次大小 |
| `optimizer` | `"adam"` | 优化器 |
| `learning_rate` | `0.001` | 学习率 |
| `requires_gpu` | `false` | 是否需要 GPU |

> **注意**：旧版 config.json 中的 `"architecture_file": "lab/scripts/architecture_code_mlp.py"` 字段已废弃。架构代码在生成时已完整内嵌到 train.py，运行时不需要读取外部文件。`architecture_inlined: true` 表示内嵌已完成。

### Step 3: 确定训练路径（ML vs DL）

根据模型类型确定训练路径：

| 模型类别 | 训练路径 | 脚本模板 | 架构代码来源 | 说明 |
|---------|---------|---------|-------------|------|
| XGBoost/LightGBM/CatBoost | fit-based | `train_code_skeleton.py.tpl`（ML 分支） | 无（sklearn API） | fit(X_train, y_train) → predict(X_val) → evaluate |
| RandomForest/ExtraTrees | fit-based | 同上 | 无（sklearn API） | 同上 |
| LogisticRegression/Ridge/SVM | fit-based | 同上 | 无（sklearn API） | 同上 |
| MLP/sklearn | fit-based | 同上 | 无（sklearn API） | sklearn 的 MLP 也是 fit-based |
| MLP/PyTorch | epoch-loop | `train_code_skeleton.py.tpl`（DL 分支） | `architecture_code_mlp.py` | DataLoader → epoch loop → early stopping → save .pth |
| RNN/LSTM/TCN | epoch-loop | 同上 | `architecture_code_lstm.py` / `architecture_code_tcn.py` | 同上 |
| BERT/RoBERTa | epoch-loop | 同上 | 预训练模型，无需自定义架构 | 同上 |
| GCN/GAT | epoch-loop | 同上 | `architecture_code_gcn.py` | 同上 |

### Step 4: 生成训练脚本（目录包结构）


为当前层的每个实验生成完整训练脚本，输出到 `lab/scripts/exp_l{LAYER_ID}_{变量值缩写}/` 目录。

**exp_id 命名规范**：`exp_l{N}_{变量值缩写}`（详见 `05-experiment-planning/workflows/01-layered-strategy-design.md` Step 4），每层根据当前层的变量组合生成唯一 ID。

**目录结构**（以 Layer 1 为例）：
```
lab/scripts/
├── exp_l1_xgb_e1/
│   └── train.py          # 内嵌 FE pipeline e1 + XGBoost 训练
├── exp_l1_mlp_e1/
│   └── train.py          # 内嵌 FE pipeline e1 + MLP 训练
└── exp_l1_linear_e1/
    └── train.py          # 内嵌 FE pipeline e1 + Linear 训练
```

**Layer 2 目录结构**（使用 Layer 1 最优模型 + 不同 FE 策略）：
```
lab/scripts/
├── exp_l2_e1/           ← Layer 2, FE=e1
│   └── train.py
├── exp_l2_e4/           ← Layer 2, FE=e4
│   └── train.py
...
```

**Layer 3 目录结构**（架构 + 窗口组合）：
```
lab/scripts/
├── exp_l3_2l64_w60_5/   ← arch=2层/64, window=60→5
│   └── train.py
├── exp_l3_3l64_w60_5/   ← arch=3层/64, window=60→5
│   └── train.py
...
```

**脚本结构**（ML 路径示例，包含 FE 内嵌）：

```python
"""
训练脚本: exp_l{LAYER}_{FE_ID}_{MODEL_ID}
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
    
    参数:
        raw_train: 原始训练数据
        raw_val: 原始验证数据
        raw_test: 原始测试数据
        config: 实验配置字典
    
    返回:
        X_train, X_val, X_test: 处理后的特征数据
        pipeline: sklearn Pipeline（保存用于推理时复用）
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
    # === 1. 加载配置 ===
    config = load_config(config_path or CONFIG_PATH)
    seed = config.get("seed", 42)
    fix_random_seed(seed)
    
    # === 2. 设置输出目录 ===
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
    
    # === 3. 加载原始数据（从 raw 目录）===
    raw_dir = config.get("raw_data_dir", "input/raw")
    raw_train = pd.read_csv(os.path.join(raw_dir, config.get("train_file", "train.csv")))
    raw_val = pd.read_csv(os.path.join(raw_dir, config.get("val_file", "val.csv")))
    raw_test = pd.read_csv(os.path.join(raw_dir, config.get("test_file", "test.csv")))
    
    target_col = config["target_column"]
    y_train = raw_train.pop(target_col)
    y_val = raw_val.pop(target_col)
    y_test = raw_test.pop(target_col)
    
    logger.info(f"原始数据加载完成: train={len(raw_train)}, val={len(raw_val)}, test={len(raw_test)}")
    logger.info(f"原始特征数: {raw_train.shape[1]}")
    
    # === 4. 执行特征工程 pipeline（内嵌）===
    logger.info("=== 开始特征工程 ===")
    X_train, X_val, X_test, pipeline = fe_pipeline(raw_train.copy(), raw_val.copy(), raw_test.copy(), config)
    
    logger.info(f"特征工程完成: train={X_train.shape[0]}×{X_train.shape[1]}, "
                f"val={X_val.shape[0]}×{X_val.shape[1]}, test={X_test.shape[0]}×{X_test.shape[1]}")
    
    # 保存特征 pipeline（用于推理时复用）
    pipeline_path = os.path.join(save_dir, "feature_pipeline.pkl")
    joblib.dump(pipeline, pipeline_path)
    logger.info(f"特征 Pipeline 已保存: {pipeline_path}")
    
    # === 5. 初始化模型 ===
    model_params = config["model_params"]
    model = {MODEL_INIT_CODE}
    logger.info(f"模型初始化完成: {config['model_name']}")
    logger.info(f"模型超参: {model_params}")
    
    # === 6. 训练 ===
    logger.info("=== 开始训练 ===")
    {TRAINING_CODE}
    
    train_time = (datetime.now() - start_time).total_seconds()
    logger.info(f"训练完成，耗时: {train_time:.1f}s")
    
    # === 7. 验证集评估 ===
    logger.info("=== 验证集评估 ===")
    {EVALUATION_CODE}
    
    # === 8. 保存结果 ===
    metrics = {
        "experiment_id": exp_name,
        "model_name": config["model_name"],
        "fe_strategy": config["fe_strategy"],
        "layer_id": config.get("layer_id"),
        "layer_variables": config.get("layer_variables", {}),
        "seed": seed,
        "data_sha256": config["data_sha256"],
        "train_time_sec": train_time,
        "val_metrics": {METRICS_DICT},
        "checkpoint_path": os.path.join(save_dir, "best_model.pkl"),
    }
    
    with open(os.path.join(save_dir, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    
    # 保存模型
    {MODEL_SAVE_CODE}
    
    logger.info(f"结果已保存到 {save_dir}")
    logger.info(f"验证集指标: {METRICS_DICT}")
    
    return model, metrics

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="训练脚本: exp_l{LAYER}_{FE_ID}_{MODEL_ID}")
    parser.add_argument("--config", type=str, default=None, help="配置文件路径")
    parser.add_argument("--output-dir", type=str, default=None, help="输出目录")
    args = parser.parse_args()
    run(args.config, args.output_dir)
```

### Step 5: 自包含验证（强制，每个实验目录逐一检查）

> 代码生成完成后，必须对当前层每个实验目录执行以下自包含检查。任何一项不通过 = 该实验代码不合格，必须修复后重新验证。

**5a. 外部引用扫描**：对每个 `train.py` 执行以下检查：

```python
# 伪代码：自包含检查逻辑
import ast, re

def check_self_containment(train_py_path):
    errors = []
    source = open(train_py_path).read()
    tree = ast.parse(source)
    
    # 检查 1: 禁止 import 本地 .py 文件（只允许标准库和第三方库）
    LOCAL_MODULES = {"fe_e1", "fe_e2", "fe_e3", "fe_e4", "fe_e5",
                     "architecture_code_mlp", "architecture_code_lstm",
                     "architecture_code_tcn", "architecture_code_transformer",
                     "architecture_code_gcn", "architecture_code_gat",
                     "baseline_eval", "experiment_runner"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = getattr(node, 'module', None) or ''
            for alias in (node.names if hasattr(node, 'names') else []):
                if alias.name in LOCAL_MODULES:
                    errors.append(f"禁止 import 本地模块: {alias.name}")
    
    # 检查 2: 禁止未替换的占位符
    PLACEHOLDERS = re.findall(r'\{[A-Z_]+\}', source)
    KNOWN_PLACEHOLDERS = {'EXPERIMENT_REF', 'FE_REF', 'MODEL_REF', ...}  # 文档模板中的已知占位符
    for p in set(PLACEHOLDERS):
        if p not in KNOWN_PLACEHOLDERS:  # 排除文档注释中的占位符
            # 检查是否在实际代码行中（非注释行）
            for line_no, line in enumerate(source.split('\n'), 1):
                if p in line and not line.strip().startswith('#'):
                    errors.append(f"未替换占位符 {p} 在第 {line_no} 行")
    
    # 检查 3: 禁止硬编码的外部路径
    EXTERNAL_PATHS = ["lab/scripts/fe_e", "lab/scripts/architecture_code",
                      "lab/scripts/baseline_eval", "products/"]
    for line_no, line in enumerate(source.split('\n'), 1):
        if not line.strip().startswith('#'):  # 跳过注释
            for ext_path in EXTERNAL_PATHS:
                if ext_path in line and '"""' not in line:  # 排除文档字符串
                    errors.append(f"外部路径引用 '{ext_path}' 在第 {line_no} 行")
    
    return errors
```

**5b. 验证结果记录**：

| 实验目录 | 外部 import | 占位符残留 | 外部路径引用 | 结论 |
|---------|-----------|-----------|------------|------|
| exp_l1_xgb_e1/ | ✅ 无 | ✅ 无 | ✅ 无 | PASS |
| exp_l1_mlp_e1/ | ✅ 无 | ✅ 无 | ✅ 无 | PASS |
| ... | ... | ... | ... | ... |

**5c. 修复要求**：
- 外部 import → 将引用的代码物理复制到 train.py 中，删除 import 语句
- 占位符残留 → 用实际代码替换占位符
- 外部路径引用 → 删除或改为 config.json 中的相对路径（只引用同目录文件）

### Step 6: 生成训练代码清单

输出 `products/reports/training_code_manifest.md`，列出所有生成的代码包。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 训练脚本（当前层每个实验一个） | `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py` | lab |
| 训练代码清单 | `products/reports/training_code_manifest.md` | products |

## 闸门确认 (Gate Check)
- [ ] 当前层每个实验的 `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py` 已生成
- [ ] FE pipeline 已自包含内嵌：从 `lab/scripts/fe_e{N}.py` 提取的第三方 import、辅助函数/类、Pipeline 构建逻辑、fit/transform 逻辑已物理复制到 train.py 中
- [ ] DL 架构代码（若有）已自包含内嵌：nn.Module 类定义和 build_*_model() 工厂函数已从 `architecture_code_{model_id}.py` 提取并复制到 train.py
- [ ] 自包含验证 5a 通过：无 `import fe_e{N}` / `import architecture_code_*` 等本地模块引用、无硬编码外部路径（`lab/scripts/`、`products/`）、无运行时 exec/open 动态加载
- [ ] 训练路径已按模型类别正确选择（ML→fit-based / DL→epoch-loop with DataLoader + early stopping）
- [ ] `products/reports/training_code_manifest.md` 已生成，列出所有代码包
- [ ] 可进入下一 Workflow
