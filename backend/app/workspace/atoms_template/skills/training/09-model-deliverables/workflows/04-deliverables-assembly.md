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
   - 包含脚本路径（如 `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py`）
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

### Step 4: 交付物自检报告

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

### Step 5: 回退与修复流程

当自检发现 High 级缺陷时，必须按以下流程修复，禁止在缺陷未修复的情况下标记为"完成"。

#### 5.1 SHA256 不一致修复

| 场景 | 原因分析 | 修复步骤 |
|:---|:---|:---|
| 数据 SHA256 不匹配 | 数据文件被修改或路径指向错误文件 | 1. 确认 `input/raw/` 中文件未被改动；2. 重新计算 SHA256 并更新 model_card.json；3. 若数据确实变了，记录变更原因并回退到 Phase 1 重新切分 |
| 代码 SHA256 不匹配 | 代码文件在打包后被修改 | 1. 对比 `lab/scripts/exp_*/` 中源文件与 `products/models/model_v1/` 中副本；2. 用源文件覆盖副本；3. 重新计算 SHA256 并更新 model_card.json |
| DL 架构代码 SHA256 不匹配 | architecture_code_*.py 被修改 | 1. 用 `lab/scripts/architecture_code_{model_id}.py` 覆盖 model_v1 中的副本；2. 重新计算并更新 |

#### 5.2 模型加载失败修复

| 场景 | 原因分析 | 修复步骤 |
|:---|:---|:---|
| .pkl 无法加载 | pickle 版本不兼容或文件损坏 | 1. 检查 Python 版本是否一致；2. 从 `lab/experiments/exp_best/` 重新复制模型权重；3. 若仍失败，回退到 Phase 8 重新执行最优实验 |
| .pth 无法加载 | state_dict 键不匹配或架构代码变更 | 1. 确认 `architecture_code_{model_id}.py` 与训练时使用版本一致；2. 检查 model_state_dict 键名是否匹配；3. 若架构变更，必须回退到 Phase 4 重新设计架构 |
| feature_pipeline.pkl 无法加载 | sklearn 版本不兼容 | 1. 检查 scikit-learn 版本；2. 从最优实验代码包重新生成 pipeline；3. 若版本不兼容，锁定版本并重新执行 Phase 6 特征工程代码 |

#### 5.3 复现命令验证失败修复

| 场景 | 原因分析 | 修复步骤 |
|:---|:---|:---|
| 命令格式错误 | model_card.json 中 reproduction_command 字段不完整 | 1. 按格式要求补全：`python {script_path} --config {config_path} --seed {seed}`；2. 验证指向的文件存在 |
| 配置文件路径不存在 | 路径拼写错误或文件被移动 | 1. 确认 `config.json` 在 `products/models/model_v1/` 中存在；2. 更新 reproduction_command 中的路径 |
| 命令执行报错 | 依赖缺失或代码不完整 | 1. 检查 inference.py 是否包含所有 import；2. 检查 model_v1/ 中所有文件是否齐全；3. 若代码缺失，回退到 Phase 6/7 补充生成 |

#### 5.4 最优模型一致性检查失败修复

| 场景 | 原因分析 | 修复步骤 |
|:---|:---|:---|
| 实验 ID 不一致 | 复制了非最优模型 | 1. 重新从 experiment_log.csv 按主指标排序找最优；2. 用正确实验覆盖 model_v1/ 目录；3. 重新生成 model_card.json |
| 验证集指标不一致 | 读取了错误的指标字段 | 1. 确认从 metrics.json 中读取的是验证集指标（非训练集）；2. 更新 model_card.json 中的 performance 区块 |

#### 5.5 修复后重新验证

任何修复完成后，必须回到 Step 1 重新执行全部验证流程。修复次数记录到 `deliverables_readiness_report.md` 的"修复历史"区块：

```markdown
## 修复历史

| 轮次 | 缺陷项 | 修复动作 | 修复后验证结果 |
|:---|:---|:---|:---|
| 1 | ${item} | ${action} | 通过/仍失败 |
```

若同一缺陷连续修复 2 次仍不通过，停止修复并升级给用户处理。

## 3. 产出物

| 产出物 | 路径 | 类型 |
|:---|:---|:---|
| 所有交付物 | `products/` 目录 | products |
| 可复现性验证记录 | 写入 deliverables_readiness_report.md | products |
| 最优模型一致性确认 | 写入 deliverables_readiness_report.md | products |
| 交付物自检报告 | `products/reports/deliverables_readiness_report.md` | products |

## 闸门确认 (Gate Check)
- [ ] 交付物清单 10 项全部核对：`training_report.md` / `test_report.md` / `model_card.json` / `model.{pth,pkl}` / `feature_pipeline.pkl` / `experiment_plan.json` / `experiment_log.csv` / `inference.py` / `lab/scripts/exp_*/` 源代码 / `exp_best/` 完整
- [ ] 数据 SHA256 验证通过：train.csv / val.csv / test.csv 的 model_card.json 记录值与实际计算值一致
- [ ] 代码 SHA256 验证通过：4 个 .py 文件的 model_card.json 记录值与实际计算值一致
- [ ] reproduction_command 格式验证通过（含 python + 脚本路径 + --config + --seed），配置文件路径指向的文件存在
- [ ] 最优模型一致性检查 5 项通过：实验 ID / 模型名 / FE 策略 / 验证集主指标 / 超参数与 experiment_log.csv 一致
- [ ] `products/reports/deliverables_readiness_report.md` 已生成，含清单核对结果 + 可复现性验证结果 + 最优模型一致性结果 + 自检结论
- [ ] 若有 High 级缺陷：已按修复流程修复，修复历史已记录，同一缺陷未连续修复 2 次仍不通过
- [ ] 可进入下一 Workflow
