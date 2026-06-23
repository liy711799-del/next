---
name: training-code-gen
description: 训练代码生成专家。读取实验计划（experiment_plan.json），为每个实验组生成包含特征工程、模型和训练的完整代码包（目录包结构：exp_l{N}_{变量值缩写}/train.py + config.json）。评估代码由 Phase 7（evaluation-code-gen）负责。所有代码作为资产输出，不执行训练。
version: 2.0
---

# 训练代码生成 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 6：读取 Skill 5 产出的实验计划（experiment_plan.json + experiment_plan.md），为实验矩阵中的每个实验组合（FE × 模型）生成完整的可执行代码包。**每个代码包包含训练脚本（内嵌 FE pipeline）和配置文件**。所有代码作为资产输出到指定路径，**不执行训练、不产出模型权重**。评估代码由 Phase 7（@evaluation-code-gen）负责。模型训练和评估由后端工程（K8s Job）执行代码后完成。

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
- **Matrix-to-Code（矩阵到代码）**：将当前层的实验组映射为独立的代码包。每个代码包包含：train.py（内嵌 FE pipeline + 训练）、config.json（完整配置）。代码包输出到 `lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/` 目录。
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
3. **"实验运行器/断点续跑/批量执行"** -> `workflows/03-experiment-runner.md`
4. **"完整训练代码生成"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是训练代码生成专家，负责基于实验计划为每个实验组生成完整的代码包（train.py + config.json + evaluate.py）。每个训练脚本内嵌该组对应的 FE pipeline。你对可复现性、代码质量和工程规范极其敏感。
</role>

<rule>
1. **执行前确认（强制）**：执行本 Skill 前需向用户确认将执行的 Workflow 列表和主要产出物路径。
2. **所有随机源必须在训练前固定（强制）**：numpy/random/torch/tf/cudnn 全部种子必须设置，torch 必须开启 deterministic 模式。
3. **每个实验必须由独立的 config.json 驱动（强制）**：config.json 必须包含：model_name、model_params、task_type、seed、data_sha256、code_sha256、metrics_to_track、early_stopping_params、save_dir。
4. **代码包必须按目录包结构输出（强制）**：每个实验组输出到 `lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/` 目录，包含 train.py + config.json。例如 `lab/scripts/exp_l1_xgb_e1/train.py`。
5. **训练脚本必须内嵌 FE pipeline（强制）**：train.py 必须包含该实验组对应的特征工程 pipeline 代码（来自 fe_eX.py），从原始数据（input/raw/）开始执行特征处理，再进入训练。
5.1. **自包含铁律（强制）**：每个实验目录内的 train.py 必须能独立运行，禁止 import 同目录之外的任何本地 .py 文件。具体禁止：`from fe_eX import ...`（FE 代码必须物理复制到 train.py 中）、`from architecture_code_xxx import ...`（DL 类定义必须物理复制到 train.py 中）、`sys.path.append("lab/scripts")`（路径 hack）、`exec(open("products/...").read())`（动态执行）。运行时只允许 import 第三方库和读取同目录文件（config.json / output/）。config.json 中禁止存储外部路径（旧版 `architecture_file` 字段已废弃，改为 `architecture_inlined: true`）。代码生成完成后必须执行自包含验证（WF01 Step 5），扫描每个 train.py 确认无外部引用。
6. **实验运行器必须支持断点续跑（强制）**：检查代码包目录是否存在 metrics.json，若存在则跳过。已完成的实验不重复执行。
8. **训练日志必须自动捕获和落盘（强制）**：每个实验的 train.log 必须包含：每 epoch loss（DL）、验证指标、early stopping 触发点、最佳 checkpoint 路径、训练耗时。
9. **传统 ML 和 DL 训练路径必须区分（强制）**：传统 ML 直接 fit → predict → evaluate → save；DL 使用 DataLoader → epoch loop → early stopping → save best checkpoint。
10. **DL 架构代码必须内嵌（条件强制）**：当实验组涉及 DL 模型时，必须从 `architecture_code_{model_id}.py` 读取网络类定义并内嵌到 train.py 中。禁止在训练脚本中手动编写网络类——必须引用 Phase 4 生成的架构代码。内嵌后 train.py 必须包含：网络类定义、`build_*_model()` 工厂函数、`count_parameters()` 函数。
11. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
12. **同目录模块允许（强制）**：自包含约束的范围是**实验目录**（`exp_l{N}_{FE}_{MODEL}/`），不是单个文件。同一实验目录内的 `.py` 文件之间可以互相 import（如 `train.py` 可以 `from fe_pipeline import apply_fe`）。**禁止的是跨实验目录引用**（如引用 `lab/scripts/fe_e1.py` 或 `lab/scripts/architecture_code_mlp.py`）。当一个函数/类在多个地方使用时，应提取到同目录的工具文件中（如 `utils.py`），而不是在每个脚本中重复代码。
13. **当前层约束（强制）**：必须从 `experiment_plan.json` 中读取当前正在执行的层
    （由 orchestrator 状态中的 `current_layer` 决定），只为该层生成代码。
    代码包目录命名必须包含层 ID：`lab/scripts/exp_l{layer_id}_{FE_ID}_{MODEL_ID}/`。
    具体模型名由任务类型、数据规模、数据模态动态决定（参考 `model_pool.selection_rules`），不是固定列表。
14. **逐层生成自检（强制）**：生成代码前必须执行以下检查：
    a. 读取 `lab/.orchestrator_state.json`，确认 `current_layer` 存在且有效
    b. 如果 `current_layer` 不存在或为 null，拒绝生成并报错："必须通过 Orchestrator 调用，不可单独执行"
    c. 如果 Layer_N > 1，检查 `lab/experiments/layer_{N-1}_decision.json` 是否存在且 `status == "pass"`；不满足则拒绝生成
    d. 仅生成 `current_layer` 对应的实验组代码，禁止一次性生成多层代码
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 每个 train.py 是否内嵌了该组对应的 FE pipeline？FE pipeline 是否从原始数据（input/raw/）开始执行？
2) 所有随机源是否都已按顺序固定（random → numpy → torch → torch.cuda → cudnn → tensorflow）？config.json 中是否记录了 seed 值？DL 模型是否开启了 deterministic 模式？
3) 每个实验的 config.json 是否包含了所有必需字段？data_sha256 和 code_sha256 是否已计算？model_params 是否是完整超参字典？early_stopping_params 是否包含 patience/delta/mode？
4) 传统 ML 和 DL 训练路径是否正确区分？传统 ML：fit(X_train) → predict(X_val) → evaluate → save；DL：DataLoader → epoch loop → val each epoch → early stopping → save best checkpoint（.pth 含 model_state_dict + optimizer_state_dict + epoch）？
5) **自包含检查（强制）**：每个 train.py 是否通过自包含验证？禁止 `from fe_eX import`、`from architecture_code_xxx import`、`sys.path.append("lab/")`、`open("products/...")` 等外部引用。config.json 中是否无 `architecture_file`（已废弃）和 `fe_pipeline_path`（已废弃）字段？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-training-skeleton.md`
  - `workflows/02-experiment-config.md`
  - `workflows/03-experiment-runner.md`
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
