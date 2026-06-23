# 评估代码生成 — 统一执行计划 (Unified Execution Plan)

## 1. 任务概述

| 字段 | 值 |
|------|----|
| Skill | `@evaluation-code-gen` (Phase 7) |
| 日期 | ${DATE} |
| 实验总数 | ${N_EXPERIMENTS} |
| FE 策略数 | ${N_FE_STRATEGIES} (e1/e2/...) |
| 候选模型数 | ${N_CANDIDATE_MODELS} |
| 任务类型 | ${TASK_TYPE} |
| 数据模态 | ${MODALITY} |

## 2. 本次涉及的 Workflows

| Workflow | 描述 | 强制产出物 |
|----------|------|-----------|
| 01-metrics-implementation | 评估指标实现与基线对比 | evaluate.py (每实验一个), baseline_eval.py |
| 02-interpretability | SHAP 可解释性分析代码生成 | shap_analysis.py (每实验一个) |
| 03-uncertainty-visualization | 不确定性量化与可视化代码生成 | uncertainty_analysis.py (每实验一个) |

## 3. 产出物对照表

### Workflow 01 — 评估指标实现

| 产出物 | 路径 | 强制/可选 | 确认 |
|--------|------|----------|------|
| 评估脚本（每个实验一个） | `lab/scripts/exp_{FE_ID}_{MODEL_ID}/evaluate.py` | 强制 | [ ] |
| 基线评估脚本（全局） | `lab/scripts/baseline_eval.py` | 强制 | [ ] |

### Workflow 02 — SHAP 可解释性

| 产出物 | 路径 | 强制/可选 | 确认 |
|--------|------|----------|------|
| SHAP 分析脚本（每个实验一个） | `lab/scripts/exp_{FE_ID}_{MODEL_ID}/shap_analysis.py` | 强制 | [ ] |

### Workflow 03 — 不确定性量化

| 产出物 | 路径 | 强制/可选 | 确认 |
|--------|------|----------|------|
| 不确定性分析脚本（每个实验一个） | `lab/scripts/exp_{FE_ID}_{MODEL_ID}/uncertainty_analysis.py` | 强制 | [ ] |

## 4. 分区声明

- **lab/**（过程文件）：所有 .py 脚本输出至 `lab/scripts/exp_*/` 目录，由后端工程回收执行。
- **products/**（最终交付）：本 Skill 不直接输出 products 文件，最终交付由 Phase 8 负责。

---

**确认记录**：

| 日期 | 确认人 | 结论 | 疑点与后续动作 |
|------|--------|------|---------------|
| ${DATE} | ${USER} | 通过/需修改 | |
