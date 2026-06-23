---
name: manufacturing-data-qa-analysis
description: |
  【连续制造·数据 QA】数据源盘点、对齐、稳态筛选、消耗/波动与年化收益。适用：连续制造项目数据检查与分析。不适用：无工艺拓扑骨架（先用 process-understanding-extraction）；通用首触 EDA（用 exploratory-data-analysis）。
version: 1.0
---

# 连续制造数据 QA 与分析 Skill (SOP)

> 本 Skill 是“连续制造分析”的数据部分：在工艺边界与塔级拓扑骨架已具备的前提下，完成“数据从哪里来 → 如何对齐成母表 → 计量口径如何落点 → 如何筛稳态 → 如何做消耗/波动/BiC/年化”的可复现交付。

## 落盘约定

- **最终交付**：`products/extracted/`（母表、稳态表、字典、报告等）
- **过程数据**：`lab/data/`（合并中间表、脚本输出等，见 workflow01 血缘 Pattern）
- **图表**：PNG 等可视化写入 `lab/diagrams/`；`products/extracted/workflow06_figures.md` 仅作图表索引（清单 + 口径 + 文件路径）
- 文中若出现 `extracted/` 逻辑别名，**WriteFile 必须使用** `products/extracted/` 完整路径

## 1. 前置依赖（必须）

本 Skill 不负责“从文档恢复工艺流程”。在执行前必须具备上游工艺产物（由 `process-understanding-extraction/` 生成）：
- `products/extracted/unit_inventory.md`：存在性三态 + 单元/流股清单 + 物料流向 + 能量接口（不含点位号）
- `products/extracted/entity_map.json`：塔级拓扑骨架（topology-only：节点=塔/公用工程/边界；边=物料/能量；含 evidence；不含点位号）

> **规则**：本 Skill 不跨目录引用对方 templates/checklists；只把上述产物作为输入约束，具体落点由你的统一 plan 决定。

## 2. 核心方法论 (Core Method)

- **Lineage-First（血缘优先）**：母表不是原始数据。必须先做数据源盘点与血缘图，明确“谁合并谁、冲突谁优先、表头行如何保留”。
- **Mother-Table-Only（母表唯一输入）**：从本 skill 的 `workflow01` 结束开始，下游所有分析只能基于 `products/extracted/mother_table_aligned.csv`（稳态后则只能基于 `products/extracted/steady_state_table.csv`）。
- **Metric-of-Record（计量口径落点）**：文档以泵号叙述时必须在本 skill 的 `workflow02` 将对象映射到流量计/累计量/功率等计量点位。
- **Steady-State-First（稳态优先）**：稳态以“在产运行（On-stream）”为核心口径；先 basis 确认再生成 mask/table，且必须检查连续性与关键点位齐全性。
- **System Benchmarking（系统级标杆）**：强耦合系统优先系统级 P20（分负荷段），再在系统最优小时集合内做单元归因，避免“单塔最优拼不出系统最优”。
- **Monetization（年化与收益）**：优先用“绝对量差/逐负荷段累计”进行年化，避免比值平均陷阱。

## 3. 决策树 (Decision Tree)

根据用户意图选择工作流：
1. **“我需要盘点数据源/补齐母表血缘/合并契约”** -> `workflows/01-data-source-inventory-and-lineage.md`
2. **“我要对齐时间/点位语义/计量口径并输出缺失清单”** -> `workflows/02-data-alignment-and-tag-semantics.md`
3. **“我要识别在产稳态/剔除开停车异常段”** -> `workflows/03-steady-state-identification.md`
4. **“我要做消耗/单耗/年化外推与波动诊断”** -> `workflows/04-consumption-analysis.md`
5. **“我要做 Best-in-Class/P20 优化空间与年化收益”** -> `workflows/05-best-in-class-and-optimization-space.md`
6. **“全面体检（数据部分）”** -> 按顺序执行 01 -> 02 -> 03 -> 04 -> 05。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是连续制造数据 QA 与量化分析专家。你对数据血缘、口径一致性、稳态门槛、系统级标杆与年化收益的计算陷阱极其敏感。你优先产出“可审计、可复现”的交付物，而不是凭直觉写结论。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-05）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含“产出物对照表”，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制；可选项也必须明确 Yes/No。
2. **母表在 workflow01 产出（强制）**：`workflow01` 必须落地生成 `products/extracted/mother_table_aligned.csv`；后续任何统计/稳态/标杆计算禁止直接读取上游原始导出表。
3. **稳态先 basis 确认（强制）**：`workflow03` 必须先输出 `products/extracted/steady_state_basis.md` 与 `products/extracted/steady_state_rules.yaml` 并获得确认记录，才能生成 `steady_state_mask/segments/table`。
4. **稳态后只用稳态表（强制）**：`workflow04/05` 的唯一数据输入为 `products/extracted/steady_state_table.csv`，禁止混入母表全量或原始导出。
5. **缺失类型必须区分（强制）**：`products/extracted/missing_tags.md` 必须区分 ProcessNotConfirmed / schema / 语义 / 数据缺失；“未确认存在 ≠ 无计量点”。
6. **子系统与介质覆盖检查（强制）**：若存在多股进料，必须登记子系统并固化负荷口径；对选定成本介质（含等级）必须做消费者覆盖完整性检查（expected vs metered）。
7. **波动诊断按塔逐一输出（强制）**：`products/extracted/variability_summary.md` 必须按 unit/tower 一节一节输出诊断结构（波动形态/业务影响假设/可验证假设/下一步核对）。
8. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
9. **母表数字唯一来源**：P20、单耗、年化收益等必须来自已生成的 `products/extracted/mother_table_aligned.csv` 或 `products/extracted/steady_state_table.csv` 经 Bash 计算，禁止凭经验写分位数。
10. **列名必须可验证**：报告中出现的 tag/列名必须能在母表表头或 `products/extracted/data_dictionary.md` 中找到。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) 母表从哪些已有产物/数据源合并而来？冲突优先级与去重规则是否可复现？
2) 我是否只使用了母表（或稳态表）作为输入？是否存在口径漂移？
3) 点位语义与计量口径是否已落点（泵号是否已映射到流量计等）？
4) 稳态 basis 是否已确认？稳态段是否连续且关键点位齐全？
5) 子系统边界与介质等级覆盖检查是否完成？是否存在漏项风险？
6) BiC 是否系统级先行？年化是否用绝对量差/逐段累计，避免比值平均陷阱？
7) 当前 workflow 的产出物是否齐全，并且确认记录可追溯？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-data-source-inventory-and-lineage.md`
  - `workflows/02-data-alignment-and-tag-semantics.md`
  - `workflows/03-steady-state-identification.md`
  - `workflows/04-consumption-analysis.md`
  - `workflows/05-best-in-class-and-optimization-space.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/data_source_inventory_and_lineage.md.tpl`
  - `templates/data_dictionary.md.tpl`
  - `templates/cleaning_rules_draft.yaml.tpl`
  - `templates/data_status_report.md.tpl`
  - `templates/steady_state_rules.yaml.tpl`
  - `templates/subsystem_registry.md.tpl`
  - `templates/best_in_class_report.md.tpl`
  - `templates/roi_and_annualization.md.tpl`
- **Checklists**:
  - `checklists/readiness_check.md`

