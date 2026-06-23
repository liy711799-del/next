# Workflow 3: Phase 5 实验计划设计

## 1. 目标
执行 Phase 5（分层实验计划设计），一次性产出实验计划蓝图（experiment_plan.json + experiment_plan.md），供后续 Phase 6-7-8 的层间循环按层读取、生成代码、打包执行。

> **注意**：本 Phase 只做"设计"，不生成训练/评估代码、不执行任何实验。逐层的代码生成与执行在 `workflows/04-phase6-7-8-layer-loop.md` 中进行。

## 2. 详细步骤

### Step 1: Phase 5 实验计划设计
1. 触发 experiment-planning skill
2. 读取上游交付物：
   - `products/reports/fe_report.md`（Phase 3 特征工程报告，含 3-5 组 FE 策略、预期特征数）
   - `products/reports/model_selection_report.md`（Phase 4 选型报告，含候选模型、基线、通过门槛）
   - `products/reports/baseline_report.md` / `products/reports/correlation_report.md` / `products/reports/pattern_report.md`（Phase 2）
   - `products/reports/data_split_plan.md` / `products/reports/quality_report.md` / `products/reports/data_profile_report.md`（Phase 1）
   - **（条件，候选含 DL 时）** `lab/reports/architecture_spec.json` 与 `lab/scripts/architecture_code_*.py`（Phase 4 WF05）
3. 执行 Workflow 1-5（分层策略设计 → 超参空间 → 评估指标与层间决策闸门 → 基础设施规划 → 计划组装）
4. 设计分层递进策略（Layer 1-N，每层含固定配置、变量、子层、实验组、decision_gate）
5. 退出条件检查：
   - [ ] `products/experiments/experiment_plan.json` 已生成
   - [ ] `products/experiments/experiment_plan.md` 已生成
   - [ ] `experiment_strategy.layers` 完整（每层有实验组 + `decision_gate` 通过门槛 + 回退路径）
   - [ ] 每个候选模型的超参搜索空间完整
   - [ ] **（条件，含 DL 时）** 每个 DL 模型实验组含 `architecture_file` 字段与 DL 特定超参（hidden_dims/dropout_rate/batch_size/epochs），并标注 `requires_gpu`
6. 写入 checkpoint 到 `lab/.orchestrator_state.json`

## 3. 产出物
- `products/experiments/experiment_plan.json`
- `products/experiments/experiment_plan.md`
- 编排状态文件更新（`completed_phases: [0,1,2,3,4,5]`）

## 闸门（确认后进入下一 Workflow）
在进入 `workflows/04-phase6-7-8-layer-loop.md` 前，必须确认本 workflow 产出无误。最少确认：
- **Phase 5 退出条件**：`experiment_plan.json` / `experiment_plan.md` 已生成，分层策略完整，每层 `decision_gate` 与回退路径完整，超参搜索空间完整。
- **DL 引用（条件）**：若候选含 DL 模型，实验计划中每个 DL 实验组含 `architecture_file` 指向 `lab/scripts/architecture_code_*.py` 且含架构特定超参。
- 编排状态文件已更新：`completed_phases: [0,1,2,3,4,5]`。
