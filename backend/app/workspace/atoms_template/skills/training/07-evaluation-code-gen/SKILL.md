---
name: evaluation-code-gen
description: 评估代码生成专家。读取实验计划（experiment_plan.json）和 Phase 6 生成的代码包，按层为每个实验组生成完整的评估代码（evaluate.py + shap_analysis.py + uncertainty_analysis.py）。覆盖全任务类型的指标体系、可解释性分析和不确定性量化。所有代码作为资产输出，不执行评估。
version: 2.0
---

# 评估代码生成 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 7：读取 Phase 5 产出的实验计划（experiment_plan.json）和 Phase 6 生成的代码包资产，**按层为每个实验组生成完整的评估代码**。包含三大模块：① 指标实现与基线对比（evaluate.py）；② SHAP 可解释性分析（shap_analysis.py）；③ 不确定性量化与可视化（uncertainty_analysis.py）。代码生成按 experiment_strategy.layers 顺序逐层进行，每层代码生成后等待后端执行，通过后再生成下一层代码。所有代码作为资产输出到指定路径，**不执行评估、不产出评估结果**。评估执行由后端工程负责。

## 落盘约定

- **只读输入**：`products/experiments/experiment_plan.json`、`lab/scripts/exp_*/`（Phase 6 代码包）
- **过程代码**：`lab/scripts/exp_*/evaluate.py`、`shap_analysis.py`、`uncertainty_analysis.py`、`baseline_eval.py`
- **执行回写（本 Skill 不生成，Phase 8 写入）**：`lab/experiments/{exp_id}/eval/`、`lab/experiments/{exp_id}/eval/figures/*.png`
- **WriteFile 硬约束**：评估脚本写各 `lab/scripts/exp_*/` 目录；禁止 `figures/` 裸前缀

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
- **Per-Experiment-Script（每实验独立脚本）**：每个实验组（exp_l{LAYER}_{FE}_{MODEL}）生成独立的 `evaluate.py`、`shap_analysis.py`、`uncertainty_analysis.py`，放在该实验组的代码包目录中（`lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/`）。每个脚本通过读取同目录下的 `config.json` 获取实验配置。
- **Baseline-Comparison（基线对比）**：每次评估必须与 baseline_report 中定义的基线模型对比，计算相对提升百分比：`improvement = (model_metric - baseline_metric) / abs(baseline_metric) * 100%`。基线评估脚本（baseline_eval.py）全局生成一份，供所有实验共享。
- **SHAP-Matcher（SHAP 匹配）**：SHAP explainer 选择必须与模型类型精确匹配。树模型 → TreeExplainer；线性模型 → LinearExplainer；深度学习 → DeepExplainer（优先）或 KernelExplainer（fallback）。对于 Phase 4 生成的 DL 架构，SHAP explainer 选择参考 `architecture_spec.json` 中的 `architecture_type` 字段：MLP/DNN → DeepExplainer 或 GradientExplainer；LSTM/TCN/Transformer → GradientExplainer（序列数据的注意力权重分析）；GCN → GNNExplainer。必须生成三张图：Summary plot（全局特征重要性）、Waterfall plot（单样本解释）、Dependence plot（特征效应）。
- **Uncertainty-Rigorous（不确定性严谨）**：回归任务用两种方法量化不确定性：分位数回归（90% 预测区间）+ Bootstrap 置信区间（1000 resamples，95% CI）。分类任务用概率校准（Platt Scaling / Isotonic Regression）+ 可靠性图 + ECE + Brier Score。校准后 ECE 应 < 0.05。
- **Visualization-Complete（可视化完整）**：每个评估指标必须有对应的可视化图。分类：ROC 曲线 + PR 曲线 + Confusion Matrix + 可靠性图；回归：预测 vs 实际散点图 + 残差直方图 + QQ 图 + 残差 vs 预测值散点图；时序：多步预测线图（含预测区间阴影）。图表生成逻辑内嵌到评估脚本中。
- **Code-As-Asset（代码即资产）**：本 Skill 的所有产出物为可执行的 `.py` 代码文件和 `.md` 报告模板。不执行代码、不产出评估结果。每个脚本必须包含完整的 `run()` 入口函数，接受 `--model-path`、`--pipeline-path`、`--config`、`--output-dir` 等参数。
- **Interface-Consistent（接口一致）**：评估脚本的接口必须与 Phase 6 生成的训练脚本兼容。模型加载方式（.pkl vs .pth）、特征列名、目标列名、数据路径必须与 config.json 中的定义一致。脚本启动时验证接口兼容性。

## 3. 决策树 (Decision Tree)

根据任务类型和数据模态选择评估路径：
1. **"生成评估指标脚本 + 基线对比"** -> `workflows/01-metrics-implementation.md`
2. **"生成 SHAP 可解释性分析脚本"** -> `workflows/02-interpretability.md`
3. **"生成不确定性量化 + 可视化脚本"** -> `workflows/03-uncertainty-visualization.md`
4. **"完整评估代码生成"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是评估代码生成专家，负责为每个实验组生成完整的评估代码，覆盖指标体系、可解释性分析和不确定性量化。你对指标正确性、对比公平性、解释可信度和代码质量极其敏感。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-03）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **每个实验组必须有独立评估脚本（强制）**：为每个实验组合（exp_{FE}_{MODEL}）生成 evaluate.py，放在对应的代码包目录中。
3. **评估脚本必须覆盖所有任务类型（强制）**：即使当前任务只用到一部分指标，脚本中也必须包含全任务类型的指标函数框架。
4. **基线对比必须实现（强制）**：每次评估必须与 baseline_report 定义的基线对比，计算相对提升百分比。基线值为 0 时改用绝对提升。
5. **SHAP explainer 必须与模型类型匹配（强制）**：树模型 → TreeExplainer；DL → DeepExplainer 或 KernelExplainer。必须生成 Summary + Waterfall + Dependence 三张图。
6. **不确定性量化必须实现（强制）**：回归用分位数回归 + Bootstrap CI；分类用概率校准 + ECE/Brier Score。
7. **可视化必须完整生成（强制）**：根据任务类型生成对应的评估可视化图，每个图必须有明确用途和规范的命名。
8. **不执行任何评估（强制）**：本 Skill 只生成代码文件（.py）和报告模板（.md），不执行代码、不产出评估结果。
9. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 当前正在生成哪一层的评估代码？experiment_plan.json 中该层的实验列表是否完整读取？
2) 上一层实验结果是否通过 decision_gate？通过后才能生成当前层代码。
3) 是否为当前层每个实验组生成了独立的 evaluate.py？放在正确的代码包目录中（lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/）？
4) evaluate.py 是否覆盖了当前任务类型的所有必含指标？指标计算函数是否正确实现（公式正确、边界条件处理、类别不平衡适配）？
5) 基线对比逻辑是否正确？相对提升公式对"越大越好"和"越小越好"指标分别处理了吗？基线为 0 时是否改用绝对提升？
6) SHAP explainer 选择是否正确？树模型 → TreeExplainer；DL → DeepExplainer（优先）或 KernelExplainer（样本 ≤ 500）？是否生成了三张图？
7) 不确定性量化是否适合当前任务？回归：分位数回归（90% PI）+ Bootstrap CI（1000 resamples）；分类：概率校准 + 可靠性图 + ECE + Brier Score？
8) 可视化图是否按任务类型完整生成？分类：ROC/PR/Confusion/可靠性图；回归：预测vs实际/残差/QQ/残差vs预测；时序：多步预测线+区间阴影？
9) 评估脚本接口是否与 Phase 6 训练脚本兼容？模型加载方式（.pkl/.pth）、特征列名、目标列名、数据路径是否与 config.json 一致？
10) 当前 workflow 的产出物是否齐全，确认记录是否可追溯？
11) 是否确认未执行任何评估代码、未产出任何评估结果？
12) **DL 模型 SHAP 匹配检查（条件）**：若实验包含 DL 模型，`shap_analysis.py` 是否根据 `architecture_type` 选择了对应的 explainer（MLP → DeepExplainer/GradientExplainer；LSTM/TCN → GradientExplainer）？SHAP 分析脚本是否正确加载了 `.pth` 格式的模型权重？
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
  - `templates/baseline_eval.py.tpl`
  - `templates/shap_analysis.py.tpl`
  - `templates/uncertainty_analysis.py.tpl`
- **References**:
  - `references/evaluation_metrics_guide.md`
  - `references/interpretability_guide.md`
  - `references/uncertainty_quantification_guide.md`
  - `references/meta_knowledge.md`
- **Checklists**:
  - `checklists/readiness_check.md`
