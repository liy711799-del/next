# Workflow 3: Phase 8 — Workflow 打包提交执行（独立执行入口）

> 当从断点恢复或单独执行 Phase 8 时使用本 workflow。层间循环场景下，Phase 8 已内嵌在 `workflows/02-phase5-6-7-sequential.md` 的 Step 2d 中。

## 1. 目标
读取 Phase 5-6-7 生成的实验计划和代码包，逐层打包为 LaunchPad workflow package，提交到训推引擎执行，收集产物回写。

## 2. 前置依赖
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- `lab/scripts/exp_*/train.py`（Phase 6 训练代码，当前层）
- `lab/scripts/exp_*/config.json`（Phase 6 实验配置，当前层）
- `lab/scripts/exp_*/evaluate.py`（Phase 7 评估代码，当前层）
- `workspace://input/train.csv` / `val.csv` / `test.csv`（数据文件已确认存在）

## 3. 详细步骤

### Step 1: 读取实验计划，确定当前层
1. 读取 `lab/.orchestrator_state.json`，获取 `current_layer`（或默认为 1）
2. 从 `experiment_plan.json` 读取当前层的实验列表和决策闸门配置
3. 确认当前层的前置条件满足（Phase 6/7 代码已生成）

### Step 2: 触发 Workflow Packager
1. 触发 `08-workflow-packager` skill
2. 按顺序执行其 workflow 01 → 02 → 03：
   - **Workflow 01**（按层打包 + 提交）：
     - 生成 `layer_{N}_{name}/workflow.yaml` + 3 个 runner 脚本
     - 复制 Phase 6/7 代码到 `scripts/shared/`
     - 复制 config.json 到 `scripts/config/experiments/`
     - 提交前预检 3 步（数据存在性 → package 形状 → 本地试跑）
     - 调 `TriggerWorkflow` 提交到 LaunchPad
   - **Workflow 02**（轮询 Job 状态 + 收集产物）：
     - `GetJobStatus` 反复轮询直到终态
     - COMPLETED → 产物分析 4 步
     - FAILED → 读 Prefect ERROR 日志 → 修代码 → 回到 Workflow 01
   - **Workflow 03**（层间决策 + 继续下一层）：
     - 读取 `decision_result.json`
     - 更新 `lab/.orchestrator_state.json`
     - 决定下一步动作（继续/重试/终止）
3. 执行搜索空间收缩跟踪（Step 2e）：
   - 对比 experiment_plan.json 的计划实验列表与实际执行结果
   - 计算 skipped/failed 差集，判定 deviation.status
   - 写入/追加 `lab/experiments/narrowing_tracking.json`
   - 回填 `products/experiments/experiment_plan.md` 的"实际执行追踪"表格（更新当前层行）

### Step 3: 退出条件检查
- [ ] 当前层 package 已提交到 LaunchPad
- [ ] Job 已进入终态（COMPLETED / FAILED / CANCELLED）
- [ ] COMPLETED → 产物已回写到 `lab/experiments/` 标准路径
- [ ] COMPLETED → decision_result.json 已读取，status 已记录
- [ ] orchestrator 状态文件已更新（`current_layer` + `layers_completed`）
- [ ] 搜索空间收缩跟踪已写入 `lab/experiments/narrowing_tracking.json`
- [ ] experiment_plan.md 的"实际执行追踪"表格已更新当前层数据

## 4. 产出物
- `layer_{N}_{name}/workflow.yaml` + scripts/（LaunchPad package）
- `lab/experiments/exp_*/metrics.json`（训练产物）
- `lab/experiments/exp_*/best_model.*`（模型权重）
- `lab/experiments/exp_*/eval/test_metrics.json`（评估产物）
- `lab/experiments/layer_{N}_decision.json`（决策结果）
- `lab/packaging/layer_{N}_execution_record.json`（执行记录）
- `lab/experiments/narrowing_tracking.json`（搜索空间收缩跟踪：计划 vs 实际对比，追加当前层数据）
- `products/experiments/experiment_plan.md`（回填当前层的"实际执行追踪"数据）

## 闸门确认 (Gate Check)
- [ ] 当前层 `layer_{N}_{name}/workflow.yaml` + `scripts/` 子树已生成，`08-workflow-packager` workflow 01-03 按顺序执行完成
- [ ] Job 已进入终态，产物已回写：`lab/experiments/exp_*/metrics.json` + `best_model.*` + `lab/experiments/exp_*/eval/test_metrics.json` + `lab/experiments/layer_{N}_decision.json`
- [ ] `lab/packaging/layer_{N}_execution_record.json` 已生成（含 job_id / status / duration / shards / decision_status / passed_experiments / next_action）
- [ ] 搜索空间收缩跟踪已追加：`lab/experiments/narrowing_tracking.json` 当前层数据已写入，`experiment_plan.md` 当前层行已回填
- [ ] `lab/.orchestrator_state.json` 已更新（current_layer / layers_completed / fixed_configs_snapshot）
- [ ] 可进入下一 Workflow
