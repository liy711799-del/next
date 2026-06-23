---
name: workflow-packager
description: Workflow Package 打包与提交专家。将 Phase 6/7 生成的实验代码包按层打包为 LaunchPad workflow package（workflow.yaml + scripts/），通过 TriggerWorkflow 提交到训推引擎执行，收集产物回写。覆盖打包规约（writing.md）、提交前预检与产物分析（verifying.md）、分层提交循环（workflows/）。
version: 1.0
---

# Workflow Packager — 打包与提交 Skill (SOP)

> 本 Skill 是 AutoML 流水线的 Phase 8（执行阶段）：读取 Phase 5 的实验计划（experiment_plan.json）、Phase 6 的训练代码包（lab/scripts/exp_*/train.py + config.json）、Phase 7 的评估代码包（lab/scripts/exp_*/evaluate.py），**按层打包为 LaunchPad workflow package，提交到训推引擎执行，收集产物回写**。采用"逐层打包→提交→等待终态→决策→继续下一层"的循环模式。本 Skill 不负责代码生成或实验设计，只负责打包、提交、监控、产物收集。

## 落盘约定

- **Workflow Package**：`lab/workflows/<layer_package_name>/`（`workflow.yaml` + `scripts/`）
- **LaunchPad 回写产物**：`lab/experiments/{exp_id}/`（metrics、权重、train.log）、`lab/experiments/{exp_id}/eval/`（评估结果）、`lab/experiments/layer_*_decision.json`、`lab/experiments/experiment_log.csv`
- **WriteFile 硬约束**：禁止 `output/`、`package/`、`package.zip` 等裸前缀；实验计划只读 `products/experiments/`，执行产物只写 `lab/experiments/`

## 1. 前置依赖（必须）

本 Skill 依赖上游 Skill 的交付物：
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含分层策略、决策闸门、超参空间）
- `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）
- `lab/scripts/exp_*/train.py`（Phase 6 生成的训练脚本）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的实验配置）
- `lab/scripts/exp_*/evaluate.py`（Phase 7 生成的评估脚本）
- `lab/scripts/exp_*/shap_analysis.py`（Phase 7 生成的 SHAP 分析脚本）
- `lab/scripts/exp_*/uncertainty_analysis.py`（Phase 7 生成的不确定性分析脚本）
- `input/raw/train.csv` / `val.csv` / `test.csv`（workspace 数据，已通过 workspace:// 引用）

> **规则**：本 Skill 不做代码生成或实验设计。本 Skill 的唯一职责是把已生成的代码正确打包成 LaunchPad package，提交执行，并收集产物。

## 2. 核心方法论 (Core Method)

- **Layer-by-Layer-Packaging（逐层打包）**：按 experiment_plan.json 的 experiment_strategy.layers 顺序，逐层生成 workflow package。每层一个独立 package，包含 train → decision_gate → evaluate 三个 task 的 DAG。禁止一次性打包所有层。
- **Subprocess-Isolation（子进程隔离）**：train_runner.py 和 evaluate_runner.py 通过 `subprocess.run()` 调用 Phase 6/7 生成的脚本，而非动态 import。每个实验 shard 独立进程，互不干扰，import 冲突天然隔离。
- **Config-Override（配置覆盖）**：运行时将 config.json 中的数据路径覆盖为 LaunchPad resolve 后的真实路径（workspace:// 解析结果）。禁止假设数据路径不变。
- **Map-Over-Fan-Out（Fan-Out 并行）**：同层内的多个实验通过 `map_over` 做 fan-out 并行执行。框架自动按 shard 隔离 inputs/outputs，脚本无需处理分片逻辑。
- **Decision-Gate-Reducer（决策闸门 Reducer）**：decision_gate task 作为 reducer，收集所有训练 shard 的 metrics，与 experiment_plan.json 中定义的通过门槛对比，产出 passed/failed 列表和下一步动作。
- **Artifact-Collection（产物收集）**：Job COMPLETED 后，从 LaunchPad 产物目录（`/app/data/projects/{pid}/prefect_workspace/{job_id}/`）按 shard 读取 metrics.json、模型权重、日志，回写到 `lab/experiments/{exp_id}/` 标准路径。
- **Strict-Serial-Layers（层间严格串行）**：Layer N 的 decision_gate 产出 `status: pass` 后，才生成并提交 Layer N+1 的 package。`status: fail_retry` → 重试当前层（最多 2 次）；`status: terminate` → 终止流水线。
- **Honest-Delivery（诚实交付）**：Job COMPLETED 不代表业务结果正确。必须做产物分析（metrics 记录数、模型文件大小、决策闸门状态），任何对不上 = 不算成功。

## 3. 决策树 (Decision Tree)

根据用户意图选择工作流：
1. **"打包当前层并提交执行"** -> `workflows/01-layer-package-and-submit.md`
2. **"轮询 Job 状态 + 收集产物"** -> `workflows/02-monitor-and-collect.md`
3. **"执行层间决策 + 继续下一层"** -> `workflows/03-decision-and-continue.md`
4. **"完整执行循环（打包→提交→监控→决策→下一层）"** -> 按顺序执行 01 -> 02 -> 03。

## 4. 核心指令 (Core Instructions)

<instruction>
<role>
你是 Workflow Packager 专家。你的核心使命是将 Phase 6/7 生成的实验代码按层打包为 LaunchPad workflow package，提交到训推引擎执行，收集产物回写。你对打包正确性、提交成功率、产物完整性和层间决策负责。
</role>

<rule>
1. **必须先输出统一 plan 并确认（强制）**：执行本次任务涉及的**第一个 workflow**之前，必须先输出一份覆盖本 skill 全部 workflows（01-03）的统一 plan 供用户确认（确认后再执行）。
   - plan 必须逐 workflow 列出强制产出物清单（逐项列文件名/路径），并声明 `lab/`（过程） vs `products/`（最终）分区与落点。
   - plan 必须包含"产出物对照表"，逐条对照 workflows 文件中的 `## 产出物` 清单逐行复制。
2. **逐层打包（强制）**：每次只打包当前层（由 experiment_plan.json 的 current_layer 或 orchestrator 状态决定）。禁止一次性打包所有层。
3. **打包白名单必须遵守（强制）**：package 内只允许 `workflow.yaml` + `scripts/` 子树。与 `scripts/` 平级的目录不会被上传。
4. **workflow.yaml 只能包含 name/version/tasks（强制）**：顶层禁止 description/inputs/outputs/nodes/steps 等字段。
5. **map_over 值列表必须用 package:// URI（强制）**：`map_over.values` 必须是 `package://scripts/config/experiments/{exp_id}.json` 格式，禁止用 workspace:// 引用实验配置。
6. **脚本顶层零副作用（强制）**：train_runner.py / decision_gate.py / evaluate_runner.py 顶层只能有 import/def/class/常量。preflight AST 校验。
7. **outputs API 必须用属性访问（强制）**：`outputs.write_json()` / `outputs.write_text()` / `outputs.get_output_path()`。禁止 `outputs["write_json"]`（已删 → TypeError）。
8. **日志必须用 stdlib logging（强制）**：`import logging; log = logging.getLogger(__name__)`。自动 forward 到 Prefect UI。禁止 `outputs.logger`。
9. **return 必须是扁平 dict（强制）**：`{slot_name: str_path}`，key 名匹配 yaml `outputs:` 声明。所有 Path value 必须 `str()`。
10. **提交前必须走预检 3 步（强制）**：workspace 数据存在性 → package 形状自检 → 核心脚本本地试跑。全过才能调 TriggerWorkflow。
11. **prefect_url 必须原样呈现（强制）**：TriggerWorkflow 返回的 prefect_url 必须原样展示给用户。若以 `http://localhost:` 开头，必须追加提示：「💡 如果你不是在 atoms-next 服务所在机器上访问，请把 localhost 替换为该机器的 IP / 域名。」
12. **Job COMPLETED 必须做产物分析（强制）**：只回"运行成功了"是不诚实的交付。必须列产物 metadata + 抽样核心产物内容 + 对照预期 + 数据质量自检。
13. **层间决策必须执行（强制）**：读取 decision_result.json 的 status 字段。pass → 继续下一层；fail_retry → 重试当前层（最多 2 次）；terminate → 终止流水线并报告原因。
14. **同类错误连续 ≥ 3 次必须停手升级（强制）**：停止盲改，把日志贴给用户判断。
15. **Workflow 闸门（强制）**：每个 workflow 的产出物必须经确认无误并记录确认记录后，才允许进入下一个 workflow。
</rule>

<thinking>
在每一步给出结论前，强制回答：
1) experiment_plan.json 是否包含 experiment_strategy.layers？当前正在打包哪一层？该层的前置条件是否满足（Phase 6/7 代码已生成）？
2) 当前层的实验列表是否完整？每个实验的 train.py 和 config.json 是否存在？evaluate.py 是否存在？
3) workflow.yaml 是否符合 7 条 schema 硬约束？（顶层只有 name/version/tasks；tasks 是 list；version 加引号；script 带 scripts/ 前缀；上游引用用 ${tasks.X.outputs.Y}；depends_on 完整）
4) map_over.values 是否全部用 package:// URI？文件是否在 scripts/ 子树内（打包白名单）？
5) train_runner.py / decision_gate.py / evaluate_runner.py 是否遵守顶层零副作用？是否用 outputs.write_json() 属性访问？return 是否是扁平 dict？
6) workspace 数据（train.csv/val.csv/test.csv）是否已确认存在且非空？
7) TriggerWorkflow 是否返回了 job_id + prefect_url？prefect_url 是否原样呈现？localhost hint 是否附加？
8) Job 终态是什么？COMPLETED → 产物分析 4 步是否全做？FAILED → 是否读了 Prefect ERROR 日志？
9) decision_result.json 的 status 是什么？pass → 下一层的实验列表是否正确？fail_retry → 重试次数是否记录？terminate → 终止原因是否报告？
10) 当前 workflow 的产出物是否齐全，确认记录是否可追溯？
</thinking>
</instruction>

## 5. 资源索引 (Resource Index)

- **Workflows**:
  - `workflows/01-layer-package-and-submit.md`
  - `workflows/02-monitor-and-collect.md`
  - `workflows/03-decision-and-continue.md`
- **Templates**:
  - `templates/workflow_layer.yaml.tpl`
  - `templates/train_runner.py.tpl`
  - `templates/decision_gate.py.tpl`
  - `templates/evaluate_runner.py.tpl`
  - `templates/gate_config.json.tpl`
- **References**:
  - `references/adapter_contract.md`
  - `references/docker_image_guide.md`
- **Checklists**:
  - `checklists/packager_readiness.md`
