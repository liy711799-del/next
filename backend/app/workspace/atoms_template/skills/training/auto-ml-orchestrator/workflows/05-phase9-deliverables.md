# Workflow 5: Phase 9 交付产物

## 1. 目标
执行 Phase 9（最终产物交付），将 Phase 8 执行后产出的全部实验结果汇总为标准化交付产物（训练报告 / 测试报告 / 模型卡片 / 模型版本目录），并完成 100% 可复现性验证。

> **注意**：本 Phase 不做实验设计或代码生成，只负责将已有产物汇总为标准交付格式。

## 2. 详细步骤

### Step 1: Phase 9 最终产物交付
1. 触发 model-deliverables skill
2. 读取上游交付物：
   - `lab/experiments/{exp_id}/`（Phase 8 执行产物：metrics.json、模型权重、train.log）
   - `lab/experiments/{exp_id}/eval/`（评估产物：test_metrics.json、SHAP 图、不确定性分析）
   - `lab/experiments/layer_*_decision.json`（Phase 8 各层决策）
   - `lab/experiments/experiment_log.csv`（实验执行日志）
   - `products/experiments/experiment_plan.json`（Phase 5 实验计划）
   - 最优模型配置及 checkpoints
3. 执行 Workflow 1-4（训练报告 → 测试报告 → 模型卡片/打包 → 交付组装与复现性验证）
4. 退出条件检查：
   - [ ] `products/reports/training_report.md` 已生成（数据概况/模型配置/训练过程/验证表现/实验路径回顾/关键发现/风险与限制）
   - [ ] `products/reports/test_report.md` 已生成（Train/Val/Test 三列对比 + Gap 判定 + 基线对比 + Top-5 错误案例 + 置信区间）
   - [ ] `products/models/model_v1/model_card.json` 已生成（data/preprocessing/model/performance/reproducibility 五大区块完整）
   - [ ] `products/models/model_v1/model.{pkl,pth}`（最优模型权重）已复制
   - [ ] `products/models/model_v1/feature_pipeline.pkl` 已复制
   - [ ] `products/models/model_v1/config.json`（完整超参 + 种子）已复制
   - [ ] `products/models/model_v1/inference.py` 已生成且通过语法检查
   - [ ] **（条件，最优为 DL 时）** `architecture_code_{model_id}.py` 与 `architecture_spec.json` 已复制进 model_v1/，model_card 含 `architecture_type`/`architecture_file`
   - [ ] `products/reports/deliverables_readiness_report.md` 已生成（自检报告）
5. 写入 checkpoint

### Step 2: 可复现性验证（强制）
- [ ] 数据 SHA256：model_card.json 的 `data_sha256` 与 train/val/test.csv 重算结果逐一一致
- [ ] 代码 SHA256：最优实验代码包（train.py + evaluate.py + shap_analysis.py + uncertainty_analysis.py，DL 额外含 architecture_code_*.py）的 SHA256 与 model_card 一致
- [ ] 复现命令：reproduction_command 格式正确（python + 脚本 + --config + --seed），指向的 config 文件存在
- [ ] 最优模型一致性：experiment_log.csv 选出的最优实验与 model_card.json 的 exp_id 一致

## 3. 产出物
- `products/reports/training_report.md`
- `products/reports/test_report.md`
- `products/models/model_v1/`（model_card.json、model.{pkl,pth}、feature_pipeline.pkl、config.json、inference.py，DL 额外含架构文件）
- `products/reports/deliverables_readiness_report.md`
- 编排状态文件更新（`completed_phases: [0,1,2,3,4,5,6,7,8,9]`）

## 闸门（全流程完成确认）
全流程结束前，必须核对 `checklists/orchestrator_readiness.md` 并逐项确认。最少确认：
- **Phase 9 退出条件**：训练报告、测试报告、模型卡片、model_v1/ 目录、`products/reports/deliverables_readiness_report.md` 均已生成。
- **可复现性验证通过**：数据 SHA256、代码 SHA256、复现命令、最优模型一致性四项全部通过。
- 编排状态文件已更新：`completed_phases: [0,1,2,3,4,5,6,7,8,9]`，并标记全流程完成。
