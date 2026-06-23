# 训练代码生成交付自检清单（Readiness Checklist: Workflow 01-04）

> 在宣布"训练代码生成完成"前，必须通过以下所有检查。
> **注意**：本 Skill 只生成代码资产，不执行训练、不产出模型权重。评估代码由 Phase 7（@evaluation-code-gen）负责。

## 0. 前置依赖存在性
- [ ] `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON）已存在，含 experiment_strategy.layers 分层结构、超参搜索空间、评估指标、基础设施规划、层间决策闸门。
- [ ] `products/experiments/experiment_plan.md`（Phase 5 实验计划报告，人类可读版）已存在。
- [ ] `products/reports/fe_report.md`（Phase 3 特征工程报告）已存在，含 FE pipeline 路径和特征列表。
- [ ] `products/reports/model_selection_report.md`（Phase 4 模型选型报告）已存在，含候选模型默认超参。
- [ ] `products/reports/data_split_plan.md`（Phase 1 切分计划）已存在，含随机种子和数据 SHA256。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-04）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单：代码包（N 个，每个含 train.py + config.json）、实验运行器、训练代码清单报告。
- [ ] plan 已显式声明产物分区：代码资产输出至 `lab/scripts/exp_*/`，最终交付输出至 `products/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 按层训练脚本骨架 + FE 内嵌 (Layer-by-Layer Training Skeleton + FE Embedded)
- [ ] 当前层所有实验组合的代码包已生成（N_FE × N_MODELS 个）。
- [ ] 每个代码包为目录结构：`lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/`。
- [ ] 每个 train.py 内嵌了该组对应的 FE pipeline（从 fe_eX.py 提取）。
- [ ] FE pipeline 从原始数据（input/raw/）开始执行，不假设特征数据已预处理。
- [ ] 每个 train.py 包含完整的训练流程：加载原始数据 → FE pipeline → 初始化模型 → 训练 → 评估 → 保存。
- [ ] ML 和 DL 训练路径已正确区分：
  - [ ] ML 路径：fit(X_train) → predict(X_val) → evaluate → save .pkl
  - [ ] DL 路径：DataLoader → epoch loop → early stopping → save .pth
- [ ] 随机种子固定代码已包含在每个 train.py 中（random/np/torch/tf/cudnn）。
- [ ] 训练日志设置已包含（logging → train.log）。
- [ ] argparse 参数解析已包含（--config, --output-dir）。

## 3. 按层实验配置 (Layer-by-Layer Experiment Config)
- [ ] 当前层所有实验的 config.json 已生成（N_FE × N_MODELS 个）。
- [ ] 每个 config.json 放在对应的代码包目录中（`lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/config.json`）。
- [ ] 每个 config.json 包含完整超参字典（model_params 无遗漏）。
- [ ] 随机种子已固化（来自 data_split_plan.md）。
- [ ] 数据 SHA256 已计算（train/val/test 三个文件）。
- [ ] 代码 SHA256 已计算（train.py）。
- [ ] early_stopping_params 包含 patience/delta/mode。
- [ ] metrics_to_track 包含主指标和辅助指标，与 experiment_plan.json 中的 evaluation_metrics 一致。
- [ ] 配置中的 model_name 与 model_selection_report.md 中的候选模型一一对应。

## 4. 实验运行器 + 层间决策 (Experiment Runner + Decision Gate)
- [ ] `lab/scripts/experiment_runner.py` 已生成，包含层间决策逻辑。
- [ ] 运行器支持 `--resume` 模式（断点续跑，跳过已完成的实验）。
- [ ] 运行器支持 `--force-rerun` 模式（强制重跑所有实验）。
- [ ] 运行器支持 `--layer N` 参数（只执行指定层的实验）。
- [ ] 运行器支持 `--evaluate-gate N` 参数（评估第 N 层的决策闸门）。
- [ ] 运行器读取 experiment_plan.json 的 execution_priority 顺序执行。
- [ ] 运行器检查 metrics.json 判断实验是否完成。
- [ ] 运行器包含超时处理（默认 1 小时）。
- [ ] 运行器包含层间决策函数（读取实验结果，与 decision_gate 对比，返回 pass/fail_retry/fail_fallback/terminate）。
- [ ] 实验状态跟踪模板 `lab/experiments/experiment_log.csv` 已生成。

## 5. 训练代码清单报告 (Training Code Manifest)
- [ ] `products/reports/training_code_manifest.md` 已生成并输出到 `products/reports/training_code_manifest.md`。
- [ ] 报告包含完整内容：代码包清单、配置文件清单、实验运行器、运行方式、可复现信息。
- [ ] 代码包逐行列出（实验编号/FE组/模型/角色/代码包路径/配置路径）。
- [ ] 配置文件逐行列出（实验编号/配置路径/随机种子/数据 SHA256）。
- [ ] 运行方式说明完整（单个实验/批量执行/输出文件）。
- [ ] 可复现信息完整：随机种子、数据 SHA256（train/val/test）、代码 SHA256。

## 6. 跨 Workflow 一致性
- [ ] 代码包中的实验编号与 experiment_plan.json 的 experiment_strategy.layers 中的实验列表一一对应。
- [ ] 每个 train.py 中的 FE pipeline 与 fe_report.md 中的 pipeline 一致。
- [ ] 每个 config.json 中的模型超参与 model_selection_report.md 中的默认超参一致。
- [ ] config.json 中的随机种子与 data_split_plan.md 中固化的一致。
- [ ] config.json 中的数据 SHA256 与 data_split_plan.md 中记录的一致。
- [ ] 实验运行器中的实验执行顺序与 experiment_plan.json 中的 execution_priority 一致。
- [ ] 层间决策逻辑正确引用了 experiment_plan.json 中的 decision_gates。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。

## 7. 代码即资产确认
- [ ] 确认：本 Skill 只生成了代码文件（.py, .json），未执行任何训练代码。
- [ ] 确认：未产出任何模型权重或训练结果。
- [ ] 确认：评估代码由 Phase 7（@evaluation-code-gen）负责，本 Skill 未生成 evaluate.py。
- [ ] 确认：所有代码可独立运行（语法正确、import 完整、参数化）。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 训练脚本 + FE 内嵌 | 通过/需返工 | | High/Med/Low | |
| 实验配置 | 通过/需返工 | | High/Med/Low | |
| 实验运行器 | 通过/需返工 | | High/Med/Low | |
| 训练代码清单报告 | 通过/需返工 | | High/Med/Low | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |
| 代码即资产 | 通过/需返工 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
