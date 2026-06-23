# 编排器自检清单 (Orchestrator Readiness Checklist)

在宣布全流程完成前，必须逐项核对以下内容。Phase 编号与 SKILL.md 一致：Phase 0 为环境准备，Phase 1-9 为核心阶段。

## 1. Phase 执行完整性 (Phase Execution)
- [ ] **Phase 0**（环境准备 / 依赖验证）：平台预装依赖 import 验证通过，`lab/reports/dependencies.md` 已生成
- [ ] **Phase 1**（数据理解）：`products/reports/data_profile_report.md`、`products/reports/schema_report.md`、`products/reports/quality_report.md`、`products/reports/data_split_plan.md`、`products/data/train|val|test.csv` 已生成，任务类型已判定
- [ ] **Phase 2**（深层分析）：`products/reports/correlation_report.md`、`products/reports/pattern_report.md`、`products/reports/baseline_report.md` 已生成，分析图已输出到 `lab/diagrams/`，可学性评分完成
- [ ] **Phase 3**（特征工程，代码工厂）：`lab/scripts/fe_e*.py`（3-5 组策略代码）+ `products/reports/fe_report.md` 已生成（不产出 final_features_*.csv / pkl 管道）
- [ ] **Phase 4**（模型选型）：`lab/reports/task_profile.md`、`lab/reports/candidate_models.md`、`products/configs/layer1_experiments.json`、`products/reports/model_selection_report.md` 已生成，3-6 个候选模型已选定；若含 DL，`lab/reports/architecture_spec.json` + `lab/scripts/architecture_code_*.py` 已生成
- [ ] **Phase 5**（实验计划）：`products/experiments/experiment_plan.json` + `products/experiments/experiment_plan.md` 已生成，分层策略 + decision_gates + 超参空间完整
- [ ] **Phase 6**（训练代码，逐层）：各层 `lab/scripts/exp_l*_*/train.py` + `config.json` 已生成
- [ ] **Phase 7**（评估代码，逐层）：各层 `lab/scripts/exp_l*_*/evaluate.py` + `shap_analysis.py` + `uncertainty_analysis.py` 已生成
- [ ] **Phase 8**（Workflow 打包提交执行）：各层已打包提交 LaunchPad 并执行，`lab/experiments/{exp_id}/`（含 eval/）、`layer_*_decision.json`、`experiment_log.csv` 已回写，最优配置已锁定
- [ ] **Phase 9**（交付产物）：所有交付产物已生成（见第 5 节）

## 2. 状态管理 (State Management)
- [ ] `lab/.orchestrator_state.json` 已更新，标记全流程完成
- [ ] `completed_phases` 包含 `[0, 1, 2, 3, 4, 5, 6, 7, 8, 9]`
- [ ] 每个 Phase 的检查点条件已满足

## 3. 依赖完整性 (Dependencies)
- [ ] `lab/reports/dependencies.md` 已生成
- [ ] 平台预装的全部 ML 库可正常 import
- [ ] 已记录每个包的版本号

## 4. 环境记录 (Environment)
- [ ] Python 版本已记录
- [ ] GPU/CPU 环境已记录
- [ ] 操作系统已记录

## 5. 产物完整性 (Deliverables)
- [ ] 训练报告：`products/reports/training_report.md`
- [ ] 测试报告：`products/reports/test_report.md`
- [ ] 模型卡片：`products/models/model_v1/model_card.json`
- [ ] 模型权重：`products/models/model_v1/model.{pth,pkl}`
- [ ] 推理脚本：`products/models/model_v1/inference.py`
- [ ] 模型配置：`products/models/model_v1/config.json`
- [ ] 特征管道：`products/models/model_v1/feature_pipeline.pkl`
- [ ] 实验计划：`products/experiments/experiment_plan.json`
- [ ] 实验日志：`lab/experiments/experiment_log.csv`
- [ ] 交付自检报告：`products/reports/deliverables_readiness_report.md`

## 6. 可复现性 (Reproducibility)
- [ ] 所有随机种子已固定
- [ ] 数据 SHA256 已记录并与原始数据逐一比对一致
- [ ] 代码 SHA256 已记录并与最优实验代码包比对一致（DL 额外含 architecture_code_*.py）
- [ ] 复现命令可执行（python + 脚本 + --config + --seed，config 路径存在）

## 7. 错误处理 (Error Handling)
- [ ] 所有 Phase 执行无异常
- [ ] 如有 Phase 失败 / 层间决策 fail_retry 或 terminate，已记录失败原因与已执行步骤
- [ ] 日志文件完整（`lab/reports/`、`lab/experiments/`）

---
**自检结论**:
- [ ] 通过 (All Phases Completed Successfully)
- [ ] 部分完成 (Partial — 说明原因和已完成的 Phase)
- [ ] 失败 (Failed — 说明失败 Phase 和原因)
