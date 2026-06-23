---
name: experiment-planning
description: 分层实验计划设计专家。根据特征工程多组策略和候选模型，设计分层递进的实验策略蓝图（layered strategy），包含逐层固定配置、子层串行变量对比、层间决策闸门。产出 comprehensive 实验计划方案（不执行任何实验），供后续 Phase 6/7 按层生成代码。
version: 3.0
---

# 分层实验计划设计 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 5（设计阶段）：在特征工程（Phase 3，产出多组 FE 策略代码）和模型选型（Phase 4，产出 3-6 个候选模型）的基础上，**设计分层递进的实验策略蓝图**。采用"逐步缩小搜索空间"的分层策略：每层只改变一组变量，选出最优后固定，再进入下一层。**本 Skill 不执行任何实验**，只生成 experiment_plan.json + experiment_plan.md，由后续 Phase 6/7 按层生成代码、后端执行。

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 3-5 组 FE 策略代码、策略卡片、预期特征数）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含 3-6 个候选模型及选择理由、基线定义、通过门槛）
- `lab/reports/architecture_spec.json`（Phase 4 WF05 生成的 DL 架构规格，仅当候选含 DL 模型时存在）
- `lab/scripts/architecture_code_*.py`（Phase 4 WF05 生成的 DL 网络架构代码，仅当候选含 DL 模型时存在）
- `products/reports/data_split_plan.md`（Phase 1 数据切分方案）
- `products/reports/baseline_report.md`（Phase 2 基线定义与可学性评分）
- `products/reports/correlation_report.md`（Phase 2 相关性分析）
- `products/reports/quality_report.md`（Phase 1 质量评估）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）
- `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏检测）

> **规则**：本 Skill 不做实验执行。实验执行由后端工程负责。本 Skill 产出的是"实验计划蓝图"，包含分层策略定义、每层实验组、通过/回退条件、超参空间、评估指标、基础设施规划。

## 2. 核心方法论 (Core Method)

- **Layered-Strategy（分层策略）**：实验不是一次性全生成，而是按层递进设计。每层只改变一组变量（如"降采样方式"），其余配置固定为上一层的最优结果。通过后进入下一层；不通过则回退重新配置。典型分层：第1层信号可学性 → 第2层预处理 → 第3层特征工程 → 第4层模型架构 → 第5层超参精调。
- **CV-Adaptive（交叉验证自适应）**：数据切分策略根据样本量自适应调整。N < 1000 → 5-fold Cross-Validation（嵌套 CV，外循环 5-fold 评估，内循环 3-fold 超参选择）；1000 ≤ N ≤ 10000 → 3-fold CV；N > 10000 → 单次 train/val/test split。CV 策略在 data_split_plan.md 中固化，实验计划中注明 fold 数和分层策略。
- **Sub-Layer（子层串行）**：同一层内的多个变量对比（如降采样/滤波/离群处理）按子层串行执行。每个子层选出最优后固定，再进入下一个子层。子层顺序：影响大的变量优先（如降采样 > 滤波 > 离群处理）。
- **Fix-Optimal（逐层固定）**：每层结束后，将最优配置固化写入 plan 的 `fixed_configs` 字段。下一层的实验组读取上一层的 fixed_configs，只改变当前层定义的变量。固定配置包括：模型、目标形式、输入/输出窗口、特征集、预处理策略等。
- **Decision-Gate（层间决策）**：每层定义明确的通过门槛（如 R² > 0.1、AUC > 0.55）。通过 → 进入下一层；不通过 → 触发回退动作（检查数据质量/目标定义/特征覆盖），回退到指定层重新设计。层间决策标准写入 plan 的 `decision_gates` 字段。
- **Task-Template（任务适配）**：根据任务类型（时序回归/表格分类/表格回归/文本分类/小样本/聚类/异常检测）选择不同的分层模板。每层的变量集合、子层结构、通过门槛因任务类型而异。模板定义见 `references/layered_strategy_templates.md`。
- **Experiment-Gate-Definition（实验闸门定义）**：引用 Phase 4 定义的通过门槛（回归 R² > 0.1 / 分类 AUC > 0.55），但本 Skill 不执行实验。闸门写入选型报告供下游读取。
- **Evidence-Driven（证据驱动）**：实验计划的每个决策必须引用上游报告。分层变量选择引用 fe_report.md 的策略卡片和 model_selection_report.md 的选型理由；通过门槛引用 baseline_report.md 的可学性评分；回退路径引用 quality_report.md 的缺陷清单。
- **Infrastructure-Plan（基础设施规划）**：为每层实验估算资源需求（CPU/GPU/内存/预计耗时），标注实验间的并行可行性。同一层内相同模型不同 FE 策略的实验可并行；不同模型的实验可并行；跨层实验必须串行（因为后层依赖前层结果）。DL 模型需要标注 GPU 需求、显存预估和预计训练时间。
- **Neural-Architecture-Aware（网络架构感知）**：实验计划中每个 DL 模型的实验组必须引用 Phase 4 生成的架构规格（`architecture_spec.json`）。计划中必须包含该模型的架构文件路径（`architecture_code_{model_id}.py`）、网络层数、隐藏维度、参数量、训练配置建议（学习率/Batch Size/Epochs/优化器）。DL 实验组的 `config_overrides` 必须包含架构特定的超参覆盖（如 `hidden_dims`、`dropout_rate`）。
- **Ensemble-Optional（可选集成）**：当 Layer 1 完成后，如果 Top-2/3 模型性能接近（主指标差异 < 2%），建议在 Layer 5（超参精调）后增加可选的 Ensemble 步骤。集成方式：分类 → Voting（软投票）+ Stacking（LogisticRegression 作为 meta-learner）；回归 → Averaging + Stacking（Ridge 作为 meta-learner）。评估集成模型与最优单模型的提升幅度（ΔR² > 0.01 或 ΔAUC > 0.005 则保留集成）。

## 3. 决策树 (Decision Tree)

根据任务类型和数据特征选择分层策略模板：
1. **"设计分层策略（层定义 + 子层 + 实验组）"** -> `workflows/01-layered-strategy-design.md`
2. **"设计超参搜索空间（按模型独立定义）"** -> `workflows/02-hyperparameter-space.md`
3. **"定义评估指标与层间决策闸门"** -> `workflows/03-evaluation-metrics-decision-gates.md`
4. **"规划基础设施与执行优先级（逐层估算）"** -> `workflows/04-infrastructure-priority.md`
5. **"组装实验计划方案（JSON + Markdown）"** -> `workflows/05-plan-assembly.md`
6. **"完整实验计划设计"** -> 按顺序执行 01 -> 02 -> 03 -> 04 -> 05。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是分层实验计划设计专家。你的核心使命是设计分层递进的实验策略蓝图，确保后续代码生成和实验执行能按"逐步缩小搜索空间"的策略进行。你对分层科学性、变量控制、层间决策和可执行性极其敏感。
</role>

<rule>
1. **执行前确认（强制）**：执行本 Skill 前需向用户确认将执行的 Workflow 列表和主要产出物路径。
2. **必须设计分层策略（强制）**：实验矩阵必须按层组织，每层有明确的层名、描述、固定配置、变量定义、实验组列表、通过门槛、回退路径。禁止平铺所有实验组合。
3. **每层必须有通过/回退条件（强制）**：通过门槛引用 Phase 4 定义的阈值（回归 R² > 0.1 / 分类 AUC > 0.55）；回退路径明确到具体层和检查项。
4. **子层必须串行（强制）**：同一层内的多个变量对比（子层）按影响大小排序，每子层选出最优后固定，再进入下一子层。
5. **每个模型必须有独立超参搜索空间（强制）**：搜索空间必须包含搜索范围、采样策略（Grid/Random/Bayesian）、推荐搜索组数。
6. **评估指标必须按任务类型定义（强制）**：主指标 + 辅指标 + 基线对比方案。所有实验组使用同一套指标定义。
7. **任务自适应配置必须评估（强制）**：逐项检查 5 种可选配置（imbalance/time_series/small_sample/interpretability/latency）是否触发，写入 plan 并标记 `triggered: true/false`。
8. **每组实验必须有运行命令模板（强制）**：`python train.py --config exp_XXX/config.json --seed {seed}`。
9. **不执行任何实验（强制）**：本 Skill 只生成 experiment_plan.json 和 experiment_plan.md，不执行任何训练/评估代码。
10. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
11. **DL 架构引用必须写入实验计划（条件强制）**：当 `architecture_spec.json` 存在时（Phase 4 候选含 DL 模型），`experiment_plan.json` 的 `hyperparameter_spaces` 中每个 DL 模型必须包含 `"architecture_file"` 字段指向对应的 `.py` 文件，并在实验组配置中包含架构特定的超参（`hidden_dims`、`dropout_rate`、`batch_size`、`epochs` 等）。DL 实验组必须标注 `requires_gpu: true/false`。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 任务类型是否正确识别？（时序回归/表格分类/表格回归/文本分类/小样本/聚类/异常检测）选择了正确的分层模板吗？
2) 分层策略是否完整？每层是否有：层名、描述、固定配置、变量定义、子层（如有）、实验组列表、通过门槛、回退路径？
3) 子层是否按影响大小排序？（如降采样 > 滤波 > 离群处理）每个子层的变量定义是否清晰？
4) 每个候选模型的超参搜索空间是否独立定义？搜索范围是否合理（基于数据规模和可学性评分）？采样策略是否适合当前模型？
5) 每个决策是否引用了上游报告的具体发现？（FE 策略引用 fe_report，模型引用 model_selection_report，通过门槛引用 baseline_report，回退路径引用 quality_report）
6) Top-2/3 模型的主指标差异是否 < 2%？是否应在 Layer 5 后考虑 Ensemble（集成学习）？集成方式是否与任务类型匹配（分类→Voting+Stacking/回归→Averaging+Stacking）？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-layered-strategy-design.md`
  - `workflows/02-hyperparameter-space.md`
  - `workflows/03-evaluation-metrics-decision-gates.md`
  - `workflows/04-infrastructure-priority.md`
  - `workflows/05-plan-assembly.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/experiment_plan.json.tpl`
  - `templates/experiment_plan.md.tpl`
- **References**:
  - `references/experiment_design_guide.md`
  - `references/meta_knowledge.md`
  - `references/task_adaptive_configs.md`
  - `references/layered_strategy_templates.md`
  - `references/dl_hyperparameter_templates.md`
- **Checklists**:
  - `checklists/readiness_check.md`
