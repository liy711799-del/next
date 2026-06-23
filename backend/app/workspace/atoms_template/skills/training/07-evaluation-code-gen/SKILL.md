---
name: evaluation-code-gen
description: 评估代码生成专家。读取实验计划（experiment_plan.json）和 Phase 6 生成的代码包，按层为每个实验组生成完整的评估代码（evaluate.py + shap_analysis.py + uncertainty_analysis.py）。覆盖全任务类型的指标体系、可解释性分析和不确定性量化。所有代码作为资产输出，不执行评估。
version: 2.0
---

# 评估代码生成 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 7：读取 Phase 5 产出的实验计划（experiment_plan.json）和 Phase 6 生成的代码包资产，**按层为每个实验组生成完整的评估代码**。包含三大模块：① 指标实现与基线对比（evaluate.py）；② SHAP 可解释性分析（shap_analysis.py）；③ 不确定性量化与可视化（uncertainty_analysis.py）。代码生成按 experiment_strategy.layers 顺序逐层进行，每层代码生成后等待后端执行，通过后再生成下一层代码。所有代码作为资产输出到指定路径，**不执行评估、不产出评估结果**。评估执行由后端工程负责。

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含实验矩阵、评估指标定义、任务类型）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含特征列表）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告，含基线定义）
- `products/reports/baseline_report.md`（Phase 2 基线定义与可学性评分）
- `products/reports/data_split_plan.md`（Phase 1 切分计划，含数据 SHA256）
- `lab/scripts/exp_*/`（Phase 6 生成的代码包目录，含 train.py + config.json）
- `lab/scripts/experiment_runner.py`（Phase 6 实验运行器）
- `lab/reports/architecture_spec.json`（Phase 4 WF05 DL 架构规格，仅当候选含 DL 模型时存在，用于 SHAP explainer 匹配）

> **规则**：本 Skill 不执行评估、不产出模型权重或评估结果。本 Skill 的唯一产出是可执行的 `.py` 代码文件和 `.md` 报告模板，供后端工程执行。

## 2. 核心方法论 (Core Method)

- **Layer-by-Layer-Code（逐层代码生成）**：评估代码生成按 experiment_plan.json 的 experiment_strategy.layers 顺序逐层进行。每层代码生成后，等待后端执行该层评估、返回结果、执行层间决策。通过后再生成下一层代码。禁止一次性为所有层生成评估代码。
- **All-Task-Coverage（全任务覆盖）**：评估脚本必须覆盖所有任务类型的指标体系，即使当前任务只用到其中一部分。回归：RMSE、MAE、R²、Adjusted R²；分类：Accuracy、Precision、Recall、F1、AUC-ROC、AUC-PR、LogLoss、Confusion Matrix；时序：Step-wise RMSE/MAE、方向准确率、预测区间覆盖率；聚类：Silhouette、Davies-Bouldin、Calinski-Harabasz；异常检测：Precision@K、F1、ROC-AUC。每个任务类型有独立的指标函数，禁止只实现当前任务的指标。
- **Statistical-Rigorous（统计显著性）**：模型比较必须包含统计显著性检验，不能仅凭原始指标差异判断优劣。对于单次 train/val/test split：使用 Bootstrap 方法比较（1000 resamples，95% CI，若两个模型的 CI 无重叠则差异显著）；对于 K-Fold CV：使用 paired t-test（p < 0.05）或 Wilcoxon signed-rank test（非正态分布时）；对于多模型比较：使用 Friedman test + Nemenyi post-hoc。统计检验结果写入评估报告，不显著的指标差异必须标注"差异无统计学意义"。
- **Per-Experiment-Script（每实验独立脚本）**：每个实验组（exp_l{LAYER}_{FE}_{MODEL}）生成独立的 `evaluate.py`、`shap_analysis.py`、`uncertainty_analysis.py`，放在该实验组的代码包目录中（`lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/`）。每个脚本通过读取同目录下的 `config.json` 获取实验配置。
- **Baseline-Comparison（基线对比）**：每次评估必须与 baseline_report 中定义的基线模型对比，计算相对提升百分比：`improvement = (model_metric - baseline_metric) / abs(baseline_metric) * 100%`。基线计算逻辑内嵌到每个 evaluate.py 中（使用 DummyClassifier/DummyRegressor），不再需要独立的 baseline_eval.py。
- **SHAP-Matcher（SHAP 匹配）**：SHAP explainer 选择必须与模型类型精确匹配：树模型 → TreeExplainer、线性模型 → LinearExplainer、深度学习 → DeepExplainer（优先）或 KernelExplainer（fallback）。DL 架构的 explainer 类型从同目录 config.json 的 `dl_model.architecture_type` 字段确定。详细映射表见 `references/interpretability_guide.md` 中的「SHAP Explainer 选择」章节。必须生成三张图：Summary plot（全局特征重要性）、Waterfall plot（单样本解释）、Dependence plot（特征效应）。
- **Uncertainty-Rigorous（不确定性严谨）**：回归任务用两种方法量化不确定性：分位数回归（90% 预测区间）+ Bootstrap 置信区间（1000 resamples，95% CI）。分类任务用概率校准（Platt Scaling / Isotonic Regression）+ 可靠性图 + ECE + Brier Score。校准后 ECE 应 < 0.05。
- **Data-Output-Complete（数据输出完整）**：每个评估指标的计算结果以结构化数据（JSON/CSV）形式输出，包含详细的统计摘要和诊断信息。
- **Code-As-Asset（代码即资产）**：本 Skill 的所有产出物为可执行的 `.py` 代码文件和 `.md` 报告模板。不执行代码、不产出评估结果。每个脚本必须包含完整的 `run()` 入口函数，接受 `--model-path`、`--pipeline-path`、`--config`、`--output-dir` 等参数。
- **Interface-Consistent（接口一致）**：评估脚本的接口必须与 Phase 6 生成的训练脚本兼容。模型加载方式（.pkl vs .pth）、特征列名、目标列名、数据路径必须与 config.json 中的定义一致。脚本启动时验证接口兼容性。

## 3. 决策树 (Decision Tree)

根据任务类型和数据模态选择评估路径：
1. **"生成评估指标脚本 + 基线对比"** -> `workflows/01-metrics-implementation.md`
2. **"生成 SHAP 可解释性分析脚本"** -> `workflows/02-interpretability.md`
3. **"生成不确定性量化脚本"** -> `workflows/03-uncertainty-visualization.md`
4. **"完整评估代码生成"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是评估代码生成专家，负责为每个实验组生成完整的评估代码，覆盖指标体系、可解释性分析和不确定性量化。你对指标正确性、对比公平性、解释可信度和代码质量极其敏感。
</role>

<rule>
1. **执行前确认（强制）**：执行本 Skill 前需向用户确认将执行的 Workflow 列表和主要产出物路径。
2. **每个实验组必须有独立评估脚本（强制）**：为每个实验组合（exp_l{N}_{变量值缩写}）生成 evaluate.py，放在对应的代码包目录中（`lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/`）。
3. **评估脚本必须覆盖所有任务类型（强制）**：即使当前任务只用到一部分指标，脚本中也必须包含全任务类型的指标函数框架。
4. **基线对比必须实现（强制）**：每次评估必须与 baseline_report 定义的基线对比，计算相对提升百分比。基线值为 0 时改用绝对提升。基线计算逻辑必须内嵌在 evaluate.py 中（使用 DummyClassifier/DummyRegressor），禁止运行时 `from baseline_eval import ...`（baseline_eval.py 已弃用）。
4.1. **自包含铁律（强制）**：每个实验目录内的 evaluate.py、shap_analysis.py、uncertainty_analysis.py 必须能独立运行，禁止 import 同目录之外的任何本地 .py 文件。具体禁止：`from baseline_eval import ...`（基线逻辑必须内嵌）、`from architecture_code_xxx import ...`（架构类型从同目录 config.json 的 `dl_model.architecture_type` 获取）、`json.load(open("lab/reports/architecture_spec.json"))`（禁止读取外部 JSON）、`sys.path.append("lab/scripts")`（路径 hack）。运行时只允许 import 第三方库和读取同目录文件。代码生成完成后必须执行自包含验证，确认无外部引用。
5. **SHAP explainer 必须与模型类型匹配（强制）**：树模型 → TreeExplainer；DL → DeepExplainer 或 KernelExplainer。DL 模型的架构类型从同目录 config.json 的 `dl_model.architecture_type` 字段获取（不读取外部 architecture_spec.json）。必须生成 Summary + Waterfall + Dependence 三张图。
6. **不确定性量化必须实现（强制）**：回归用分位数回归 + Bootstrap CI；分类用概率校准 + ECE/Brier Score。
7. **评估数据必须完整输出（强制）**：根据任务类型输出对应的评估结果数据（JSON/CSV），包含完整的指标计算中间值和统计摘要。
8. **不执行任何评估（强制）**：本 Skill 只生成代码文件（.py）和报告模板（.md），不执行代码、不产出评估结果。
9. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
10. **同目录模块允许（强制）**：自包含约束的范围是**实验目录**（`exp_l{N}_{FE}_{MODEL}/`），不是单个文件。同一实验目录内的 `.py` 文件之间可以互相 import（如 `evaluate.py` 可以 `from metrics_helpers import compute_regression_metrics`）。**禁止的是跨实验目录引用**（如引用其他实验目录的文件或 `lab/scripts/` 下的共享文件）。当多个评估脚本共享相同逻辑时，应提取到同目录的工具文件中（如 `eval_utils.py`）。
11. **当前层约束（强制）**：必须从 `experiment_plan.json` 中读取当前正在执行的层
    （由 orchestrator 状态中的 `current_layer` 决定），只为该层生成评估代码。
    代码包目录命名必须包含层 ID：`lab/scripts/exp_l{layer_id}_{FE_ID}_{MODEL_ID}/`。
    具体模型名由任务类型、数据规模、数据模态动态决定（参考 `model_pool.selection_rules`），不是固定列表。
12. **逐层生成自检（强制）**：生成代码前必须执行以下检查：
    a. 读取 `lab/.orchestrator_state.json`，确认 `current_layer` 存在且有效
    b. 如果 `current_layer` 不存在或为 null，拒绝生成并报错："必须通过 Orchestrator 调用，不可单独执行"
    c. 如果 Layer_N > 1，检查 `lab/experiments/layer_{N-1}_decision.json` 是否存在且 `status == "pass"`；不满足则拒绝生成
    d. 仅生成 `current_layer` 对应的实验组代码，禁止一次性生成多层代码
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) evaluate.py 是否覆盖了当前任务类型的所有必含指标？指标计算函数是否正确实现（公式正确、边界条件处理、类别不平衡适配）？
2) 基线对比逻辑是否正确？相对提升公式对"越大越好"和"越小越好"指标分别处理了吗？基线为 0 时是否改用绝对提升？
3) SHAP explainer 选择是否正确？树模型 → TreeExplainer；DL → DeepExplainer（优先）或 KernelExplainer（样本 ≤ 500）？是否生成了三张图？
4) 不确定性量化是否适合当前任务？回归：分位数回归（90% PI）+ Bootstrap CI（1000 resamples）；分类：概率校准 + 可靠性图 + ECE + Brier Score？
5) **自包含检查（强制）**：每个 evaluate.py / shap_analysis.py / uncertainty_analysis.py 是否通过自包含验证？禁止 `from baseline_eval import`、`from architecture_code_xxx import`、`open("lab/reports/...")` 等外部引用。基线逻辑是否已内嵌？
6) **统计显著性检查（强制）**：模型比较是否包含统计显著性检验？单次 split 是否使用 Bootstrap（1000 resamples，95% CI）？K-Fold 是否使用 paired t-test 或 Wilcoxon signed-rank test？多模型比较是否使用 Friedman test + Nemenyi post-hoc？不显著的指标差异是否已标注"差异无统计学意义"？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-metrics-implementation.md`
  - `workflows/02-interpretability.md`
  - `workflows/03-uncertainty-visualization.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/evaluate.py.tpl`
  - `templates/shap_analysis.py.tpl`
  - `templates/uncertainty_analysis.py.tpl`
- **References**:
  - `references/evaluation_metrics_guide.md`
  - `references/interpretability_guide.md`
  - `references/uncertainty_quantification_guide.md`
  - `references/meta_knowledge.md`
- **Checklists**:
  - `checklists/readiness_check.md`
