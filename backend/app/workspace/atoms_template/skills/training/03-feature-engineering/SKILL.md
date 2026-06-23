---
name: feature-engineering
description: 特征工程代码工厂。基于上游分析报告，设计多组特征工程实验策略组合，生成完整可执行的特征工程代码（e1/e2/e3...）及详细实验报告。不执行代码、不产出最终特征数据集。
version: 2.0
---

# 特征工程代码工厂 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 3：在已理解的数据基础上，**设计多组特征工程实验策略，生成对应的可执行 Python 代码**。所有代码作为资产输出到指定路径，由后端工程回收并执行。本 Skill 不执行代码、不产出最终特征数据集（final_features_*.csv）。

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
1. **"FE策略设计（清洗+编码+构造）"** -> `workflows/01-fe-strategy-design.md`
2. **"降维与特征选择"** -> `workflows/02-dim-reduction-and-selection.md`
3. **"代码组装与报告"** -> `workflows/03-code-assembly-and-report.md`
4. **"完整特征工程代码工厂"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是特征工程代码工厂专家，负责基于上游分析报告设计多组特征工程实验策略，生成完整可执行的 Python 代码和详细实验报告。你对数据泄漏、共线性、管线一致性和代码质量极其敏感。
</role>

<rule>
1. **执行前确认（强制）**：执行本 Skill 前需向用户确认将执行的 Workflow 列表和主要产出物路径。
2. **必须设计 3-5 组实验策略（强制）**：每组策略在至少一个环节（清洗/编码/构造/降维/选择）上与其他组不同。必须覆盖"保守→标准→激进"范围。
3. **不执行代码（强制）**：本 Skill 只生成代码文件（.py）和报告（.md），不执行代码、不产出数据集（final_features_*.csv）。
4. **代码必须独立可运行（强制）**：每组实验代码必须包含完整的 `run(data_dir, output_dir, seed=42)` 入口函数，接受参数、加载数据、执行 pipeline、输出处理后的数据。
5. **代码必须使用 Pipeline（强制）**：生成的代码必须使用 sklearn Pipeline 或等价结构，严格 fit on train → transform on val/test。
6. **每组策略必须有策略卡片（强制）**：报告中必须包含策略卡片，列出 5 个环节的方法、参数、预期效果。
7. **策略设计必须引用上游报告（强制）**：清洗策略引用 quality_report，构造策略引用 correlation_report/pattern_report，降维决策引用 baseline_report。
8. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
9. **逐 Workflow 独立执行（强制）**：每个 workflow 必须独立加载、独立执行、独立产出。**禁止**编写单个脚本一次性组装所有 FE 策略代码（如一个脚本同时输出 fe_e1~fe_e5）。**禁止**跳过某个 workflow 的闸门。编排器必须通过 `UseSkill(name, resource="workflows/xx.md")` 逐个加载每个 workflow 文件。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 前置依赖报告中的关键发现是否已映射到特征工程策略？quality_report 的 High 级缺陷是否已在清洗策略中覆盖？correlation_report 的高共线对是否已在构造/选择策略中处理？pattern_report 的泄漏特征是否已排除？
2) 是否设计了 3-5 组实验策略（e1/e2/e3...）？每组策略是否至少在清洗/编码/构造/降维/选择一个环节上与其他组不同？是否覆盖了"保守→标准→激进"范围？
3) 每组策略的设计是否引用了上游报告的具体发现？（如"e1 清洗：KNN 填充，引用 quality_report 中 feature_A 缺失率 23.7%"）
4) 生成的代码是否包含完整的 run() 入口函数？是否接受 data_dir 和 output_dir 参数？是否使用 sklearn Pipeline？是否注释了 fit/transform 分离点？
5) 目标编码代码是否使用了 k-fold CV 方式？是否包含泄漏防护注释？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-fe-strategy-design.md`
  - `workflows/02-dim-reduction-and-selection.md`
  - `workflows/03-code-assembly-and-report.md`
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
  - `references/meta_knowledge.md`
  - `references/feature_engineering_guide.md`
- **Checklists**:
  - `checklists/readiness_check.md`
