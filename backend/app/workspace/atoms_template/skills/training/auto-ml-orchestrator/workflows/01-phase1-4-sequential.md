# Workflow 1: Phase 1-4 顺序执行（数据 → 分析 → 特征 → 选型）

## 1. 目标
按顺序执行数据理解、深层分析、特征工程、模型选型四个 Phase。

## 1.5 Skill 加载协议（强制，适用于每个 Phase）

> **核心原则**：编排器**不替代**子 Skill 执行任务。编排器的职责是**加载**子 Skill、**驱动**执行顺序、**验证**退出条件。子 Skill 的 SOP、workflow 步骤、闸门约束必须通过 UseSkill 加载到上下文中才能生效。

**每个 Phase 的执行必须遵循以下 4 步加载协议**：

```
Step A: 加载子 Skill
  → UseSkill("01-data-understanding")
  → 此时 SKILL.md 的角色、规则、决策树、thinking 块全部进入上下文

Step B: 逐个加载并执行 Workflow（禁止跳过、禁止合并）
  → UseSkill("01-data-understanding", resource="workflows/01-data-loading-and-profiling.md")
  → 按该 workflow 的步骤逐步执行
  → 执行到闸门 → 确认产出物齐全 → 填写确认记录
  → UseSkill("01-data-understanding", resource="workflows/02-schema-and-task-definition.md")
  → ...重复直到所有 workflow 完成

Step C: 过程验证（不仅检查文件存在，还检查过程合规）
  → 检查每个 workflow 的确认记录是否已填写
  → 检查每个 workflow 的产出物是否独立生成（非一次性批量产出）

Step D: 写入 checkpoint
```

**禁止的写法**：
- ❌ "触发 01-data-understanding skill"（含糊，不加载 SOP）
- ❌ "我来替 Phase 1 把活干了"（绕过子 Skill 的过程约束）
- ❌ 写一个 `phase1_all.py` 一次性产出所有报告（违反逐 workflow 执行规则）

---

## 2. 详细步骤

### Step 1: Phase 1 数据理解

**Step A: 加载子 Skill**
```
UseSkill("01-data-understanding")
```

**Step B: 逐个加载并执行 Workflow**

| 顺序 | 加载指令 | 产出物 | 闸门确认 |
|------|---------|--------|---------|
| WF01 | `UseSkill("01-data-understanding", resource="workflows/01-data-loading-and-profiling.md")` | `data_profile_report.md` | 闸门通过后进入 WF02 |
| WF02 | `UseSkill("01-data-understanding", resource="workflows/02-schema-and-task-definition.md")` | `schema_report.md` | 闸门通过后进入 WF03 |
| WF03 | `UseSkill("01-data-understanding", resource="workflows/03-quality-assessment.md")` | `quality_report.md` | 闸门通过后进入 WF04 |
| WF04 | `UseSkill("01-data-understanding", resource="workflows/04-data-split.md")` | `data_split_plan.md` + train/val/test.csv | 最终闸门 |

> **禁止**：禁止不加载子 Skill 的 workflow 文件就自行执行。禁止用一个脚本一次性完成所有 4 个 workflow。

**Step C: 过程验证**

退出条件不仅检查文件存在，还检查过程合规：

产出物检查（文件存在性）：
- [ ] `products/reports/data_profile_report.md` 已生成（含统计画像、SHA256）
- [ ] `products/reports/schema_report.md` 已生成（含列类型/单位/缺失率审计）
- [ ] `products/reports/quality_report.md` 已生成（含通过/不通过结论 + 缺陷清单）
- [ ] `products/reports/data_split_plan.md` 已生成（含 train/val/test 切分比例、随机种子、分层策略）
- [ ] 原始数据文件 `input/raw/` 下存在且非空

过程合规检查（新增）：
- [ ] 每个 workflow（WF01-WF04）的报告中**确认记录段落已填写**（日期/确认人/结论不为空）
- [ ] 4 个 workflow 是**逐个执行**的（非一次性批量产出）——验证方式：确认记录中的时间戳应有先后顺序
- [ ] 每个 workflow 的产出物**内容与该 workflow 的步骤描述匹配**（不是泛泛的模板填充）

**Step D: 写入 checkpoint**

---

### Step 2: Phase 2 深层分析

**Step A: 加载子 Skill**
```
UseSkill("02-deep-analysis")
```

**Step B: 逐个加载并执行 Workflow**

| 顺序 | 加载指令 | 产出物 | 闸门确认 |
|------|---------|--------|---------|
| WF01 | `UseSkill("02-deep-analysis", resource="workflows/01-advanced-correlation-analysis.md")` | `correlation_report.md` | 闸门通过后进入 WF02 |
| WF02 | `UseSkill("02-deep-analysis", resource="workflows/02-multivariate-patterns.md")` | `pattern_report.md` | 闸门通过后进入 WF03 |
| WF03 | `UseSkill("02-deep-analysis", resource="workflows/03-baseline-definition.md")` | `baseline_report.md` | 最终闸门 |

**Step C: 过程验证**

产出物检查：
- [ ] `products/reports/correlation_report.md` 已生成（含相关性矩阵、高相关对清单）
- [ ] `products/reports/pattern_report.md` 已生成（含多变量模式、泄漏检测、分布偏移）
- [ ] `products/reports/baseline_report.md` 已生成（含基线模型定义、可学性评分）

过程合规检查：
- [ ] 每个 workflow 的确认记录段落已填写
- [ ] 三种相关性方法（Pearson/Spearman/互信息）结果**独立记录**（非合并为一段）
- [ ] 可学性评分的 5 个分项分数**逐一列出**（非只给总分）

**Step D: 写入 checkpoint**

---

### Step 3: Phase 3 特征工程

**Step A: 加载子 Skill**
```
UseSkill("03-feature-engineering")
```

**Step B: 逐个加载并执行 Workflow**

| 顺序 | 加载指令 | 产出物 | 闸门确认 |
|------|---------|--------|---------|
| WF01 | `UseSkill("03-feature-engineering", resource="workflows/01-fe-strategy-design.md")` | `cleaning_strategy.md` + `encoding_scaling_strategy.md` + `construction_strategy.md` | 闸门通过后进入 WF02 |
| WF02 | `UseSkill("03-feature-engineering", resource="workflows/02-dim-reduction-and-selection.md")` | `dim_reduction_strategy.md` + `selection_strategy.md` | 闸门通过后进入 WF03 |
| WF03 | `UseSkill("03-feature-engineering", resource="workflows/03-code-assembly-and-report.md")` | `fe_e1.py`~`fe_e5.py` + `fe_report.md` | 最终闸门 |

**Step C: 过程验证**

产出物检查：
- [ ] `lab/scripts/fe_e1.py` ~ `fe_e5.py` 已生成（5 组可执行特征工程代码）
- [ ] `products/reports/fe_report.md` 已生成（含 5 组策略对比、差异矩阵、预期效果、代码使用说明）
- [ ] 代码语法验证通过（每组代码 import 无报错、run() 函数存在、argparse 完整）
- [ ] **确认：未执行任何代码、未产出任何数据集（final_features_*.csv）**

过程合规检查：
- [ ] 3 个 workflow 是**逐个执行**的，每个策略段落独立生成（非一次性组装全部代码）
- [ ] 每个 workflow 的策略卡片已独立输出（`cleaning_strategy.md`、`encoding_scaling_strategy.md`、`dim_reduction_strategy.md`、`selection_strategy.md` 等分别存在）
- [ ] 策略设计**引用了上游报告**的具体发现（如 "e1 清洗：KNN 填充，引用 quality_report 中 feature_A 缺失率 23.7%"）

**Step D: 写入 checkpoint**

---

### Step 4: Phase 4 模型选型

**Step A: 加载子 Skill**
```
UseSkill("04-model-selection")
```

**Step B: 逐个加载并执行 Workflow**

| 顺序 | 加载指令 | 产出物 | 闸门确认 |
|------|---------|--------|---------|
| WF01 | `UseSkill("04-model-selection", resource="workflows/01-task-profiling.md")` | `task_profile.md` | 闸门通过后进入 WF02 |
| WF02 | `UseSkill("04-model-selection", resource="workflows/02-model-matching.md")` | `candidate_models.md` | 闸门通过后进入 WF03 |
| WF03 | `UseSkill("04-model-selection", resource="workflows/03-experiment-matrix.md")` | `layer1_experiments.json` | 闸门通过后进入 WF04 |
| WF04 | `UseSkill("04-model-selection", resource="workflows/04-selection-report.md")` | `model_selection_report.md` | 闸门通过后进入 WF05（条件） |
| WF05 | `UseSkill("04-model-selection", resource="workflows/05-neural-architecture-design.md")` | `architecture_code_*.py` + `architecture_spec.json` | 最终闸门（仅当候选含 DL 模型时执行） |

**Step C: 过程验证**

产出物检查：
- [ ] `lab/reports/task_profile.md` 已生成（任务画像）
- [ ] `lab/reports/candidate_models.md` 已生成（候选模型清单，3-6 个）
- [ ] `products/reports/model_selection_report.md` 已生成（含候选模型选择理由、实验矩阵、排除记录）
- [ ] `products/reports/model_capability_matrix.md` 已生成（模型能力矩阵）
- [ ] 候选模型数量在 3-6 个范围内（基线 1-2 + 主力 2-3 + 探索 1-2）
- [ ] 若候选含 DL 模型：`lab/scripts/architecture_code_*.py` 已生成，`lab/reports/architecture_spec.json` 已生成

过程合规检查：
- [ ] 每个模型的**选择理由和排除理由都关联了具体数据特征或约束**（非泛泛描述）
- [ ] 4 级过滤（任务→模态→规模→约束）**逐步执行并有中间结果记录**
- [ ] 若 WF05 执行：每个 DL 架构的**架构规模与数据规模匹配**（N<5K→浅层，5K-50K→中等，>50K→加深）

**Step D: 写入 checkpoint**

## 3. 产出物
- Phase 1-4 的所有报告和配置
- 编排状态文件更新（completed_phases: [1,2,3,4]）

## 闸门确认 (Gate Check)
- [ ] Phase 1 产物齐全 + 过程合规：`data_profile_report.md` / `schema_report.md` / `quality_report.md` / `data_split_plan.md` + train/val/test.csv，4 个 workflow 确认记录已填写且时间戳有先后顺序
- [ ] Phase 2 产物齐全 + 过程合规：`correlation_report.md` / `pattern_report.md` / `baseline_report.md`，三种相关性方法结果独立记录，可学性评分 5 个分项逐一列出
- [ ] Phase 3 产物齐全 + 过程合规：`fe_e1.py`~`fe_e5.py` + `fe_report.md`，代码语法验证通过，策略卡片（cleaning / encoding_scaling / dim_reduction / selection）分别存在，策略引用上游报告具体发现，未执行代码/未产出数据集
- [ ] Phase 4 产物齐全 + 过程合规：`task_profile.md` / `candidate_models.md` / `model_selection_report.md` / `model_capability_matrix.md`，候选模型 3-6 个，4 级过滤逐步执行并有中间结果记录，选择/排除理由关联具体数据特征或约束
- [ ] 若 Phase 4 候选含 DL 模型：`architecture_code_*.py` + `architecture_spec.json` 已生成，架构规模与数据规模匹配
- [ ] `lab/.orchestrator_state.json` 已更新（completed_phases: [1,2,3,4]）
- [ ] 可进入下一 Workflow
