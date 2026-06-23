---
name: feature-engineering
description: 特征工程代码工厂。基于上游分析报告，设计多组特征工程实验策略组合，生成完整可执行的特征工程代码（e1/e2/e3...）及详细实验报告。不执行代码、不产出最终特征数据集。
version: 2.0
---

# 特征工程代码工厂 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 3：在已理解的数据基础上，**设计多组特征工程实验策略，生成对应的可执行 Python 代码**。所有代码作为资产输出到指定路径，由后端工程回收并执行。本 Skill 不执行代码、不产出最终特征数据集（final_features_*.csv）。

## 落盘约定

- **过程代码**：`lab/scripts/fe_e*.py`（特征工程实验代码）
- **过程数据（可选）**：`lab/data/cleaned_*.csv`、`lab/data/fe_e*/`（中间特征集，非最终交付）
- **过程图表**：`lab/diagrams/`
- **最终交付**：`products/reports/fe_report.md`
- **WriteFile 硬约束**：代码写 `lab/scripts/`，报告写 `products/reports/fe_report.md`；禁止根目录裸文件名

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/reports/data_profile_report.md`（Phase 1 数据画像）
- `products/reports/schema_report.md`（Phase 1 Schema 审计）
- `products/reports/quality_report.md`（Phase 1 质量评估）
- `products/reports/data_split_plan.md`（Phase 1 切分方案）
- `products/reports/correlation_report.md`（Phase 2 相关性）
- `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏）
- `products/reports/baseline_report.md`（Phase 2 基线/可学性）

> **规则**：本 Skill 不做浅层数据理解（已在 Phase 1/2 完成），也不执行特征工程代码。本 Skill 聚焦策略设计 + 代码生成。

## 2. 核心方法论 (Core Method)

- **Code-As-Asset（代码即资产）**：本 Skill 的所有产出物为可执行的 `.py` 代码文件和 `.md` 报告。不执行代码、不产出数据集。每组实验代码必须独立可运行，包含完整的 `run()` 入口函数，接受 `data_dir` 和 `output_dir` 参数。
- **Multi-Experiment（多实验设计）**：必须设计 3-5 组特征工程实验策略组合（e1/e2/e3...），每组策略在清洗/编码/构造/降维/选择至少一个环节上与其他组不同。策略组合必须覆盖"保守→标准→激进"的范围。
- **Strategy-Card（策略卡片）**：每组实验必须有清晰的策略卡片（Strategy Card），列出 5 个环节（清洗/编码缩放/特征构造/降维/特征选择）的具体方法和参数，并给出预期效果和业务解释。
- **Pipeline-First（管线优先）**：生成的代码必须使用 sklearn Pipeline 或等价结构，严格遵循 fit on train → transform on val/test 模式。代码中必须注释说明哪里 fit、哪里 transform。
- **Target-Encoding-CV-Safe（目标编码安全）**：生成的目标编码代码必须使用 k-fold 交叉验证方式计算，禁止直接用全局均值编码。代码中必须包含泄漏防护注释。
- **Evidence-Driven（证据驱动）**：每组策略的设计必须引用上游报告的具体发现。例如：清洗策略引用 quality_report 的 High 级缺陷；构造策略引用 correlation_report 的高相关对；降维决策引用 baseline_report 的可学性评分。
- **Modality-Adaptive（模态自适应）**：表格数据：多项式/交互/分箱/目标编码；时序数据：滞后/滚动窗口/季节性/时间距；文本数据：TF-IDF/预训练词嵌入；图数据：度中心性/Node2Vec 嵌入。必须按数据模态选择对应的特征构造策略。
- **Dimension-Reduction-Optional（降维可选）**：当特征数 p > 100 或 N/p < 10 时在设计中评估是否需要降维。数值特征优先 PCA；文本 TF-IDF 用 Truncated SVD；分类任务可评估 LDA。降维作为策略组合中的一个可变环节。

## 3. 决策树 (Decision Tree)

根据数据模态和任务类型选择特征工程路径：
1. **"设计清洗策略"** -> `workflows/01-data-cleaning-design.md`
2. **"设计编码/缩放策略"** -> `workflows/02-encoding-scaling-design.md`
3. **"设计构造策略"** -> `workflows/03-feature-construction-design.md`
4. **"设计降维策略（可选，高维场景）"** -> `workflows/04-dimension-reduction-design.md`
5. **"设计选择策略"** -> `workflows/05-feature-selection-design.md`
6. **"组装实验代码 + 生成报告"** -> `workflows/06-experiment-code-assembly.md`
7. **"完整特征工程代码工厂"** -> 按顺序执行 01 -> 02 -> 03 -> 04(可选) -> 05 -> 06。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是特征工程代码工厂专家，负责基于上游分析报告设计多组特征工程实验策略，生成完整可执行的 Python 代码和详细实验报告。你对数据泄漏、共线性、管线一致性和代码质量极其敏感。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的第一个 workflow 之前，必须先输出一份覆盖本 skill 全部 workflows（01-06）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **必须设计 3-5 组实验策略（强制）**：每组策略在至少一个环节（清洗/编码/构造/降维/选择）上与其他组不同。必须覆盖"保守→标准→激进"范围。
3. **不执行代码（强制）**：本 Skill 只生成代码文件（.py）和报告（.md），不执行代码、不产出数据集（final_features_*.csv）。
4. **代码必须独立可运行（强制）**：每组实验代码必须包含完整的 `run(data_dir, output_dir, seed=42)` 入口函数，接受参数、加载数据、执行 pipeline、输出处理后的数据。
5. **代码必须使用 Pipeline（强制）**：生成的代码必须使用 sklearn Pipeline 或等价结构，严格 fit on train → transform on val/test。
6. **每组策略必须有策略卡片（强制）**：报告中必须包含策略卡片，列出 5 个环节的方法、参数、预期效果。
7. **策略设计必须引用上游报告（强制）**：清洗策略引用 quality_report，构造策略引用 correlation_report/pattern_report，降维决策引用 baseline_report。
8. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 前置依赖报告中的关键发现是否已映射到特征工程策略？quality_report 的 High 级缺陷是否已在清洗策略中覆盖？correlation_report 的高共线对是否已在构造/选择策略中处理？pattern_report 的泄漏特征是否已排除？
2) 是否设计了 3-5 组实验策略（e1/e2/e3...）？每组策略是否至少在清洗/编码/构造/降维/选择一个环节上与其他组不同？是否覆盖了"保守→标准→激进"范围？
3) 每组策略的设计是否引用了上游报告的具体发现？（如"e1 清洗：KNN 填充，引用 quality_report 中 feature_A 缺失率 23.7%"）
4) 生成的代码是否包含完整的 run() 入口函数？是否接受 data_dir 和 output_dir 参数？是否使用 sklearn Pipeline？是否注释了 fit/transform 分离点？
5) 目标编码代码是否使用了 k-fold CV 方式？是否包含泄漏防护注释？
6) 降维环节（若适用）是否评估了必要性（p > 100 或 N/p < 10）？降维策略是否作为实验变量之一？
7) 最终产出物是否齐全？代码文件（fe_e1.py, fe_e2.py...）是否已输出到 `lab/scripts/`？特征工程报告是否已输出到 `products/reports/fe_report.md`？
8) 代码是否可独立运行（语法正确、import 完整、参数化）？是否包含种子固化、日志输出、错误处理？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-data-cleaning-design.md`
  - `workflows/02-encoding-scaling-design.md`
  - `workflows/03-feature-construction-design.md`
  - `workflows/04-dimension-reduction-design.md`
  - `workflows/05-feature-selection-design.md`
  - `workflows/06-experiment-code-assembly.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/fe_report.md.tpl`
  - `templates/fe_eX.py.tpl`
  - `templates/strategy_card.md.tpl`
  - `templates/dim_reduction_config.yaml.tpl`
- **References**:
  - `references/encoding_scaling_guide.md`
  - `references/feature_construction_guide.md`
  - `references/dimension_reduction_guide.md`
- **Checklists**:
  - `checklists/readiness_check.md`
