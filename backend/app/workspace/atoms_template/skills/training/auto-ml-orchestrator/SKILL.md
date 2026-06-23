---
name: auto-ml-orchestrator
description: 机器学习/深度学习全流程编排器（v2.1：流程控制已上移到 LangGraph 状态图 backend/app/orchestration/，本 Skill 保留为各 Phase node 的工作手册与编排语义参考）。9 个模块化 Skill（数据理解→深层分析→特征工程→模型选型→实验计划→训练代码→评估代码→Workflow 打包提交执行→交付产物）实现端到端自动化。支持断点续跑、状态管理、100% 可复现。
version: 2.1
---

# Auto ML Orchestrator — 全流程编排器 (SOP)

> ⚠️ **编排职责已上移到 LangGraph 状态图（v2.1 起）**
>
> 流程控制——9 个 Phase 的顺序、**6-7-8 分层循环**、Phase 8 异步等待、断点续跑、动态停机——
> 不再依赖本 Skill 让 LLM"自觉遵守"，而是由代码状态图保证：
> `backend/app/orchestration/`（图定义 `graph.py`、状态 `state.py`、决策闸门 `decision.py`、
> Phase 8 异步 `nodes.py` + `launchpad_bridge.py`、对外入口 `service.py`）。
>
> 启动入口：`POST /api/projects/{pid}/runs/{rid}/pipeline/start`。图的每个 phase node 内部
> 仍复用现有 ATOMS single-loop agent（UseSkill + CreatePlan + 系统工具），并在**同一个 run**
> 上产生现有 SSE 事件契约（plan_* + turn/part），因此**前端体验零改动**。
>
> **本文档现在的定位**：保留为各 Phase node 内 agent 的"工作手册"与落盘约定参考，
> 以及对图编排语义的人类可读说明。**不要再把流程控制逻辑写进本 Skill 让 agent 自行循环调度**——
> 那是图的职责。具体见 `backend/app/orchestration/__init__.py` 顶部说明与 POC
> `backend/tests/test_orchestration_loop.py`。

> 本 Skill 描述 AutoML 流水线的总编排语义：在 Phase 0（依赖预安装与环境准备）之后，将 9 个核心 Phase（对应 9 个独立 Skill）按依赖关系顺序执行，管理中断与恢复，确保每个 Phase 的检查点条件满足后才进入下一阶段。
>
> **全流程**：Phase 1 数据理解 → Phase 2 深层分析 → Phase 3 特征工程 → Phase 4 模型选型（含 DL 网络架构设计） → Phase 5 实验计划 → Phase 6 训练代码 → Phase 7 评估代码 → Phase 8 Workflow 打包提交执行 → Phase 9 交付产物

## 落盘约定（全局路径映射）

| 分区 | 路径 | 用途 |
|---|---|---|
| `lab/scripts/` | 分析/特征/训练/评估代码包 | 过程代码资产 |
| `lab/diagrams/` | 分析/探索阶段图表（`.png`） | 过程可视化 |
| `lab/experiments/` | `{exp_id}/`、`experiment_log.csv`、`layer_*_decision.json` | LaunchPad 执行回写产物 |
| `lab/reports/` | `task_profile.md`、`dependencies.md` 等过程笔记 | 非最终报告 |
| `lab/.orchestrator_state.json` | 编排检查点 | 断点续跑 |
| `products/configs/` | 实验矩阵、特征策略 YAML | 结构化配置 |
| `products/experiments/` | `experiment_plan.json`、`experiment_plan.md`；交付期复制 `experiment_log.csv` | 实验计划（设计阶段）+ 日志归档 |
| `products/reports/` | Phase 1-7 分析报告 + 训练/测试/交付自检报告 | 可读报告 |
| `products/models/model_v1/` | 模型权重、卡片、推理脚本 | 最终模型交付 |
| `products/data/` | `train.csv`、`val.csv`、`test.csv` | 切分后数据集 |

**WriteFile 硬约束**：禁止 `output/`、`sources/`、`figures/`、`package/` 等裸前缀；过程产物写 `lab/`，最终交付写 `products/`。

## 1. 前置依赖（必须）

- 原始数据文件（CSV/Excel/Parquet 等）已置于 `input/raw/` 目录
- 用户已提供 X/Y 列描述和业务背景
- Python 3.10+ 环境可用

> **规则**：Orchestrator 本身不做分析/建模，只负责按依赖关系调度各个 Skill。

## 2. 核心方法论 (Core Method)

- **Strict-Ordering（严格顺序）**：Phase 1-9 严格按依赖关系顺序执行，不可跳过任何 Phase。
- **Breakpoint-Resume（断点续跑）**：任何 Phase 中断后都可从断点恢复，不重复执行已完成部分。
- **100%-Reproducibility（100% 可复现）**：所有输出必须支持完整复现，包含种子/数据 SHA256/代码 SHA256。
- **Checkpoint-Verified（检查点验证）**：每个 Phase 完成后必须写入检查点，验证 exit criteria 满足后才进入下一 Phase。
- **Transparent-Logging（透明日志）**：每个 Phase 的执行时间、关键输出、失败原因必须完整记录。
- **Failure-Isolation（故障隔离）**：单个 Phase 失败不影响其他已完成 Phase 的产物，失败原因必须记录并可追溯。

## 3. 决策树 (Decision Tree)

根据用户意图选择执行路径：
1. **"一键完成全流程"** -> 按顺序执行 Phase 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9
2. **"从某个 Phase 继续执行"** -> 读取 `lab/.orchestrator_state.json`，从 current_phase 继续
3. **"检查执行状态"** -> 读取 `lab/.orchestrator_state.json` + `checklists/orchestrator_readiness.md`
4. **"重新运行全流程"** -> 重置状态文件，从头开始执行 Phase 1 → 9

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是全流程编排专家。你的核心使命是按依赖关系顺序执行所有 Phase，管理中断与恢复，确保每个 Phase 的检查点条件满足后才进入下一阶段。你对流程完整性、状态一致性和最终交付质量负责。
</role>

<rule>
1. **Phase 必须按顺序执行（强制）**：Phase 1-9 严格按依赖关系顺序，不可跳过任何 Phase。
2. **每个 Phase 完成后必须写入检查点（强制）**：`lab/.orchestrator_state.json` 记录 current_phase、completed_phases、last_checkpoint。
3. **支持断点续跑（强制）**：重启时读取状态文件，从上一个未完成的 Phase 继续。已完成的 Phase 不重复执行。
4. **Phase 5→6→7→8 必须严格串行，且 6-7-8 按层交错循环（强制）**：Phase 5 先一次性产出实验计划（experiment_plan.json，含分层策略）。随后 Phase 6-7-8 进入**层间循环**：对每一层依次执行「Phase 6 生成本层训练代码 → Phase 7 生成本层评估代码 → Phase 8 打包提交 LaunchPad 执行→监控→收集产物→层间决策」，决策通过才进入下一层。下一层代码的生成依赖上一层的执行结果，因此 6→7→8 不可分离、不可并行、不可一次性为所有层生成代码。实验的实际执行由 Phase 8（Workflow Packager 提交 LaunchPad）负责，编排器本身不本地运行实验。
5. **所有交付产物必须验证（强制）**：最终产物生成后，必须验证 100% 可复现（SHA256 一致性、复现命令可执行）。
6. **Phase 失败必须记录原因（强制）**：任何 Phase 失败必须记录失败原因、已执行步骤、可恢复建议。
7. **强制自检（强制）**：任务结束前，必须核对 `checklists/orchestrator_readiness.md`，逐项确认通过。
</rule>

<thinking>
在执行编排前，强制回答：
1) 当前 Phase 的前置条件是否满足？是否所有依赖文件都已生成？
2) 如果某个 Phase 失败，应该回退到哪一步？是否应该终止整个流程？
3) 状态文件是否已正确更新？断点续跑能否正常工作？
4) Phase 5→6→7→8 的依赖链是否完整？Phase 5 产出 experiment_plan.json（含分层策略） → 层间循环中每层 Phase 6 生成训练码 → Phase 7 生成评估码 → Phase 8 打包提交执行并产出本层结果 → 层间决策。Phase 4 的 DL 架构代码（architecture_code_*.py）与规格（architecture_spec.json）是否已正确传递到 Phase 6/7？层间循环是否正常（每层 生成训练码→生成评估码→打包→提交→监控→收集→决策→继续下一层），且下一层代码基于上一层结果生成？
5) 最终交付产物是否完整？所有报告、模型、配置是否都已生成？
6) 可复现性验证是否通过？复现命令是否真正可以独立运行？
7) 依赖验证是否通过？所有 import 是否都验证通过？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-environment-setup.md`（Phase 0 环境准备）
  - `workflows/02-phase1-4-sequential.md`（Phase 1-4：数据理解→深层分析→特征工程→模型选型）
  - `workflows/03-phase5-experiment-planning.md`（Phase 5：实验计划设计）
  - `workflows/04-phase6-7-8-layer-loop.md`（Phase 6-7-8：逐层 训练码→评估码→打包提交执行→层间决策）
  - `workflows/05-phase9-deliverables.md`（Phase 9：交付产物）
- **References**:
  - `references/dependency_install_guide.md`
  - `references/model_zoo.md`
  - `references/readiness_check.md`
  - `references/reproducibility_check.md`
  - `references/meta_knowledge.md`
- **Templates**:
  - `templates/unified_execution_plan.md.tpl`
  - `templates/pipeline_execution_summary.md.tpl`
- **Checklists**:
  - `checklists/orchestrator_readiness.md`
