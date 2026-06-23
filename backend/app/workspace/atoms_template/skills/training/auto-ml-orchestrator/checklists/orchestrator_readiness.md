# 编排器自检清单 (Orchestrator Readiness Checklist)

在宣布全流程完成前，必须逐项核对以下内容。

## 1. Phase 执行完整性 (Phase Execution)
- [ ] **Phase 1**（数据理解）：`data_profile_report.md`、`schema_report.md`、`quality_report.md`、`data_split_plan.md` 均已生成，任务类型已确定
- [ ] **Phase 2**（深层分析）：`correlation_report.md`、`pattern_report.md`、`baseline_report.md` 均已生成，可学性评分已完成
- [ ] **Phase 3**（特征工程）：`fe_e1.py`~`fe_e5.py` 已生成（代码文件），`fe_report.md` 已生成（报告），**未执行任何代码、未产出数据集**
- [ ] **Phase 4**（模型选型）：`task_profile.md`、`candidate_models.md`（3-6 个候选）、`model_selection_report.md`、`model_capability_matrix.md` 均已生成
- [ ] **Phase 5**（实验计划）：`experiment_plan.json` + `experiment_plan.md` 已生成，分层策略完整
- [ ] **Phase 6**（训练代码）：当前层所有 `train.py` + `config.json` 已生成
- [ ] **Phase 7**（评估代码）：当前层所有 `evaluate.py` + `shap_analysis.py` + `uncertainty_analysis.py` 已生成
- [ ] **Phase 8**（Workflow 打包提交）：当前层 package 已提交 LaunchPad，Job 已终态，产物已回写，decision_result.json 已读取
- [ ] **Phase 9**（交付产物）：训练报告、测试报告、模型卡片已生成，可复现性验证通过

## 2. 状态管理 (State Management)
- [ ] `lab/.orchestrator_state.json` 已更新，标记完成
- [ ] `completed_phases` 包含 `[1,2,3,4,5,6,7,8,9]`
- [ ] `layers_completed` 包含所有已执行层号
- [ ] 每个 Phase 的检查点条件已满足
- [ ] `status: "completed"` 已标记

## 3. 环境记录 (Environment)
- [ ] Python 版本已记录
- [ ] GPU/CPU 环境已记录
- [ ] 操作系统已记录

## 4. 产物完整性 (Deliverables)
- [ ] 训练报告：`products/reports/training_report.md`
- [ ] 测试报告：`products/reports/test_report.md`（含 Train/Val/Test 三列对比）
- [ ] 模型卡片：`products/models/model_v1/model_card.json`（五大区块完整）
- [ ] 模型权重：`products/models/model_v1/best_model.{pkl,pth}`（可加载）
- [ ] 特征管道：`products/models/model_v1/feature_pipeline.pkl`（可 transform 新样本）
- [ ] 实验计划：`products/experiments/experiment_plan.json`
- [ ] 推理脚本：`products/models/model_v1/inference.py`（语法正确）
- [ ] 交付物自检：`products/reports/deliverables_readiness_report.md`

## 5. 可复现性 (Reproducibility)
- [ ] 所有随机种子已固定（train/val/test 切分种子 + 训练种子）
- [ ] 数据 SHA256 已记录（train/val/test 逐一比对一致）
- [ ] 代码 SHA256 已记录（最优实验代码包 train.py + evaluate.py 逐一比对）
- [ ] 复现命令可执行（`python + 脚本路径 + --config + --seed` 格式正确，config 文件存在）

## 6. 错误处理 (Error Handling)
- [ ] 所有 Phase 执行无异常（或异常已记录原因）
- [ ] 如有 Phase 失败，已记录失败原因、已执行步骤、可恢复建议
- [ ] 日志文件完整（`lab/reports/`）
- [ ] 层间决策记录完整（`lab/experiments/layer_*_decision.json`）

## 7. 跨 Phase 一致性 (Cross-Phase Consistency)
- [ ] Phase 3 的 FE 策略卡片与 Phase 5 实验计划中的 FE 引用一致
- [ ] Phase 4 的候选模型与 Phase 6 训练代码中的模型一致
- [ ] Phase 5 的决策闸门与 Phase 8 执行后的 decision_result.json 一致
- [ ] Phase 8 的最优实验与 Phase 9 模型卡片中的 exp_id 一致

---
**自检结论**:
- [ ] 通过 (All Phases Completed Successfully)
- [ ] 部分完成 (Partial — 说明原因和已完成的 Phase)
- [ ] 失败 (Failed — 说明失败 Phase 和原因)
