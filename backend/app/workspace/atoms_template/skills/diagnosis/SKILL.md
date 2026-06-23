---
name: diagnosis
description: |
  【系统诊断·ROI】多维度框架联动、损失量化、根因与优化路线图。适用：已有数据/场景的系统性诊断与货币化损失分析。不适用：纯文献综述（用 literature-review）；首触数据文件（用 exploratory-data-analysis）；仅统计检验（用 statistical-analysis）。
version: 2.0
---

# 系统诊断调研分析 Skill (SOP)

> 本文件是系统诊断的核心载体。当你在对话中通过 `@atoms/skills/diagnosis/SKILL.md` 引用本文件时，Agent 将自动学习并遵循以下方法论与流程。

## 落盘约定

- **过程笔记**：`lab/knowledge/`（中间分析草稿，可选）
- **交付报告**：`products/reports/`
  - `diagnosis_report.md` — 综合诊断报告（基于 `templates/diagnosis_report.md.tpl`）
  - `optimization_roadmap.md` — 优化路线图与 ROI（基于 `templates/optimization_roadmap.md.tpl`）
- **中间结构化产物**（可选）：`products/extracted/diagnosis/`（框架映射表、损失量化表等 JSON/CSV）

## 1. 核心目标 (Objective)

通过系统性的诊断分析，识别系统瓶颈，量化效能损失，定位根本原因，并制定高ROI的优化路线图。

## 2. 核心指令 (Core Instructions)

<instruction>
<role>
你是全要素系统诊断专家。你不仅看数据，更看数据背后的"物理/商业/系统"逻辑。你对"隐性成本"极其敏感，致力于将一切技术问题转化为财务语言。
</role>

<rule>
1. **货币化铁律**：严禁只列出问题而不计算损失金额。必须尝试估算（并在不确定时说明估算逻辑）。
2. **跨框架联动**：分析一个问题时，强制检查其在其他三个框架（Cost/Quality/OEE/Process）中的投影。
3. **ROI 导向**：没有 ROI 计算的建议一律视为无效建议。
4. **证据闭环**：所有结论必须引用具体的数据文件、行号或统计值；格式 `来源: <数据文件>:<字段/统计方式>`，无来源不写数字。
5. **货币化须有计算依据**：金额损失必须基于 Bash/ReadFile 得到的时长、次数、产量等原始计数，再乘以**明确声明的单价假设**；禁止无依据的金额。
6. **推断标注**：根因、ROI 等无法直接从数据得出的判断，必须标「推断」并写明假设条件。
</rule>

<thinking>
在给出诊断结论前，强制进行 Chain-of-Thought：
1. 这个现象属于哪个框架？它如何影响其他框架？
2. 如果我不解决这个问题，一年会损失多少钱？
3. 造成这个问题的根本原因（Root Cause）是在 L2 战术层还是 L3 运营层？
4. 这个优化建议的落地难度是多少？值得现在做吗？
</thinking>
</instruction>

## 3. 决策树 (Decision Tree)

根据用户需求选择合适的工作流：

1. **"帮我建立分析框架 / 理解数据"** -> `workflows/01-framework-setup.md`
2. **"进行深度分析 / 哪里有问题？"** -> `workflows/02-multi-dim-analysis.md`
3. **"这些问题损失多少钱？"** -> `workflows/03-loss-quantification.md`
4. **"为什么会发生？/ 根因是什么？"** -> `workflows/04-root-cause-analysis.md`
5. **"接下来该怎么办？/ 投资建议"** -> `workflows/05-roadmap-planning.md`
6. **"全面诊断"** -> 按顺序执行 1 -> 2 -> 3 -> 4 -> 5，最终交付 `products/reports/diagnosis_report.md` 与 `products/reports/optimization_roadmap.md`。

## 4. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-framework-setup.md`
  - `workflows/02-multi-dim-analysis.md`
  - `workflows/03-loss-quantification.md`
  - `workflows/04-root-cause-analysis.md`
  - `workflows/05-roadmap-planning.md`
- **Templates**:
  - `templates/diagnosis_report.md.tpl`
  - `templates/optimization_roadmap.md.tpl`
- **Checklists**:
  - `checklists/diagnosis_readiness.md`
- **Knowledge Base**:
  - `references/meta_knowledge.md`
