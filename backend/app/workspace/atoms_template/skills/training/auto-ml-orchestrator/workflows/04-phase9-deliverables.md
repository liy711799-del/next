# Workflow 4: Phase 9 — 交付产物生成

## 1. 目标
汇总所有实验结果（由 Phase 8 执行后产出），生成训练报告、测试报告、模型卡片，复制最优模型到 products 目录，确保 100% 可复现。

## 2. 前置依赖
- `lab/experiments/exp_*/metrics.json`（Phase 8 执行后产出的实验结果）
- `lab/experiments/exp_*/eval/test_metrics.json`（Phase 8 执行后产出的评估结果）
- `lab/experiments/exp_*/best_model.*`（模型权重文件）
- `lab/experiments/layer_*_decision.json`（各层决策结果）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- `lab/.orchestrator_state.json`（编排状态）

## 3. 详细步骤

### Step 1: 触发交付产物 Skill
1. 触发 `09-model-deliverables` skill
2. 按顺序执行其 workflow 01 → 02 → 03 → 04：
   - **Workflow 01**（训练报告生成）：基于 metrics.json 生成 `training_report.md`
   - **Workflow 02**（测试报告生成）：基于 test_metrics.json 生成 `test_report.md`（含三列对比 Train/Val/Test）
   - **Workflow 03**（模型卡片与版本目录）：生成 `model_card.json`，复制最优模型到 `products/models/model_v1/`
   - **Workflow 04**（交付物汇总与复现性验证）：SHA256 一致性验证、复现命令验证、生成 `deliverables_readiness_report.md`
3. 回填实验计划的可读文档：
   - 读取 `lab/experiments/narrowing_tracking.json`
   - 将 global_summary 和每层的 actual/deviation 数据回填到 `products/experiments/experiment_plan.md` 的"实际执行追踪"表格
   - 更新整体置信度为最终评估值（基于全部已完成层）

### Step 2: 退出条件检查
- [ ] `products/reports/training_report.md` 已生成
- [ ] `products/reports/test_report.md` 已生成（含 Train/Val/Test 三列对比）
- [ ] `products/models/model_v1/model_card.json` 已生成（含 data/preprocessing/model/performance/reproducibility 五大区块）
- [ ] `products/models/model_v1/` 已包含：model 权重 + feature_pipeline.pkl + config.json + inference.py
- [ ] 可复现性验证通过（数据 SHA256 一致、代码 SHA256 一致、复现命令可执行）
- [ ] `products/reports/deliverables_readiness_report.md` 已生成
- [ ] `lab/experiments/narrowing_tracking.json` 已生成，global_summary.overall_confidence 已记录（用于交付物可信度标注）
- [ ] `products/experiments/experiment_plan.md` 的"实际执行追踪"表格已回填（所有已完成层的数据从 narrowing_tracking.json 回填，"待执行"状态已清除）

### Step 3: 最终状态记录
1. 更新 `lab/.orchestrator_state.json`：
   - `completed_phases: [1,2,3,4,5,6,7,8,9]`
   - `status: "completed"`
   - `finished_at: <ISO_TIMESTAMP>`
2. 生成 `lab/reports/pipeline_execution_summary.md`（全流程执行总结）

## 4. 产出物
- `products/reports/training_report.md`
- `products/reports/test_report.md`
- `products/models/model_v1/model_card.json`
- `products/models/model_v1/best_model.{pkl,pth}`
- `products/models/model_v1/feature_pipeline.pkl`
- `products/models/model_v1/config.json`
- `products/models/model_v1/inference.py`
- `products/reports/deliverables_readiness_report.md`
- `lab/reports/pipeline_execution_summary.md`
- `lab/experiments/narrowing_tracking.json`（搜索空间收缩跟踪，供交付物标注可信度）
- `products/experiments/experiment_plan.md`（回填后的完整版，含实际执行追踪）

## 闸门确认 (Gate Check)
- [ ] `products/reports/training_report.md` 已生成，10 章节完整，含数值驱动的 Top-3 发现
- [ ] `products/reports/test_report.md` 已生成，含 Train/Val/Test 三列对比 + Gap 分析 + 可部署性评估
- [ ] `products/models/model_v1/model_card.json` 已生成，data/preprocessing/model/performance/reproducibility 五大区块完整
- [ ] `products/models/model_v1/` 目录完整：model 权重 + `feature_pipeline.pkl` + `config.json` + `inference.py`
- [ ] 可复现性验证通过：数据 SHA256（3 个文件）一致 + 代码 SHA256（4 个文件）一致 + reproduction_command 可执行
- [ ] `products/reports/deliverables_readiness_report.md` 已生成，自检结论清晰
- [ ] `lab/experiments/narrowing_tracking.json` 已生成，global_summary.overall_confidence 已记录
- [ ] `products/experiments/experiment_plan.md` 的"实际执行追踪"表格已回填全部已完成层，"待执行"状态已清除
- [ ] `lab/reports/pipeline_execution_summary.md` 已生成（全流程执行总结）
- [ ] `lab/.orchestrator_state.json` 已更新（completed_phases: [1,2,3,4,5,6,7,8,9], status: "completed", finished_at 已填）
- [ ] 可进入下一 Workflow
