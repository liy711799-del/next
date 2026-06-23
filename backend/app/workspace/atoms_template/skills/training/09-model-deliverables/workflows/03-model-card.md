# Workflow 03: 模型卡片与版本目录生成

## 1. 目标
生成完整的模型卡片 JSON 和模型版本目录，确保推理时可复现。回答"要复现这个模型需要什么、怎么运行"。

## 前置依赖

- `products/reports/training_report.md`（训练报告）
- `products/reports/test_report.md`（测试报告）
- `lab/experiments/exp_best/` 目录（最优实验目录：含模型权重、config.json、feature_pipeline.pkl）
- `lab/experiments/exp_best/eval/test_metrics.json`（测试集评估结果）
- `lab/experiments/exp_best/eval/baseline_metrics.json`（基线评估结果）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/`（最优实验代码包目录）

## 2. 详细步骤

### Step 1: 模型卡片生成

使用 `templates/model_card.json.tpl`，填充五大区块：

#### 1.1 data 区块

| 字段 | 值 | 来源 |
|:---|:---|:---|
| source | 数据来源描述 | data_profile_report.md |
| sha256 | 原始数据 SHA256（train/val/test） | experiment_plan.json data_sha256 |
| n_samples | 总样本数 | data_split_plan.md |
| n_features | 最终特征数（FE 后） | fe_report.md 策略卡片 |
| split | train/val/test 数量和比例 | data_split_plan.md |

#### 1.2 preprocessing 区块

| 字段 | 值 | 来源 |
|:---|:---|:---|
| missing_values | 缺失值处理策略摘要 | training_report.md 预处理摘要 |
| outliers | 离群值处理方法 | training_report.md 预处理摘要 |
| normalization | 标准化/归一化方法 | training_report.md 预处理摘要 |
| feature_pipeline | 管道文件名（固定：feature_pipeline.pkl） | lab/experiments/exp_best/ |

#### 1.3 model 区块

| 字段 | 值 | 来源 |
|:---|:---|:---|
| architecture | 模型架构名 | exp_best/config.json model_name |
| hyperparameters | 完整超参字典 | exp_best/config.json model_params |
| training_config | 优化器/学习率/batch_size/epochs/损失函数/early stopping | exp_best/config.json |
| framework | sklearn/xgboost/lightgbm/pytorch/tensorflow | 模型类型推断 |
| seed | 随机种子 | exp_best/config.json seed |

#### 1.4 performance 区块

| 字段 | 值 | 来源 |
|:---|:---|:---|
| validation | 验证集指标字典 | exp_best/metrics.json val_metrics |
| test | 测试集指标字典 | exp_best/eval/test_metrics.json test_metrics |
| baseline | 基线指标字典 | exp_best/eval/baseline_metrics.json |

#### 1.5 reproducibility 区块

| 字段 | 值 | 来源 |
|:---|:---|:---|
| seed | 随机种子 | exp_best/config.json |
| data_sha256 | 数据文件 SHA256 | experiment_plan.json data_sha256 |
| code_sha256 | 最优实验代码包中 4 个 .py 文件的 SHA256 | 实时计算 |
| python_version | Python 版本（如 "3.11.5"） | `sys.version` |
| reproduction_command | 可直接复制运行的完整命令 | 拼装 |

**code_sha256 计算**：
对最优实验代码包中以下 4 个文件分别计算 SHA256：
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py`
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/evaluate.py`
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/shap_analysis.py`
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/uncertainty_analysis.py`

**reproduction_command 格式**：
```bash
python lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py --config lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json --seed 42
```

### Step 2: limitations 描述

诚实描述模型的局限性，至少 2 条：

| 类别 | 示例 | 必须填写 |
|:---|:---|:---|
| 数据覆盖范围 | "训练数据仅覆盖 X 场景，Y 场景未经测试" | ☐ |
| 外推能力 | "超出训练范围 [min, max] 的特征值可能导致预测失真" | ☐ |
| 特定场景表现 | "对稀有类别（占比 < 1%）的预测置信度低" | ☐ |
| 计算资源需求 | "推理需要 GPU，纯 CPU 环境延迟 > 1s" | ☐ |
| 数据依赖 | "推理时输入数据必须包含 [特征列表]，否则预测不可靠" | ☐ |
| 不确定性 | "Bootstrap 95% CI 宽度为 X，指标估计存在不确定性" | ☐ |

### Step 3: 模型版本目录组装

创建 `products/models/model_v1/` 目录，包含以下文件：

| 文件 | 来源 | 说明 |
|:---|:---|:---|
| `model.pkl` 或 `model.pth` | 从 lab/experiments/exp_best/ 复制 | 模型权重 |
| `model_card.json` | Step 1 生成 | 模型卡片 |
| `feature_pipeline.pkl` | 从 lab/experiments/exp_best/ 复制 | 推理时复现特征变换 |
| `config.json` | 从 lab/experiments/exp_best/ 复制 | 完整超参 + 随机种子 |
| `inference.py` | 从 templates/inference.py.tpl 生成 | 独立推理脚本 |

### Step 4: reproduction_command 验证

1. 从 model_card.json 中提取 `reproduction_command`
2. 确认该命令的格式正确（包含 --config 和 --seed 参数）
3. 确认 config.json 路径指向的文件存在
4. 确认 Python 版本信息正确

**验证检查表**：

| 检查项 | 要求 | 验证结果 |
|:---|:---|:---|
| 命令格式 | 包含 `python` + 脚本路径 + `--config` + `--seed` | ☐ |
| config 路径 | 路径指向的文件存在 | ☐ |
| Python 版本 | 格式为 "major.minor.patch" | ☐ |
| 数据 SHA256 | 与原始数据文件计算结果一致 | ☐ |
| 代码 SHA256 | 与最优实验代码包中 4 个 .py 文件计算结果一致 | ☐ |

## 3. 产出物

| 产出物 | 路径 | 类型 |
|:---|:---|:---|
| 模型卡片 | `products/models/model_v1/model_card.json` | products |
| 模型权重 | `products/models/model_v1/model.{pkl,pth}` | products |
| 特征管道 | `products/models/model_v1/feature_pipeline.pkl` | products |
| 完整配置 | `products/models/model_v1/config.json` | products |
| 推理脚本 | `products/models/model_v1/inference.py` | products |

## 闸门确认 (Gate Check)
- [ ] `products/models/model_v1/model_card.json` 已生成，五大区块完整：data（来源/SHA256/样本数/特征数/切分）、preprocessing（缺失值/离群值/标准化/管道文件名）、model（架构/超参/训练配置/框架/种子）、performance（验证集/测试集/基线指标）、reproducibility（种子/数据 SHA256/代码 SHA256/Python 版本/复现命令）
- [ ] `products/models/model_v1/model.{pkl,pth}` 模型权重已复制，可加载
- [ ] `products/models/model_v1/feature_pipeline.pkl` 已复制，可加载
- [ ] `products/models/model_v1/config.json` 已复制，含完整超参和随机种子
- [ ] `products/models/model_v1/inference.py` 已生成，可独立运行
- [ ] limitations 描述 >= 2 条（覆盖数据范围/外推能力/特定场景/计算资源/数据依赖/不确定性中至少 2 类）
- [ ] reproduction_command 格式验证通过（含 python + 脚本路径 + --config + --seed），config 路径指向的文件存在
- [ ] 代码 SHA256 已对 4 个文件（train.py / evaluate.py / shap_analysis.py / uncertainty_analysis.py）分别计算并填入
- [ ] 可进入下一 Workflow
