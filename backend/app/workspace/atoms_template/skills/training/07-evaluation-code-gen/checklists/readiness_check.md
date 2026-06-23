# 评估代码生成交付自检清单（Readiness Checklist: Workflow 01-03）

> 在宣布"评估代码生成完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] `products/experiments/experiment_plan.json`（Phase 5 实验计划）已存在，含 experiment_strategy.layers 分层结构、评估指标定义、层间决策闸门。
- [ ] `products/experiments/experiment_plan.md`（Phase 5 实验计划报告）已存在。
- [ ] `products/reports/baseline_report.md`（Phase 2 基线定义）已存在，含基线模型配置与性能。
- [ ] `products/reports/model_selection_report.md`（Phase 4 模型选型）已存在。
- [ ] `products/reports/fe_report.md`（Phase 3 特征工程报告）已存在，含特征列表。
- [ ] `lab/scripts/exp_l{LAYER}_*/` 目录（Phase 6 按层生成的代码包）已存在。
- [ ] `lab/scripts/exp_l{LAYER}_*/config.json`（Phase 6 按层生成的配置文件）已存在。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-03）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单：evaluate.py、shap_analysis.py、uncertainty_analysis.py、baseline_eval.py。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/scripts/exp_*/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 评估指标实现 (Workflow 01 — Metrics Implementation)
- [ ] 当前层每个实验组的 evaluate.py 已生成（N_FE × N_MODELS 个），放在正确的代码包目录中（lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/）。
- [ ] 评估脚本覆盖当前任务类型的所有必含指标（参考 Workflow 01 Step 2 表格逐行核对）。
- [ ] 每个任务类型有独立的指标函数（compute_regression_metrics / compute_binary_classification_metrics 等）。
- [ ] 基线对比已实现：相对提升公式区分"越大越好"/"越小越好"，基线为 0 时改用绝对提升。
- [ ] baseline_eval.py 已生成（全局共享），包含当前任务类型的正确基线策略。
- [ ] 接口验证逻辑已嵌入 evaluate.py（模型文件存在性、pipeline 存在性、config.json 完整性）。
- [ ] 每个 evaluate.py 支持 CLI 参数独立运行（--model-path, --pipeline-path, --config, --output-dir）。
- [ ] 每个 evaluate.py 包含完整的 `run()` 入口函数。

## 3. SHAP 可解释性 (Workflow 02 — Interpretability)
- [ ] 当前层每个实验组的 shap_analysis.py 已生成（N_FE × N_MODELS 个）。
- [ ] SHAP explainer 自动选择逻辑已实现（树→TreeExplainer, 线性→LinearExplainer, DL→DeepExplainer, fallback→KernelExplainer）。
- [ ] Summary plot 生成代码已包含（标注 Top-3 最强特征）。
- [ ] Waterfall plot 生成代码已包含（至少 4 个典型样本：最高/最低/最大误差/边界）。
- [ ] Dependence plot 生成代码已包含（Top-5 特征）。
- [ ] 排列重要性计算代码已实现（n_repeats=10, random_state=42）。
- [ ] SHAP vs Permutation 对比逻辑已实现，排名差异 > 3 位的特征标注"需调查"。
- [ ] SHAP 值求和验证逻辑已嵌入（sum(SHAP) ≈ prediction - base_value，误差 < 0.01）。
- [ ] 每个 shap_analysis.py 支持 CLI 参数独立运行。

## 4. 不确定性量化与可视化 (Workflow 03 — Uncertainty & Visualization)
- [ ] 当前层每个实验组的 uncertainty_analysis.py 已生成（N_FE × N_MODELS 个）。
- [ ] 回归 Bootstrap CI 已实现（1000 resamples，95% CI）。
- [ ] 回归预测区间已实现（残差法：正态→±zσ，非正态→经验分位数）。
- [ ] 分类概率校准已实现（ECE/MCE/Brier Score，10 个桶）。
- [ ] 分类预测熵已实现（-sum(p*log(p))）。
- [ ] 高不确定性样本识别已实现（Top-5 + 原因推测字段）。
- [ ] 可视化图表生成逻辑已内嵌到脚本中：
  - 回归：pred_vs_actual / residual_vs_pred / residual_hist / residual_qq / bootstrap_ci / uncertainty_samples
  - 分类：roc_curve / calibration_curve / confusion_matrix / uncertainty_samples
- [ ] 每个图表有明确用途和规范的命名。
- [ ] 图表质量要求：标题/轴标签/图例/分辨率 ≥ 150 dpi / 中文字体正确。
- [ ] 每个 uncertainty_analysis.py 支持 CLI 参数独立运行。

## 5. 跨 Workflow 一致性
- [ ] evaluate.py / shap_analysis.py / uncertainty_analysis.py 使用相同的 config.json 配置。
- [ ] 三个脚本的模型加载方式一致（.pkl/.pth 支持）。
- [ ] 特征列名对齐：所有脚本使用相同的 pipeline.transform 输出。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。

## 6. 代码即资产确认
- [ ] 确认：本 Skill 只生成了代码文件（.py），未执行任何评估代码。
- [ ] 确认：未产出任何评估结果、模型权重、或图表文件。
- [ ] 确认：所有代码可独立运行（语法正确、import 完整、参数化）。
- [ ] 确认：所有代码包含完整的 docstring 和类型注解。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 评估指标实现 | 通过/需返工 | | High/Med/Low | |
| SHAP 可解释性 | 通过/需返工 | | High/Med/Low | |
| 不确定性量化 | 通过/需返工 | | High/Med/Low | |
| 可视化完整性 | 通过/需返工 | | Med | |
| 基线评估 | 通过/需返工 | | High | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |
| 代码即资产 | 通过/需返工 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
