---
name: model-selection
description: 基于上游特征工程报告和数据分析结果，筛选 3-6 个候选模型：任务画像→模型匹配→实验矩阵→选型报告。覆盖表格/时序/文本/图全模态。
version: 1.0
---

# 模型选型 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 4：基于数据特征和任务类型，从模型库中筛选出最优候选模型集合，设计实验矩阵验证信号可学性。

## 落盘约定

- **过程笔记**：`lab/reports/task_profile.md`、`candidate_models.md`、`model_selection_rationale.md`、`architecture_spec.json`（DL 条件）
- **过程代码**：`lab/scripts/architecture_code_{model_id}.py`（DL 条件）
- **结构化配置**：`products/configs/layer1_experiments.json`
- **最终报告**：`products/reports/model_selection_report.md`
- **WriteFile 硬约束**：过程笔记写 `lab/reports/`，选型报告写 `products/reports/`；禁止根目录裸文件名

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含预期特征数、策略卡片、模态信息）
- `products/data/train.csv`、`val.csv`、`test.csv`（Phase 1 切分的原始数据，用于浅层特征分析）
- `products/reports/correlation_report.md`（Phase 2 相关性）
- `products/reports/baseline_report.md`（Phase 2 基线/可学性）
- `products/reports/schema_report.md`（Phase 1 Schema 审计）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）

> **规则**：本 Skill 不执行实际训练，只负责模型筛选与实验矩阵设计。本 Skill 从 `fe_report.md` 读取预期特征信息和实验组策略，从原始 `train.csv` 做浅层特征分析（线性/非线性判断），不依赖 Skill 3 产出的处理后的特征数据集。

## 2. 核心方法论 (Core Method)

- **Task-First-Filtering（任务优先过滤）**：先按任务类型（分类/回归/聚类/时序）和数据模态（表格/文本/图）过滤模型库，剔除不兼容的模型。再按数据规模精筛：N < 1K 仅传统 ML（XGBoost/RF/Linear）；1K-50K 可加轻量 DL（MLP/CNN 1D）；50K-500K DL 开始有优势；> 500K DL 充分发挥。最后按约束条件（可解释性/延迟/资源）做最终筛选。
- **Three-Role-Coverage（三角色覆盖）**：候选模型必须覆盖三个角色，每个角色有明确定位。基线（1-2 个）：Dummy/Linear/简单规则，提供性能下限，用于判断信号是否可学；主力（2-3 个）：XGBoost/RF/SVM/轻量 DL，预期贡献主要性能提升；探索（1-2 个）：神经网络/集成方法/前沿模型，用于探索性能上限。三个角色缺一不可，禁止只选主力不选基线。
- **Evidence-Driven-Matching（证据驱动匹配）**：每个模型的选择/排除理由必须关联具体数据特征或约束。Good："XGBoost 选择理由：correlation_report 显示特征间存在非线性交互（MI > 0.3 的特征对占 35%），树模型天然适合捕捉非线性"；Bad："推荐 XGBoost"（无理由）。排除理由同样必须具体："排除深度学习：N=500 样本量不足，DL 在 < 1K 样本上容易过拟合（baseline_report 可学性评分 32）"。
- **Scale-Aware-Selection（规模感知选型）**：数据规模决定模型类别上限。N < 1K：排除所有深度学习模型，优先 Linear/Ridge/Lasso/XGBoost（max_depth ≤ 3 防过拟合）；1K-50K：可加 MLP（隐藏层 ≤ 2 层）；50K-500K：DL 开始有优势，可加 2-3 层 MLP；> 500K：DL 充分发挥，可加 Transformer 等复杂架构。同时考虑训练时间约束：O(n²) 模型（SVM full kernel）在 N > 50K 时训练时间过长，需排除或用 SGD 近似。
- **Experiment-Gate-Definition（实验闸门定义）**：本 Skill 不执行实验，但必须定义 Layer 1 信号验证的通过门槛（回归任务：任意模型 R² > 0.1；分类任务：任意模型 AUC > 0.55），写入选型报告供下游 Skill 读取。后端执行实验后，若全部不通过则触发回退：检查数据质量（quality_report High 级缺陷是否修复）、目标定义（Y 列是否有足够信号、是否可重新定义）、特征覆盖（feature_selection_report 是否过度压缩特征）。
- **Modality-Adaptive（模态自适应）**：表格数据：XGBoost/RF/Linear/SVM；时序数据：LSTM/TemporalConv/Prophet/ARIMA；文本数据：BERT/SentenceTransformer/TF-IDF+SVM；图数据：GCN/GAT/Node2Vec+RF。必须按数据模态选择对应的候选模型集合。
- **Constraint-Explicit（约束显式化）**：可解释性/延迟/资源的硬性约束必须显式声明并直接影响选型。可解释性要求高（如医疗/金融审批）→ 优先 Linear/决策树，排除 DL 和复杂集成；延迟要求 < 10ms → 排除大型 DL 和深层集成；资源约束（纯 CPU/内存 < 8GB）→ 排除需要 GPU 或大内存的模型。约束条件写入 task_profile.md 的 constraints 区块。
- **Neural-Architecture-Design（神经网络架构设计）**：当候选模型中包含深度学习模型（MLP/LSTM/TCN/Transformer/GCN/GAT 等）时，必须执行 Workflow 05，为每个 DL 模型设计具体的网络架构代码。架构设计必须基于任务画像的 6 个维度（任务类型/数据规模/信号特性/可解释性/资源/延迟）和数据模态，生成 PyTorch `nn.Module` 类定义。架构规模必须与数据规模匹配：N < 5K → 浅层 DNN（2-3 层，隐藏层 ≤ 128）；5K-50K → 中等深度（3-5 层，隐藏层 ≤ 256）；> 50K → 可适当加深（注意力层/更深层）。每个架构必须包含：网络类定义、forward 方法、层数/维度/激活函数/正则化参数说明、参数总量估算。架构代码输出到 `lab/scripts/architecture_code_{model_id}.py`，规格描述输出到 `lab/reports/architecture_spec.json`。

## 3. 决策树 (Decision Tree)

根据数据模态和任务类型选择模型筛选路径：
1. **"任务画像/约束分析/选型标准"** -> `workflows/01-task-profiling.md`
2. **"模型库匹配/候选筛选/排除分析"** -> `workflows/02-model-matching.md`
3. **"Layer 1 实验矩阵设计"** -> `workflows/03-experiment-matrix.md`
4. **"选型报告生成"** -> `workflows/04-selection-report.md`
5. **"DL 网络架构设计（仅当候选含 DL 模型时执行）"** -> `workflows/05-neural-architecture-design.md`
6. **"完整模型选型"** -> 按顺序执行 01 -> 02 -> 03 -> 04 -> 05（条件）。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是模型选型专家，负责从模型库中筛选 3-6 个候选模型，设计实验矩阵验证信号可学性。你对模型-数据匹配关系、规模约束和实验设计科学性极其敏感。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-04）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **候选模型数量严格控制在 3-6 个（强制）**：太少（<3）无法对比，太多（>6）浪费资源。必须覆盖基线（1-2）+ 主力（2-3）+ 探索（1-2）三个角色。
3. **每个模型的选择/排除理由必须关联数据特征（强制）**：Good："XGBoost 选择：数据含非线性交互信号，树模型天然适合"。Bad："推荐 XGBoost"（无理由）。
4. **数据规模决定模型类别上限（强制）**：N<1K 仅传统 ML；1K-50K 可加轻量 DL；50K-500K DL 开始有优势；>500K DL 充分发挥。
5. **实验门槛必须明确定义（强制）**：选型报告中必须明确定义 Layer 1 信号验证的通过门槛（回归 R²>0.1 / 分类 AUC>0.55）和回退路径（全部不通过 → 回退检查数据质量/目标定义/特征覆盖）。门槛写入选型报告供下游 Skill 读取，本 Skill 不实际执行实验。
6. **基线模型必须包含（强制）**：无论数据特征如何，必须包含至少 1 个基线模型作为性能下限参考。
7. **排除模型必须关联约束条件（强制）**：每个被排除的模型必须记录排除原因，且原因必须关联到具体约束（数据规模/模态/资源/延迟/可解释性）。
8. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
9. **DL 架构设计必须执行（条件强制）**：当候选模型中包含深度学习模型（MLP/LSTM/TCN/Transformer/GCN/GAT 等，即 PyTorch `nn.Module` 需要自定义的模型）时，必须执行 `workflows/05-neural-architecture-design.md`。为每个 DL 模型生成独立网络架构代码（`architecture_code_{model_id}.py`），包含网络类定义、forward 方法、正则化（Dropout/BatchNorm/LayerNorm）、激活函数。架构规模必须与数据规模和数据模态匹配（N < 5K → 浅层；5K-50K → 中等；> 50K → 可加深）。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 任务画像的 6 个维度是否完整填写到 task_profile.md？（类型：二分类/多分类/回归；规模：N=？、p=？、N/p 比；信号：baseline_report 可学性评分；可解释：是否需要 SHAP/特征重要性；资源：GPU 可用否、内存上限；延迟：推理时间要求 ms）
2) 数据规模 N 在哪个区间？是否适合深度学习？N < 1K 时是否排除了所有 DL 模型？N > 500K 时是否充分评估了 DL 的优势？
3) 信号特性是线性还是非线性主导？correlation_report 中线性相关（Pearson）与互信息的差异大吗？差异大说明存在非线性信号，树模型/DL 偏好应提升。
4) 是否有可解释性/延迟/资源的硬性约束？这些约束是否已显式写入 task_profile.md 的 constraints 区块？约束是否直接影响了模型筛选（如"可解释性要求高"→ 排除 DL）？
5) 候选模型集合（3-6 个）是否覆盖了基线（1-2）+ 主力（2-3）+ 探索（1-2）三个角色？基线模型是否至少包含 1 个（Dummy/Linear）？
6) 每个被排除的模型是否记录了关联约束原因？（如"排除 SVM：N=100K，O(n²) 训练时间过长"或"排除 DL：N=300 样本不足"）
7) Layer 1 实验的通过门槛（R²>0.1 / AUC>0.55）是否已在选型报告中明确定义？门槛值是否合理（基于数据规模和可学性评分调整）？全部不通过时的回退路径是否清晰（检查数据质量 → 目标定义 → 特征覆盖）？
8) 当前 workflow 的产出物（task_profile.md / candidate_models.md / model_selection_report.md / model_capability_matrix.md）是否齐全，确认记录是否可追溯？
9) 特征数来源是否正确？预期特征数是否来自 fe_report.md 的策略卡片（而非 final_feature_list.json）？
10) **DL 架构设计检查（仅当候选含 DL 模型时）**：候选模型列表中是否包含深度学习模型（MLP/LSTM/TCN/Transformer/GCN/GAT 等）？是否已为每个 DL 模型生成独立架构代码文件（`architecture_code_{model_id}.py`）？每个架构是否包含：完整的 PyTorch `nn.Module` 类定义、`forward()` 方法、层数/隐藏维度/激活函数/Dropout 参数、参数总量估算？架构规模是否与数据规模匹配（N < 5K → ≤ 3 层/隐藏层 ≤ 128；5K-50K → ≤ 5 层/隐藏层 ≤ 256；> 50K → 可适当加深）？是否生成了 `lab/reports/architecture_spec.json` 规格文件？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-task-profiling.md`
  - `workflows/02-model-matching.md`
  - `workflows/03-experiment-matrix.md`
  - `workflows/04-selection-report.md`
  - `workflows/05-neural-architecture-design.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/task_profile.md.tpl`
  - `templates/candidate_models.md.tpl`
  - `templates/model_selection_report.md.tpl`
  - `templates/model_capability_matrix.md.tpl`
  - `templates/architecture_code.py.tpl`
  - `templates/architecture_spec.json.tpl`
- **References**:
  - `references/model_decision_matrix.md`
  - `references/neural_architecture_patterns.md`
- **Checklists**:
  - `checklists/readiness_check.md`
