# Workflow 4: Phase 6-7-8 层间循环（逐层 训练码 → 评估码 → 打包提交执行 → 层间决策）

## 1. 目标
按 `experiment_plan.json` 的 `experiment_strategy.layers` 顺序，对每一层依次执行：
Phase 6 生成本层训练代码 → Phase 7 生成本层评估代码 → Phase 8 打包提交 LaunchPad 执行、监控、收集产物、执行层间决策。
决策通过才进入下一层；下一层的代码生成依赖上一层的执行结果。

> **关键约束**：
> - Phase 6→7→8 不可分离、不可并行、不可一次性为所有层生成代码（逐步缩小搜索空间）。
> - 实验的**实际执行由 Phase 8（workflow-packager 提交 LaunchPad）负责**，编排器不本地运行实验，不调用 `experiment_runner.py` 跑训练。
> - 层间决策（pass / fail_retry / terminate）由 Phase 8 的 decision_gate 产出，编排器据此决定是否进入下一层。

## 2. 详细步骤

```
读取 products/experiments/experiment_plan.json → experiment_strategy.layers
for layer_id in 1..total_layers:

    # 2a: 层间前置（Layer 2+ 复用上一层 Phase 8 的决策结果）
    if layer_id > 1:
        读取上一层 lab/experiments/layer_{layer_id-1}_decision.json
        if status != "pass":
            按 decision_gate 回退路径修改 experiment_plan.json，或终止流水线
            记录原因到状态文件后 continue / terminate

    # 2b: Phase 6 — 生成当前层训练代码
    触发 training-code-gen skill，传入 layer_id + 上一层 fixed_configs
    读取：experiment_plan.json、fe_report.md、model_selection_report.md、data_split_plan.md
          （条件，含 DL 时）architecture_spec.json + architecture_code_*.py
    生成本层每个实验组代码包：
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/train.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/config.json
    退出条件检查：
      - [ ] 本层所有 train.py 已生成
      - [ ] 本层所有 config.json 已生成（含种子、数据 SHA256；DL 实验组含架构超参）
    写入 checkpoint

    # 2c: Phase 7 — 生成当前层评估代码
    触发 evaluation-code-gen skill，传入 layer_id
    生成本层每个实验组评估代码：
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/evaluate.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/shap_analysis.py
      - lab/scripts/exp_l{layer_id}_{FE}_{MODEL}/uncertainty_analysis.py
    退出条件检查：
      - [ ] 本层所有 evaluate.py / shap_analysis.py / uncertainty_analysis.py 已生成
    写入 checkpoint

    # 2d: Phase 8 — 打包提交执行 + 收集 + 层间决策
    触发 workflow-packager skill，传入 layer_id
    执行其 Workflow 01-03（逐层打包并提交 → 轮询 Job + 收集产物 → 层间决策 + 继续下一层）：
      - 将本层实验代码打包为 LaunchPad workflow package（workflow.yaml + scripts/）
      - 预检 3 步通过后调 TriggerWorkflow 提交，原样呈现 prefect_url
      - 轮询至 Job 终态，COMPLETED 后做产物分析，回写到 lab/experiments/{exp_id}/
      - decision_gate 产出 lab/experiments/layer_{layer_id}_decision.json（status: pass/fail_retry/terminate）
    退出条件检查：
      - [ ] 本层所有实验 lab/experiments/{exp_id}/ 产物（metrics.json、权重、train.log）已回写
      - [ ] lab/experiments/{exp_id}/eval/ 评估产物已回写
      - [ ] lab/experiments/layer_{layer_id}_decision.json 已生成
      - [ ] lab/experiments/experiment_log.csv 已追加本层记录
    写入 checkpoint

    # 2e: 根据决策推进
    if decision.status == "pass":
        固化本层最优配置到 experiment_plan.json 的 fixed_configs，进入下一层
    elif decision.status == "fail_retry":
        重试当前层（最多 2 次），仍失败则 terminate
    else:  # terminate
        记录终止原因，跳出循环
```

### Step 3: 循环完成确认
- [ ] 所有层均完成（或在某层经决策提前终止，且原因已记录）
- [ ] 每层 `layer_{id}_decision.json` 决策记录完整
- [ ] 最优配置已锁定（最后通过层的最优实验，记录在 experiment_log.csv / fixed_configs）

## 3. 产出物
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/train.py`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/config.json`（逐层生成）
- `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/evaluate.py` / `shap_analysis.py` / `uncertainty_analysis.py`（逐层生成）
- `lab/experiments/{exp_id}/`（LaunchPad 执行产物：metrics.json、模型权重、train.log）
- `lab/experiments/{exp_id}/eval/`（评估产物）
- `lab/experiments/layer_*_decision.json`（各层决策）
- `lab/experiments/experiment_log.csv`（实验执行日志）
- 编排状态文件更新（`completed_phases: [0,1,2,3,4,5,6,7,8]`）

## 闸门（确认后进入下一 Workflow）
在进入 `workflows/05-phase9-deliverables.md` 前，必须确认本 workflow 产出无误。最少确认：
- **逐层代码已生成**：每个完成层的 train.py / config.json / evaluate.py / shap_analysis.py / uncertainty_analysis.py 均已生成。
- **执行产物已回写**：每个实验的 `lab/experiments/{exp_id}/`（含 eval/）产物完整，`experiment_log.csv` 已记录。
- **层间决策完整**：每层 `layer_*_decision.json` 已生成，决策链可追溯。
- **最优配置锁定**：已从 `experiment_log.csv` 按验证集主指标选出最优实验。
- 编排状态文件已更新：`completed_phases: [0,1,2,3,4,5,6,7,8]`。
