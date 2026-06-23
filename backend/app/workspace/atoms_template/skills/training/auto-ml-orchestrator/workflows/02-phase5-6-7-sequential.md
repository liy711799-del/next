# Workflow 2: Phase 5-6-7-8 层间循环执行（实验计划 → 逐层训练代码 → 逐层评估代码 → 打包提交执行 → 层间决策）

## 1. 目标
按严格顺序执行 Phase 5（实验计划设计）、Phase 6-7（逐层训练+评估代码生成）、Phase 8（Workflow 打包提交执行）。Phase 6、7、8 按层交替执行，每层代码生成后打包提交到 LaunchPad 执行，通过后再生成下一层代码。

## 2. 详细步骤

### Step 1: Phase 5 实验计划设计
1. 触发 `05-experiment-planning` skill
2. 读取 Phase 3 的 `fe_report.md` 和 Phase 4 的 `model_selection_report.md`
3. 设计分层实验策略（Layer 1-5，每层含变量、子层、实验组、决策闸门）
4. 定义超参搜索空间、评估指标、任务自适应配置、基础设施规划
5. 退出条件检查：
   - [ ] `products/experiments/experiment_plan.json` 已生成
   - [ ] `products/experiments/experiment_plan.md` 已生成
   - [ ] `experiment_strategy.layers` 完整（每层有实验组 + decision_gate）
   - [ ] 超参搜索空间完整（所有候选模型都有搜索空间定义）
   - [ ] 决策闸门完整（每层有 pass_criteria + fallback_action）
6. 写入 checkpoint

### Step 2: Phase 6-7-8 层间循环执行
```
for layer_id in 1..total_layers:
    # 2a: 检查层间决策（Layer 2+）
    if layer_id > 1:
        读取上一层 decision_result.json
        执行 decision_gate 评估
        if 不通过:
            触发回退 → 修改 experiment_plan.json 或终止流水线
            continue to next iteration or terminate

    # 子层处理（如果当前层有 sub_layers 定义）：
    #   每个子层独立执行 Phase 6 → Phase 7 → Phase 8 → 决策 → 固化
    #   子层之间严格串行，子层 N+1 的实验配置依赖子层 N 的最优结果
    #   所有子层完成后，合并结果为 layer_{N}_result.fixed_for_next_layer
    #   详见 layer_execution_loop.md §9
    for sub_layer in current_layer.get("sub_layers", []):
        生成子层实验代码（Phase 6，使用上一层子层的最优配置）
        生成子层评估代码（Phase 7）
        打包提交执行（Phase 8）
        子层决策 → 固化子层结果
    # 合并所有子层结果 → fixed_for_next_layer

    # 2b: Phase 6 — 生成当前层训练代码
    触发 06-training-code-gen skill，传入 layer_id
    生成当前层每个实验组的代码包：
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/train.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/config.json
    退出条件检查：
      - [ ] 当前层所有 train.py 已生成
      - [ ] 当前层所有 config.json 已生成
    产出物确认（Workflow 顺序保障，详见 layer_execution_loop.md §10）：
      逐个确认当前层每个实验的 train.py 和 config.json 存在于预期路径
      如果有缺失 → 报错并终止，不进入 Phase 7
    写入 checkpoint

    # 2c: Phase 7 — 生成当前层评估代码
    触发 07-evaluation-code-gen skill，传入 layer_id
    生成当前层每个实验组的评估代码：
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/evaluate.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/shap_analysis.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/uncertainty_analysis.py
    退出条件检查：
      - [ ] 当前层所有 evaluate.py 已生成
      - [ ] 当前层所有 shap_analysis.py 已生成
      - [ ] 当前层所有 uncertainty_analysis.py 已生成
    产出物确认（Workflow 顺序保障，详见 layer_execution_loop.md §10）：
      逐个确认当前层每个实验的 evaluate.py、shap_analysis.py、uncertainty_analysis.py 存在于预期路径
      如果有缺失 → 报错并终止，不进入 Phase 8
    写入 checkpoint

    # 2d: Phase 8 — 打包当前层为 LaunchPad package 并提交执行
    触发 08-workflow-packager skill，传入 layer_id
    执行 workflow 01（按层打包 + 提交）：
      - 生成 workflow.yaml + 3 个 runner 脚本
      - 复制 Phase 6/7 代码到 package 内 scripts/shared/
      - 复制 config.json 到 package 内 scripts/config/experiments/
      - 提交前预检 3 步（数据存在性 → package 形状 → 本地试跑）
      - TriggerWorkflow 提交到 LaunchPad
    执行 workflow 02（轮询 Job 状态 + 收集产物）：
      - GetJobStatus 反复轮询直到终态（COMPLETED / FAILED / CANCELLED）
      - COMPLETED → 产物分析 4 步（metadata / 抽样 / 对照预期 / 回写）
      - FAILED → 读 Prefect ERROR 日志 → 修代码 → 回到 2b
    执行 workflow 03（层间决策 + 继续下一层）：
      - 读取 decision_result.json
      - status == "pass" → 继续下一层
      - status == "fail_retry" → 重试当前层（最多 2 次）
      - status == "terminate" → 终止流水线，进入 Phase 9
    产出物确认（Workflow 顺序保障，详见 layer_execution_loop.md §10）：
      确认当前层所有实验的 metrics.json、模型权重已回写到 lab/experiments/
      确认 layer_{N}_decision.json 已写入
      如果有缺失 → 报错并终止
    写入 checkpoint

    # 2e: 更新 fixed_configs_snapshot（固化当前层最优配置，供下一层使用）
    读取 layer_{N}_decision.json：
      - best_experiment_id（最优实验 ID）
      - best_metrics（最优指标）
      - best_config（最优实验的 config.json 内容）
    提取当前层变量值：
      - 从 best_config 中读取 variables_this_layer 中定义的变量（如 model、fe_strategy、architecture 等）
    更新 fixed_configs_snapshot：
      - 将当前层最优变量值合并到 fixed_configs_snapshot 字典中
      - 示例：fixed_configs_snapshot = {"model": "xgboost", "fe_strategy": "e1", "target": "T-A2", ...}
      - 后续层的实验 config 必须包含此 snapshot 中的所有键值对
    写入 lab/.orchestrator_state.json：
      - fixed_configs_snapshot = {...}（完整累积快照）
      - current_layer = layer_id（当前层号）
      - layers_completed = [1, 2, ..., layer_id]
      - retry_count = 0（重置重试计数）
    写入 checkpoint

    # 2f: 更新搜索空间收缩跟踪（计划 vs 实际对比）
    读取 experiment_plan.json：
      - experiment_strategy.layers[layer_id].experiments[].exp_id（计划实验列表）
      - narrowing_path[layer_id-1].space_description（搜索空间描述）
      - layers[layer_id].search_space.variables_this_layer（当前层变量，决定 fixed_config_result 键名）
    读取实际执行结果：
      - lab/experiments/exp_*/metrics.json 中的实际 exp_id 列表
      - lab/experiments/layer_{N}_decision.json（最优实验、指标值）
      - lab/packaging/layer_{N}_execution_record.json（执行记录）
    计算偏差：
      - skipped_ids = set(planned_ids) - set(executed_ids)
      - failed_ids = 从 execution_record 提取
    判定 deviation.status：
      - skipped=0 且 failed=0 → "no_deviation"
      - 最优在被执行中 → "partial_deviation"
      - 最优在 skipped 中或 failed > 50% → "full_deviation"
    评估影响：
      - 读取被跳过实验的 role（baseline/main/exploratory）判断影响等级
    写入/追加 lab/experiments/narrowing_tracking.json（按模板 templates/narrowing_tracking.json.tpl）
    更新 global_summary（layers_completed、overall_deviation_status、overall_confidence）
    回填 experiment_plan.md 的"实际执行追踪"表格：
      - 更新当前层行的实际执行数、跳过/失败数、最优实验、指标值、偏差状态、置信度
      - 更新底部整体置信度
    写入 checkpoint
```

### Step 3: 循环完成确认
- [ ] 所有层代码已生成并执行（或提前终止）
- [ ] 每层层间决策记录完整（`lab/experiments/layer_*_decision.json`）
- [ ] 最优实验产物已回写到 `lab/experiments/exp_*/`
- [ ] 所有 metrics.json、模型权重、评估结果已收集
- [ ] 搜索空间收缩跟踪文件已生成（`lab/experiments/narrowing_tracking.json`），每层的 deviation.status 和 confidence_level 已记录
- [ ] global_summary 中的 overall_confidence 已评估
- [ ] experiment_plan.md 的"实际执行追踪"表格已回填当前层数据（每次追加，保留历史）

## 3. 产出物
- `products/experiments/experiment_plan.json`
- `products/experiments/experiment_plan.md`
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/evaluate.py`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/shap_analysis.py`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/uncertainty_analysis.py`（逐层生成）
- `lab/experiments/exp_*/metrics.json`（逐层回写）
- `lab/experiments/exp_*/best_model.*`（逐层回写）
- `lab/experiments/exp_*/eval/test_metrics.json`（逐层回写）
- `lab/experiments/layer_*_decision.json`（逐层决策结果）
- `lab/experiments/narrowing_tracking.json`（搜索空间收缩跟踪：计划 vs 实际对比）
- `products/experiments/experiment_plan.md`（回填后的实验计划，含实际执行追踪）
- 编排状态文件更新（completed_phases: [1,2,3,4,5,6,7,8]）

## 闸门确认 (Gate Check)
- [ ] Phase 5 产物齐全：`experiment_plan.json` + `experiment_plan.md` 已生成，`experiment_strategy.layers` 完整（每层有实验组 + decision_gate），超参搜索空间完整（所有候选模型都有定义），每层 pass_criteria + fallback_action 完整
- [ ] Phase 6-7 逐层代码生成完成：每层每个实验的 `train.py` + `config.json` 已生成且语法验证通过；每层每个实验的 `evaluate.py` + `shap_analysis.py` + `uncertainty_analysis.py` 已生成且语法验证通过
- [ ] Phase 8 逐层打包执行完成：每层 package 已提交，Job 已终态，产物已回写到 `lab/experiments/exp_*/`（metrics.json + best_model.* + eval/test_metrics.json），`lab/experiments/layer_*_decision.json` 完整
- [ ] 所有层层间决策记录完整，retry 未超过 max_retries，terminate 时有阶段汇总
- [ ] `fixed_configs_snapshot` 每层已更新（最优配置已固化，后续层 config 包含快照中所有键值对）
- [ ] 搜索空间收缩跟踪已写入 `lab/experiments/narrowing_tracking.json`，每层 deviation.status + confidence_level 已记录，global_summary.overall_confidence 已评估
- [ ] `products/experiments/experiment_plan.md` 的"实际执行追踪"表格已逐层回填，整体置信度已更新
- [ ] `lab/.orchestrator_state.json` 已更新（completed_phases: [1,2,3,4,5,6,7,8]）
- [ ] 可进入下一 Workflow
