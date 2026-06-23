---
name: model-deliverables
description: 最终产物交付。汇总所有实验结果，生成训练报告/测试报告/模型卡片（JSON）/模型版本目录，复制最优模型到 products，确保 100% 可复现。
version: 2.0
---

# Model Deliverables — 最终产物交付 (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 9：将全部实验结果（由 Phase 8 Workflow Packager 提交到 LaunchPad 执行后产出）汇总为标准化的交付产物，确保 100% 可复现和可部署。

## 落盘约定

- **输入（只读）**：`lab/experiments/{exp_id}/`、`lab/experiments/experiment_log.csv`、`products/experiments/experiment_plan.json`
- **最终交付**：`products/reports/training_report.md`、`products/reports/test_report.md`、`products/reports/deliverables_readiness_report.md`、`products/models/model_v1/`（权重、config、pipeline、inference.py、model_card.json）
- **实验日志双路径（强制）**：
  - **执行期**（Phase 6–8）：只读写 `lab/experiments/experiment_log.csv`
  - **交付期**（Workflow 04 组装）：将完整日志**复制**到 `products/experiments/experiment_log.csv`（与 `experiment_plan.json` 并列归档）；自检报告校验交付副本
- **WriteFile 硬约束**：禁止 `output/` 裸前缀；禁止根目录裸文件名（如 `training_report.md`）；所有 WriteFile 必须使用上表完整路径

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `lab/experiments/exp_XXX/`（Phase 8 Workflow Packager 提交 LaunchPad 执行后产出的实验结果：metrics.json、模型权重、train.log）
- `lab/experiments/exp_XXX/eval/`（Phase 8 Workflow Packager 提交 LaunchPad 执行后产出的评估结果：test_metrics.json、SHAP 图表、不确定性分析结果）
- `lab/experiments/layer_*_decision.json`（Phase 8 各层决策结果）
- `lab/experiments/experiment_log.csv`（Phase 8 实验执行日志）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- 最优模型配置及 checkpoints

> **规则**：本 Skill 不做实验设计或代码生成，只负责将已有产物汇总为标准交付格式。

## 2. 核心方法论 (Core Method)

- **Report-Complete（报告完整）**：训练报告/测试报告/模型卡片三大交付物缺一不可，每个报告有严格的章节要求。训练报告必须覆盖：数据概况（样本数/特征数/SHA256/切分比例）、预处理摘要（缺失值/离群值/标准化策略）、模型配置（架构/超参/训练配置）、训练过程（Loss 曲线/early stopping 事件）、验证集表现（多指标对比/基线对比）、实验路径回顾（FE 策略→模型选型→训练改善轨迹）、关键发现（Top-3 数值驱动结论）、风险与限制。测试报告必须覆盖：测试数据描述、质量检查、三列对比（Train/Val/Test）、基线对比、错误案例分析（Top-5）、置信区间（Bootstrap 1000 resamples）、可部署性评估。
- **Three-Column-Comparison（三列对比）**：测试报告必须同时展示训练集/验证集/测试集三套指标对比，并计算 Gap 值。回归：RMSE/MAE/R² 三列 + Train-Test Gap + Val-Test Gap；分类：AUC/F1/Accuracy 三列 + Gap。泛化判定：Val-Test Gap < 0.05 → 泛化良好；0.05-0.10 → 泛化可接受；> 0.10 → 可能过拟合或不稳定。Gap 分析必须给出具体数值和判定结论，不得模糊描述。
- **Model-Card-Standard（模型卡片规范）**：model_card.json 必须完整填写五大区块。data 区块：source（数据来源描述）、sha256（train/val/test 数据 SHA256）、n_samples（总样本数）、n_features（最终特征数）、split（train/val/test 数量和比例）；preprocessing 区块：missing_values/outliers/normalization/feature_pipeline；model 区块：architecture/hyperparameters/training_config/framework/seed；performance 区块：validation/test/baseline 三套指标；reproducibility 区块：seed/data_sha256/code_sha256/python_version/reproduction_command。
- **Reproducibility-Verified（可复现验证）**：交付物自检时必须验证可复现性。数据 SHA256：从 model_card.json 读取 data_sha256，与原始数据文件（train.csv/val.csv/test.csv）重新计算的 SHA256 逐一比对，必须完全一致。代码 SHA256：计算最优实验代码包（`lab/scripts/exp_{FE}_{MODEL}/`）中 train.py + evaluate.py + shap_analysis.py + uncertainty_analysis.py 的 SHA256，与 model_card.json 中的 code_sha256 比对。若最优模型为 DL 模型，还需将 `architecture_code_{model_id}.py` 的 SHA256 纳入代码 SHA256 计算。复现命令验证：从 model_card.json 提取 reproduction_command，验证命令格式正确（包含 python + 脚本路径 + --config + --seed），配置文件路径指向的文件存在。
- **Best-Model-Packaged（最优模型打包）**：从 experiment_log.csv 中按验证集主指标排序找出最优实验，将其模型权重 + 特征管道 + 配置文件完整打包到 `products/models/model_v1/`。必须包含：model.pkl/pth（权重文件，DL 模型为 .pth 格式）、model_card.json（模型卡片）、feature_pipeline.pkl（推理时复现特征变换）、config.json（完整超参+种子）、inference.py（独立推理脚本）。若最优模型为 DL 模型，还需包含：`architecture_code_{model_id}.py`（网络架构代码副本）、`architecture_spec.json`（架构规格副本）。打包后必须验证：尝试加载 model 文件和 pipeline 文件，运行 inference.py 语法检查。
- **Limitation-Honest（局限性诚实描述）**：局限性描述必须具体且诚实，不得回避潜在部署风险。至少包含 2 条，覆盖以下类别：数据覆盖范围（"训练数据仅覆盖 X 场景，Y 场景未经测试"）、外推能力（"超出训练范围 [min, max] 的特征值可能导致预测失真"）、特定场景表现（"对稀有类别（占比 < 1%）的预测置信度低"）、计算资源需求（"推理需要 GPU，纯 CPU 环境延迟 > 1s"）、数据依赖（"推理时输入数据必须包含 [特征列表]，否则预测不可靠"）。禁止使用"模型可能在某些情况下表现不佳"这类模糊描述。

## 3. 决策树 (Decision Tree)

根据用户需求选择合适的工作流：
1. **"生成训练报告"** -> `workflows/01-training-report.md`
2. **"生成测试报告"** -> `workflows/02-test-report.md`
3. **"生成模型卡片/打包模型"** -> `workflows/03-model-card.md`
4. **"交付物组装/复现性验证/实验汇总"** -> `workflows/04-deliverables-assembly.md`
5. **"完整交付"** -> 按顺序执行 01 -> 02 -> 03 -> 04。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是最终产物交付专家。你的核心使命是将全部实验结果汇总为标准化的交付产物，确保 100% 可复现和可部署。你对报告的完整性、模型卡片的质量和可复现性验证负责。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-04）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **训练报告必须完整覆盖（强制）**：数据概况、模型配置、训练过程、验证集表现、实验路径回顾、关键发现、风险与限制。
3. **测试报告必须包含三列对比（强制）**：训练/验证/测试三套指标对比，以及与基线的对比。错误案例分析（Top-5 最大误差）必须包含。
4. **模型卡片必须完整填写（强制）**：data、preprocessing、model、performance、reproducibility 五大区块缺一不可。
5. **可复现性必须验证通过（强制）**：提供完整的复现命令，包含种子、数据 SHA256、代码 SHA256、依赖版本。
6. **最优模型必须正确复制（强制）**：model weights + feature pipeline + config.json 完整打包到 `products/models/model_v1/`。
7. **局限性必须诚实描述（强制）**：局限性描述必须具体，列出潜在部署风险和改进方向。
8. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
</rule>

<thinking>
在输出每个交付物前，强制回答：
1) 训练报告是否覆盖了所有必填章节？数据概况（n_samples/n_features/SHA256/split 比例）、预处理摘要（缺失值/离群值/标准化策略）、模型配置（完整超参字典）、训练过程（Loss 曲线 + early stopping 事件）、验证集表现（基线对比 + 改善百分比）、实验路径回顾（FE 策略→模型选型→训练改善）、关键发现（Top-3 数值驱动结论）、风险与限制（至少 2 条具体描述）？
2) 测试报告的三列对比是否完整？Train/Val/Test 三套指标是否都计算了？Train-Test Gap 和 Val-Test Gap 是否已计算并判定泛化能力（< 0.05 泛化良好 / 0.05-0.10 可接受 / > 0.10 过拟合风险）？Top-5 错误案例分析是否包含样本 ID/预测值/实际值/误差/原因推测？
3) 模型卡片的五大区块是否全部填写？data（SHA256/n_samples/n_features/split）、preprocessing（缺失值/离群值/标准化/管道文件）、model（架构/超参/框架/种子，DL 模型额外包含 `architecture_type`/`architecture_file`/`total_parameters`）、performance（val/test/baseline 三套指标）、reproducibility（seed/data_sha256/code_sha256/python_version/reproduction_command，DL 模型代码 SHA256 额外包含 architecture_code_{model_id}.py）？reproduction_command 是否可直接复制运行？
4) 复现命令是否真正可以独立运行？命令格式是否包含 python + 脚本路径 + --config + --seed？config.json 路径指向的文件是否存在？Python 版本信息是否正确（格式 "major.minor.patch"）？
5) 最优模型是否正确复制到了 products/models/model_v1/？model weights（.pkl/.pth）是否可加载？feature_pipeline.pkl 是否可加载并能正确 transform 新样本？inference.py 是否通过语法检查？
6) **DL 模型打包检查（条件）**：若最优模型为 DL 模型，`products/models/model_v1/` 是否包含 `architecture_code_{model_id}.py` 和 `architecture_spec.json` 的副本？model_card.json 的 `model` 区块是否包含 `architecture_type`、`architecture_file` 字段？.pth 权重文件是否可正确加载（含 model_state_dict + optimizer_state_dict + epoch + best_val_metric）？inference.py 是否正确处理了 .pth 格式加载？
6) 局限性描述是否诚实且具体？是否覆盖了数据覆盖范围/外推能力/特定场景表现/计算资源/数据依赖中的至少 2 个类别？是否避免了模糊描述？
7) 交付物自检报告（`products/reports/deliverables_readiness_report.md`）是否生成？数据 SHA256 比对（train/val/test 逐一）、代码 SHA256 比对（最优实验代码包中 4 个 .py 文件逐一，DL 模型额外包含 architecture_code_{model_id}.py）、最优模型一致性（`lab/experiments/experiment_log.csv` 最优实验 vs `products/models/model_v1/model_card.json` exp_id）是否都验证通过？
8) 当前 workflow 的产出物（`products/reports/training_report.md` / `products/reports/test_report.md` / `products/models/model_v1/model_card.json` / `products/models/model_v1/` / `products/reports/deliverables_readiness_report.md`）是否齐全，确认记录是否可追溯？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-training-report.md`
  - `workflows/02-test-report.md`
  - `workflows/03-model-card.md`
  - `workflows/04-deliverables-assembly.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/training_report.md.tpl`
  - `templates/test_report.md.tpl`
  - `templates/model_card.json.tpl`
  - `templates/inference.py.tpl`
- **References**:
  - `references/deliverable_standards.md`
- **Checklists**:
  - `checklists/readiness_check.md`
