# Workflow 04: 交付物汇总与复现性验证

## 1. 目标
汇总所有交付物，验证可复现性，确保交付完整。回答"所有产物是否齐全、是否可以复现、是否达到交付标准"。

## 前置依赖

- `products/reports/training_report.md`（训练报告）
- `products/reports/test_report.md`（测试报告）
- `products/models/model_v1/` 目录（模型卡片 + 权重 + 管道 + 配置 + 推理脚本）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- `lab/experiments/experiment_log.csv`（后端实验执行日志）
- `lab/experiments/exp_best/`（最优实验目录）

## 2. 详细步骤

### Step 1: 交付物清单核对

逐项核对以下产物是否存在且内容完整：

| # | 产物 | 路径 | 检查项 | 状态 |
|:---|:---|:---|:---|:---|
| 1 | 训练报告 | `products/reports/training_report.md` | 十大章节完整、Loss 曲线已嵌入 | ☐ |
| 2 | 测试报告 | `products/reports/test_report.md` | 三列对比、基线对比、置信区间、可部署性评估 | ☐ |
| 3 | 模型卡片 | `products/models/model_v1/model_card.json` | 五大区块 + limitations | ☐ |
| 4 | 模型权重 | `products/models/model_v1/model.{pth,pkl}` | 可加载（尝试 load） | ☐ |
| 5 | 特征管道 | `products/models/model_v1/feature_pipeline.pkl` | 可加载（尝试 load + transform 样例） | ☐ |
| 6 | 实验计划 | `products/experiments/experiment_plan.json` | FE×模型矩阵完整 | ☐ |
| 7 | 实验日志 | `lab/experiments/experiment_log.csv` | 所有实验记录完整 | ☐ |
| 8 | 推理脚本 | `products/models/model_v1/inference.py` | 可独立运行（语法检查） | ☐ |
| 9 | 源代码 | `lab/scripts/exp_*/`（代码包）+ `lab/scripts/experiment_runner.py` | 可加载（语法检查） | ☐ |
| 10 | 最优实验产出 | `lab/experiments/exp_best/`（metrics.json + 模型权重 + eval/） | 内容完整 | ☐ |

### Step 2: 可复现性验证

#### 2.1 数据 SHA256 验证

1. 从 model_card.json 读取 `reproducibility.data_sha256`
2. 从原始数据文件计算实际 SHA256
3. 两者比对，必须完全一致

**比对表**：

| 数据文件 | model_card.json 中的 SHA256 | 实际计算 SHA256 | 一致? |
|:---|:---|:---|:---|
| train.csv | ${card_sha_train} | ${actual_sha_train} | ☐ |
| val.csv | ${card_sha_val} | ${actual_sha_val} | ☐ |
| test.csv | ${card_sha_test} | ${actual_sha_test} | ☐ |

#### 2.2 代码 SHA256 验证

计算最优实验代码包中 4 个 .py 文件的 SHA256，与 model_card.json 中的 code_sha256 比对：

| 代码文件 | model_card.json 中的 SHA256 | 实际计算 SHA256 | 一致? |
|:---|:---|:---|:---|
| train.py | ${card_sha_train} | ${actual_sha_train} | ☐ |
| evaluate.py | ${card_sha_eval} | ${actual_sha_eval} | ☐ |
| shap_analysis.py | ${card_sha_shap} | ${actual_sha_shap} | ☐ |
| uncertainty_analysis.py | ${card_sha_unc} | ${actual_sha_unc} | ☐ |

#### 2.3 复现命令格式验证

1. 从 model_card.json 提取 `reproduction_command`
2. 验证命令格式：
   - 包含 `python` 可执行文件
   - 包含脚本路径（如 `lab/scripts/exp_{FE}_{MODEL}/train.py`）
   - 包含 `--config` 参数和配置文件路径
   - 包含 `--seed` 参数和种子值
3. 验证配置文件路径指向的文件存在

### Step 3: 最优模型一致性检查

1. 从 `lab/experiments/experiment_log.csv` 中找出验证集最优实验（按主指标排序）
2. 从 `model_card.json` 中读取 `experiment.exp_id`
3. 两者比对，必须一致

**一致性检查表**：

| 检查项 | 实验日志中的最优 | 模型卡片中的 | 一致? |
|:---|:---|:---|:---|
| 实验 ID | ${log_best_exp} | ${card_exp} | ☐ |
| 模型名 | ${log_model} | ${card_model} | ☐ |
| FE 策略 | ${log_fe} | ${card_fe} | ☐ |
| 验证集主指标 | ${log_metric} | ${card_metric} | ☐ |
| 超参数 | ${log_hparams} | ${card_hparams} | ☐ |

如不一致，需排查原因并记录到自检报告中。

### Step 4: 实验日志归档（复制，非移动）

1. 读取 `lab/experiments/experiment_log.csv`（执行期权威源）
2. 将完整内容**复制**写入 `products/experiments/experiment_log.csv`（交付归档副本）
3. 不得直接 WriteFile 到 `products/experiments/experiment_log.csv` 而跳过 lab 源

### Step 5: 交付物自检报告

生成 `products/reports/deliverables_readiness_report.md`，包含：

1. **交付物清单核对结果**：每项产物的状态（通过/缺失/不完整）
2. **可复现性验证结果**：SHA256 一致性（数据 3 个 + 代码 4 个）、复现命令格式验证
3. **最优模型一致性结果**：实验日志 vs 模型卡片（5 项检查）
4. **自检结论**：
   - 通过：所有交付物齐全、SHA256 一致、复现命令可用
   - 需返工：列出具体的缺失项/不一致项 + 严重程度 + 修复建议

**自检结论格式**：

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 训练报告 | 通过/需返工 | ${issue} | High/Med/Low | ${fix} |
| 测试报告 | 通过/需返工 | ${issue} | High/Med/Low | ${fix} |
| 模型卡片 | 通过/需返工 | ${issue} | High/Med/Low | ${fix} |
| 数据 SHA256 | 一致/不一致 | ${issue} | High | ${fix} |
| 代码 SHA256 | 一致/不一致 | ${issue} | High | ${fix} |
| 复现命令 | 可用/不可用 | ${issue} | High | ${fix} |
| 最优模型一致性 | 一致/不一致 | ${issue} | High | ${fix} |

## 3. 产出物

| 产出物 | 路径 | 类型 |
|:---|:---|:---|
| 所有交付物 | `products/` 目录 | products |
| 可复现性验证记录 | 写入 `products/reports/deliverables_readiness_report.md` | products |
| 最优模型一致性确认 | 写入 `products/reports/deliverables_readiness_report.md` | products |
| 交付物自检报告 | `products/reports/deliverables_readiness_report.md` | products |

## 闸门（Skill 完成确认）

在宣布本 skill 完成前，必须逐项确认所有交付物齐全并追加"确认记录"（日期/确认人/结论/疑点与后续动作）。最少确认：

- **交付物清单全部打勾**：training_report.md、test_report.md、model_card.json、model weights、feature_pipeline.pkl、config.json、inference.py、experiment_plan.json、experiment_log.csv、最优实验产出均已存在且内容完整。
- 数据 SHA256 与原始数据文件一致（train/val/test 三个文件逐一比对）。
- 代码 SHA256 与最优实验代码包中 4 个 .py 文件一致（train.py + evaluate.py + shap_analysis.py + uncertainty_analysis.py）。
- reproduction_command 格式正确且可直接运行（包含 python + 脚本路径 + --config + --seed）。
- 实验日志中的最优模型 = 模型卡片中的模型，一致性确认（实验 ID、模型名、FE 策略、验证集指标、超参数五者一致）。
- 交付物自检报告已生成，结论为"通过"。如有"需返工"项，严重程度为 High 的必须修复后重新确认。
