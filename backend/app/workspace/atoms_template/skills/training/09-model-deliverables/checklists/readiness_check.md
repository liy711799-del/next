# 最终产物交付自检清单（Readiness Checklist: Workflow 01-04）

> 在宣布"交付物完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] `lab/experiments/exp_best/` 目录（最优实验目录）已存在，含 metrics.json + 模型权重 + train.log + feature_pipeline.pkl。
- [ ] `lab/experiments/exp_best/eval/` 目录（评估结果）已存在，含 test_metrics.json + 可视化图 + uncertainty_results.json。
- [ ] `lab/experiments/experiment_log.csv`（后端实验执行日志）已存在且内容完整。
- [ ] `products/experiments/experiment_plan.json`（Phase 5 实验计划）已存在。
- [ ] Phase 1-7 报告已存在：`products/reports/data_profile_report.md`、`products/reports/correlation_report.md`、`products/reports/baseline_report.md`、`products/reports/fe_report.md`、`products/reports/model_selection_report.md`。
- [ ] `lab/scripts/exp_{FE}_{MODEL}/`（最优实验代码包）已存在，含 train.py + config.json + evaluate.py + shap_analysis.py + uncertainty_analysis.py。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-04）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单：`products/reports/training_report.md`、`products/reports/test_report.md`、`products/models/model_v1/model_card.json`、`products/models/model_v1/`、`products/reports/deliverables_readiness_report.md`。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/experiments/`，最终交付输出至 `products/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 训练报告 (Training Report)
- [ ] training_report.md 已生成到 `products/reports/`。
- [ ] 报告覆盖所有必填章节：基本信息、数据概况（n_samples/n_features/SHA256/split 比例）、预处理摘要（缺失值/离群值/标准化策略）、模型配置（完整超参字典）、训练过程（Loss 曲线 + early stopping 事件）、验证集表现（基线对比 + 改善百分比）、实验路径回顾（Phase 1→7 完整链路，每阶段关键发现和决策）、关键发现（Top-3 数值驱动结论）、风险与限制（至少 2 条具体描述）、复现信息。
- [ ] Loss 曲线图已嵌入报告或引用路径正确（`lab/experiments/exp_best/figures/training_loss.png`）。
- [ ] 数据 SHA256 与 experiment_plan.json 中的值一致。
- [ ] 报告达到"Good"级别：每个章节有具体数值支持，训练过程包含 early stopping 细节和 train/val gap 分析。

## 3. 测试报告 (Test Report)
- [ ] test_report.md 已生成到 `products/reports/`。
- [ ] 三列对比完整：Train/Val/Test 三套指标对比，Gap 值已计算（Train-Test Gap + Val-Test Gap）。
- [ ] 泛化能力判定已记录：Val-Test Gap < 0.05 → 泛化良好；0.05-0.10 → 可接受；> 0.10 → 过拟合风险。
- [ ] 基线对比表已包含（相对提升百分比，从 test_metrics.json 读取）。
- [ ] 错误案例分析（Top-5 最大误差样本）已列出，含样本 ID/预测值/实际值/误差/原因推测。
- [ ] Bootstrap 置信区间已从 uncertainty_results.json 读取并填入报告。
- [ ] 可部署性评估结论明确，各标准通过/不通过判定已记录。
- [ ] 测试可视化图已引用正确路径（`lab/experiments/exp_best/eval/figures/`）。

## 4. 模型卡片 (Model Card)
- [ ] model_card.json 已生成到 `products/models/model_v1/`。
- [ ] 五大区块完整填写：
  - data：source、sha256（train/val/test）、n_samples、n_features、split（train/val/test 数量和比例）
  - preprocessing：missing_values、outliers、normalization、feature_pipeline（文件名：feature_pipeline.pkl）
  - model：architecture、hyperparameters（完整字典）、training_config、framework、seed
  - performance：validation（exp_best/metrics.json）、test（exp_best/eval/test_metrics.json）、baseline（exp_best/eval/baseline_metrics.json）
  - reproducibility：seed、data_sha256、code_sha256（4 个 .py 文件）、python_version、reproduction_command
- [ ] code_sha256 已计算最优实验代码包中 4 个 .py 文件（train.py + evaluate.py + shap_analysis.py + uncertainty_analysis.py）。
- [ ] limitations 描述至少 2 条，覆盖数据覆盖范围/外推能力/特定场景表现/计算资源/数据依赖/不确定性中的类别。
- [ ] limitations 描述具体且诚实，非"模型可能在某些情况下表现不佳"等模糊描述。
- [ ] reproduction_command 格式正确：`python lab/scripts/exp_{FE}_{MODEL}/train.py --config lab/scripts/exp_{FE}_{MODEL}/config.json --seed {seed}`。
- [ ] reproduction_command 中的配置文件路径指向的文件存在。

## 5. 模型版本目录 (Model Directory)
- [ ] `products/models/model_v1/` 目录已创建，包含以下文件：
  - model.pkl 或 model.pth（模型权重，从 lab/experiments/exp_best/ 复制）
  - model_card.json（Step 4 生成）
  - feature_pipeline.pkl（从 lab/experiments/exp_best/ 复制，可加载并 transform 新样本）
  - config.json（从 lab/experiments/exp_best/ 复制，含完整超参+种子）
  - inference.py（独立推理脚本，语法检查通过）
- [ ] 模型权重文件可加载（尝试 joblib.load 或 torch.load）。
- [ ] feature_pipeline.pkl 可加载并能正确 transform 样例数据。
- [ ] inference.py 通过语法检查（python -m py_compile）。

## 6. 可复现性验证 (Reproducibility Verification)
- [ ] 数据 SHA256 验证：model_card.json 中的 data_sha256 与原始数据文件（train.csv/val.csv/test.csv）重新计算的 SHA256 逐一比对，完全一致。
- [ ] 代码 SHA256 验证：最优实验代码包中 4 个 .py 文件（train.py/evaluate.py/shap_analysis.py/uncertainty_analysis.py）的 SHA256 与 model_card.json 中的 code_sha256 比对一致。
- [ ] 最优模型一致性：experiment_log.csv 中按验证集主指标排序的最优实验 = model_card.json 中的 experiment.exp_id。
- [ ] 最优模型一致性：实验日志中的模型名/FE 策略/验证集主指标/超参数与模型卡片中的一致。

## 7. 交付物自检报告 (Deliverables Readiness Report)
- [ ] deliverables_readiness_report.md 已生成到 `products/reports/`。
- [ ] 报告包含：交付物清单核对结果（10 项产物逐项检查）、可复现性验证结果（数据 SHA256 3 个 + 代码 SHA256 4 个 + 复现命令格式）、最优模型一致性结果（5 项检查）、自检结论。
- [ ] 自检结论为"通过"，或"需返工"项已列出具体的缺失项/不一致项 + 严重程度 + 修复建议。
- [ ] 严重程度为 High 的"需返工"项已修复后重新确认。

## 8. 跨 Workflow 一致性
- [ ] training_report.md 中的实验路径回顾与 Phase 1-7 各报告的结论一致。
- [ ] test_report.md 中的基线对比与 baseline_report.md 中的基线性能一致。
- [ ] model_card.json 中的超参与 exp_best/config.json 中的超参完全一致。
- [ ] model_card.json 中的验证集指标与 exp_best/metrics.json 中的指标一致。
- [ ] model_card.json 中的测试集指标与 exp_best/eval/test_metrics.json 中的指标一致。
- [ ] `products/experiments/experiment_plan.json` 已归档；`lab/experiments/experiment_log.csv` 执行日志完整，且已**复制**到 `products/experiments/experiment_log.csv`（交付副本与 lab 源一致）。
- [ ] 所有源代码（lab/scripts/exp_*/ + experiment_runner.py）保留在 `lab/scripts/`。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 训练报告 | 通过/需返工 | | High/Med/Low | |
| 测试报告 | 通过/需返工 | | High/Med/Low | |
| 模型卡片 | 通过/需返工 | | High/Med/Low | |
| 模型版本目录 | 通过/需返工 | | High/Med/Low | |
| 数据 SHA256 | 一致/不一致 | | High | |
| 代码 SHA256 | 一致/不一致 | | High | |
| 复现命令 | 可用/不可用 | | High | |
| 最优模型一致性 | 一致/不一致 | | High | |
| 交付物自检报告 | 通过/需返工 | | High/Med/Low | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
