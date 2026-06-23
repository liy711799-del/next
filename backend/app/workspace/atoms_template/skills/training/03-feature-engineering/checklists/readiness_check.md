# 特征工程代码工厂交付自检清单（Readiness Checklist: Workflow 01-06）

> 在宣布"特征工程代码工厂完成"前，必须通过以下所有检查。
> **注意**：本 Skill 不执行代码、不产出数据集，产出物为代码文件（.py）和报告（.md）。

## 0. 前置依赖存在性
- [ ] `products/reports/data_profile_report.md`（Phase 1 数据画像）已存在。
- [ ] `products/reports/schema_report.md`（Phase 1 Schema 审计）已存在。
- [ ] `products/reports/quality_report.md`（Phase 1 质量评估）已存在，含"通过/不通过"结论。
- [ ] `products/reports/data_split_plan.md`（Phase 1 切分方案）已存在。
- [ ] `products/reports/correlation_report.md`（Phase 2 相关性）已存在。
- [ ] `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏）已存在。
- [ ] `products/reports/baseline_report.md`（Phase 2 基线/可学性）已存在。
- [ ] `products/data/train.csv`、`products/data/val.csv`、`products/data/test.csv` 已存在。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-06）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单：策略卡片（5 个）、代码片段（~12 个）、完整实验代码（3 个）、报告（1 个）、图表（2 张）。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/`，最终交付输出至 `products/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 清洗策略设计 (Data Cleaning Design)
- [ ] 3 组清洗策略已设计完成（e1 保守/e2 标准/e3 激进），每组在至少一个环节上不同。
- [ ] 清洗策略引用了 quality_report 的具体发现（如"e2 清洗：MICE 填充，引用 quality_report 中 feature_A 缺失率 23.7%"）。
- [ ] 清洗代码片段已生成（e1_clean.py, e2_clean.py, e3_clean.py）。
- [ ] 清洗策略卡片已输出到 `lab/strategies/cleaning_strategy.md`。

## 3. 编码/缩放策略设计 (Encoding & Scaling Design)
- [ ] 3 组编码/缩放策略已设计完成，每组在至少一个环节上不同。
- [ ] Target Encoding 策略必须使用 k-fold CV 方式（代码中包含 CV 逻辑）。
- [ ] 编码/缩放代码片段已生成（e1/e2/e3）。
- [ ] 编码/缩放策略卡片已输出到 `lab/strategies/encoding_scaling_strategy.md`。

## 4. 特征构造策略设计 (Feature Construction Design)
- [ ] 3 组特征构造策略已设计完成，每组在至少一个环节上不同。
- [ ] 所有构造策略引用了 correlation_report/pattern_report 的具体发现。
- [ ] 时序特征无前向泄漏（仅用 t 及之前信息，禁止 T+1 数据用于预测 T）。
- [ ] 特征构造代码片段已生成（e1/e2/e3）。
- [ ] 特征构造策略卡片已输出到 `lab/strategies/construction_strategy.md`。

## 5. 降维策略设计（Dimension Reduction Design，可选）
- [ ] 降维必要性评估已完成（p > 100 或 N/p < 10，执行或跳过均有记录）。
- [ ] 若执行降维，已作为实验变量引入实验组（e2/e3）。
- [ ] 降维策略卡片已输出到 `lab/strategies/dim_reduction_strategy.md`。

## 6. 特征选择策略设计 (Feature Selection Design)
- [ ] 3 组特征选择策略已设计完成，每组在至少一个环节上不同。
- [ ] 选择策略引用了 correlation_report 的共线发现。
- [ ] 特征选择代码片段已生成（e1/e2/e3）。
- [ ] 特征选择策略卡片已输出到 `lab/strategies/selection_strategy.md`。

## 7. 实验代码组装 (Experiment Code Assembly)
- [ ] 3 组完整实验代码已生成（fe_e1.py, fe_e2.py, fe_e3.py），输出到 `lab/scripts/`。
- [ ] 每组实验代码包含完整的 `run(data_dir, output_dir, seed=42)` 入口函数。
- [ ] 代码使用 sklearn Pipeline 结构，严格 fit on train → transform on val/test。
- [ ] 代码语法验证通过（Python import 无报错，语法正确）。
- [ ] 每组代码包含 argparse 参数解析（--data-dir, --output-dir, --seed）。
- [ ] 每组代码包含种子固化（np.random.seed(seed)）。
- [ ] 每组代码包含日志输出（logging）。
- [ ] **确认：未执行任何代码、未产出任何数据集（final_features_*.csv）**。
- [ ] 特征工程报告已输出到 `products/reports/fe_report.md`。
- [ ] 策略对比图已生成到 `lab/diagrams/03_strategy_comparison.png`。
- [ ] 预期特征数变化图已生成到 `lab/diagrams/03_feature_count_comparison.png`。
- [ ] 报告中已引用所有图表路径。

## 8. 跨 Workflow 一致性
- [ ] 清洗策略引用了 quality_report.md 的具体发现。
- [ ] 构造策略引用了 correlation_report.md 和 pattern_report.md 的建议。
- [ ] 降维决策引用了 baseline_report.md 的可学性评分。
- [ ] 3 组实验代码之间的差异与策略设计一致（e1 保守 < e2 标准 < e3 激进）。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 清洗策略 | 通过/需返工 | | High/Med/Low | |
| 编码/缩放策略 | 通过/需返工 | | High/Med/Low | |
| 特征构造策略 | 通过/需返工 | | High/Med/Low | |
| 降维策略（可选） | 通过/跳过/需返工 | | High/Med/Low | |
| 特征选择策略 | 通过/需返工 | | High/Med/Low | |
| 实验代码完整性 | 通过/需返工 | | High | |
| 代码语法验证 | 通过/失败 | | High | |
| 特征工程报告 | 通过/需返工 | | High/Med/Low | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
