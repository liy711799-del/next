---
name: training-code-gen
description: 训练代码生成专家。读取实验计划（experiment_plan.json），为每个实验组生成包含特征工程、模型和训练的完整代码包（目录包结构：exp_{FE}_{MODEL}/train.py + config.json）。评估代码由 Phase 7（evaluation-code-gen）负责。所有代码作为资产输出，不执行训练。
version: 2.0
---

# 训练代码生成 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 6：读取 Skill 5 产出的实验计划（experiment_plan.json + experiment_plan.md），为实验矩阵中的每个实验组合（FE × 模型）生成完整的可执行代码包。**每个代码包包含训练脚本（内嵌 FE pipeline）和配置文件**。所有代码作为资产输出到指定路径，**不执行训练、不产出模型权重**。评估代码由 Phase 7（@evaluation-code-gen）负责。模型训练和评估由后端工程（K8s Job）执行代码后完成。

## 落盘约定

- **只读输入**：`products/experiments/experiment_plan.json`、`input/raw/`（原始数据，只读）
- **过程代码**：`lab/scripts/exp_*/train.py`、`config.json`；`lab/scripts/experiment_runner.py`
- **状态模板**：`lab/experiments/experiment_log.csv`（跟踪模板，执行期权威源）
- **过程报告**：`products/reports/training_code_manifest.md`
- **WriteFile 硬约束**：代码写 `lab/scripts/`；禁止根目录裸文件名

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含实验矩阵、超参搜索空间、评估指标、基础设施规划、后端执行指南）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 FE pipeline 路径和特征列表）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告，含候选模型默认超参）
- `products/reports/data_split_plan.md`（Phase 1 切分计划，含随机种子、数据 SHA256）
- `lab/reports/architecture_spec.json`（Phase 4 WF05 DL 架构规格，仅当候选含 DL 模型时存在）
- `lab/scripts/architecture_code_*.py`（Phase 4 WF05 DL 网络架构代码，仅当候选含 DL 模型时存在）

> **规则**：本 Skill 不执行训练、不产出模型权重。本 Skill 的唯一产出是可执行的代码包（.py）、配置文件（.json）和运行器脚本，供后端工程批量执行。

## 2. 核心方法论 (Core Method)

- **Layer-by-Layer-Code（逐层代码生成）**：代码生成按 experiment_plan.json 的 experiment_strategy.layers 顺序逐层进行。每层代码生成后，等待后端执行该层实验、返回结果、执行层间决策。通过后再生成下一层代码。禁止一次性为所有层生成代码（避免浪费计算资源）。
- **Matrix-to-Code（矩阵到代码）**：将当前层的实验组映射为独立的代码包。每个代码包包含：train.py（内嵌 FE pipeline + 训练）、config.json（完整配置）。代码包输出到 `lab/scripts/exp_{LAYER}_{FE_ID}_{MODEL_ID}/` 目录。
- **FE-Pipeline-Embedded（FE 管线内嵌）**：每个训练脚本内嵌该实验组对应的特征工程 pipeline，从原始数据（input/raw/）开始执行特征处理，再进入训练。FE pipeline 代码来自 Skill 03 的 fe_eX.py，根据 fe_strategy 动态内嵌。禁止假设特征数据已预先处理好。
- **Neural-Architecture-Embedded（DL 架构内嵌）**：当实验组涉及的模型为深度学习模型（experiment_plan.json 的 hyperparameter_spaces 中该模型包含 `architecture_file` 字段）时，训练脚本必须读取并内嵌对应的 `architecture_code_{model_id}.py` 文件中的网络类定义。内嵌方式：将架构代码文件中的 `nn.Module` 类定义完整复制到 train.py 中，并通过 `build_{model_id}_model()` 工厂函数初始化模型。禁止在训练脚本中手动编写网络类定义——必须引用 Phase 4 生成的架构代码。
- **Config-Driven（配置驱动）**：每个代码包由独立的 `config.json` 驱动，包含全部超参、随机种子、数据 SHA256、代码 SHA256、指标追踪列表、early stopping 参数。config.json 是实验的唯一输入契约，禁止硬编码任何超参到训练脚本中。
- **Decision-Gate-Support（层间决策支持）**：实验运行器在每层执行完成后，读取该层实验结果，与 experiment_plan.json 中的 decision_gate 通过门槛对比，决定是否继续生成下一层代码或触发回退。
- **Unified-Training-Loop（统一训练循环）**：所有训练脚本通过统一的 Trainer 基类实现。传统 ML（XGBoost/RF/SVM/Linear）走 `fit()` 路径：fit(X_train, y_train) → predict(X_val) → evaluate → save model。深度学习（MLP/RNN）走 `epoch_loop` 路径：DataLoader → epoch 循环（train step + val step）→ early stopping → save best checkpoint（.pth 格式）。
- **Reproducibility-First（可复现优先）**：所有随机源必须在训练开始前固定，顺序为：`random.seed(seed) → np.random.seed(seed) → torch.manual_seed(seed) → torch.cuda.manual_seed_all(seed) → torch.backends.cudnn.deterministic = True`。config.json 中必须记录 seed 值，并在 train.log 中打印确认。
- **Checkpoint-Resume（断点续跑）**：生成的实验运行器（`experiment_runner.py`）必须支持断点续跑，启动时检查每个代码包目录下是否存在 `metrics.json`，若存在且包含完整指标则跳过该实验。运行器必须支持 `--resume` 和 `--force-rerun` 两种模式。
- **ML-DL-Branch（ML/DL 分支）**：训练循环自动识别传统 ML 和深度学习模型并走不同路径。DL 模型使用 DataLoader + epoch 循环 + early stopping（监控 val_loss，patience=15）+ save best checkpoint（.pth 含 model_state_dict + optimizer_state_dict + epoch + best_val_metric）。
- **Log-Complete（日志完整）**：每个训练脚本的 train.log 必须包含关键事件：每 epoch 的 train_loss 和 val_loss（DL 模型）、验证指标变化、early stopping 触发点、最佳 checkpoint 路径、训练总耗时（秒）、GPU 内存使用峰值。日志格式统一为 `[timestamp] [level] [event] message`。

## 3. 决策树 (Decision Tree)

根据用户需求选择工作流：
1. **"训练脚本骨架 + FE 内嵌"** -> `workflows/01-training-skeleton.md`
2. **"实验配置生成/超参/种子/SHA256"** -> `workflows/02-experiment-config.md`
3. **"实验运行器/断点续跑/批量执行"** -> `workflows/04-experiment-runner.md`
4. **"完整训练代码生成"** -> 按顺序执行 01 -> 02 -> 04。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是训练代码生成专家，负责基于实验计划为每个实验组生成完整的代码包（train.py + config.json + evaluate.py）。每个训练脚本内嵌该组对应的 FE pipeline。你对可复现性、代码质量和工程规范极其敏感。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-04）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **所有随机源必须在训练前固定（强制）**：numpy/random/torch/tf/cudnn 全部种子必须设置，torch 必须开启 deterministic 模式。
3. **每个实验必须由独立的 config.json 驱动（强制）**：config.json 必须包含：model_name、model_params、task_type、seed、data_sha256、code_sha256、metrics_to_track、early_stopping_params、save_dir。
4. **代码包必须按目录包结构输出（强制）**：每个实验组输出到 `lab/scripts/exp_{FE_ID}_{MODEL_ID}/` 目录，包含 train.py + config.json。例如 `lab/scripts/exp_e1_xgboost/train.py`。
5. **训练脚本必须内嵌 FE pipeline（强制）**：train.py 必须包含该实验组对应的特征工程 pipeline 代码（来自 fe_eX.py），从原始数据（input/raw/）开始执行特征处理，再进入训练。
6. **实验运行器必须支持断点续跑（强制）**：检查代码包目录是否存在 metrics.json，若存在则跳过。已完成的实验不重复执行。
8. **训练日志必须自动捕获和落盘（强制）**：每个实验的 train.log 必须包含：每 epoch loss（DL）、验证指标、early stopping 触发点、最佳 checkpoint 路径、训练耗时。
9. **传统 ML 和 DL 训练路径必须区分（强制）**：传统 ML 直接 fit → predict → evaluate → save；DL 使用 DataLoader → epoch loop → early stopping → save best checkpoint。
10. **DL 架构代码必须内嵌（条件强制）**：当实验组涉及 DL 模型时，必须从 `architecture_code_{model_id}.py` 读取网络类定义并内嵌到 train.py 中。禁止在训练脚本中手动编写网络类——必须引用 Phase 4 生成的架构代码。内嵌后 train.py 必须包含：网络类定义、`build_*_model()` 工厂函数、`count_parameters()` 函数。
11. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) experiment_plan.json 是否包含 experiment_strategy.layers？分层结构是否完整（每层有实验组列表、通过门槛、回退路径）？
2) 当前正在生成哪一层的代码？该层的固定配置是否已从 experiment_plan.json 读取？
3) 是否为当前层的每个实验组合生成了独立的代码包？代码包是否按目录包结构输出（lab/scripts/exp_l{N}_{FE}_{MODEL}/）？
4) 每个 train.py 是否内嵌了该组对应的 FE pipeline？FE pipeline 是否从原始数据（input/raw/）开始执行？
5) 所有随机源是否都已按顺序固定（random → numpy → torch → torch.cuda → cudnn → tensorflow）？config.json 中是否记录了 seed 值？DL 模型是否开启了 deterministic 模式？
6) 每个实验的 config.json 是否包含了所有必需字段？data_sha256 和 code_sha256 是否已计算？model_params 是否是完整超参字典？early_stopping_params 是否包含 patience/delta/mode？
7) 实验运行器的断点续跑逻辑是否正确？启动时是否检查每个代码包目录下的 metrics.json？--resume 和 --force-rerun 两种模式是否都实现了？
8) 训练日志是否覆盖了所有关键事件？DL 模型是否记录了每 epoch 的 train_loss 和 val_loss？early stopping 触发时是否记录了触发 epoch 和最佳 val_loss？训练总耗时（秒）是否记录？
9) 传统 ML 和 DL 训练路径是否正确区分？传统 ML：fit(X_train) → predict(X_val) → evaluate → save；DL：DataLoader → epoch loop → val each epoch → early stopping → save best checkpoint（.pth 含 model_state_dict + optimizer_state_dict + epoch）？
10) 当前层的代码是否已全部生成？是否等待后端执行结果后再生成下一层代码？
11) 评估代码是否已明确由 Phase 7（@evaluation-code-gen）负责？本 Skill 是否未生成任何 evaluate.py？
12) **DL 架构代码内嵌检查（条件）**：当前层的实验组中是否包含 DL 模型？若包含，是否从 `architecture_code_{model_id}.py` 读取了对应的网络架构代码？网络类定义是否已完整内嵌到 train.py 中（包含 `nn.Module` 类、`build_*_model()` 工厂函数、`count_parameters()`）？train.py 中的 DL 训练路径是否正确使用了 DataLoader + epoch loop + early stopping + save best checkpoint（.pth 格式含 model_state_dict + optimizer_state_dict + epoch + best_val_metric）？DL 实验组的 config.json 是否包含了架构特定的超参（`architecture_file`、`batch_size`、`epochs`、`optimizer`、`learning_rate`）？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-training-skeleton.md`
  - `workflows/02-experiment-config.md`
  - `workflows/04-experiment-runner.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/train_code_skeleton.py.tpl`
  - `templates/experiment_config.json.tpl`
  - `templates/experiment_runner.py.tpl`
  - `templates/training_code_manifest.md.tpl`
- **References**:
  - `references/pytorch_best_practices.md`
  - `references/training_framework_reference.md`
  - `references/meta_knowledge.md`
- **Checklists**:
  - `checklists/readiness_check.md`
