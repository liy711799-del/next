# 分层实验计划设计交付自检清单（Readiness Check）

> 在宣布"实验计划设计完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] `products/reports/fe_report.md`（Phase 3 特征工程）已存在，含 3-5 组 FE 策略代码和策略卡片。
- [ ] `products/reports/model_selection_report.md`（Phase 4 模型选型）已存在，含 3-6 个候选模型及选型理由、通过门槛。
- [ ] `products/reports/data_split_plan.md`（Phase 1 数据切分）已存在，含任务类型判定。
- [ ] `products/reports/baseline_report.md`（Phase 2 基线定义）已存在，含可学性评分。
- [ ] `products/reports/correlation_report.md`（Phase 2 相关性分析）已存在。
- [ ] `products/reports/quality_report.md`（Phase 1 质量评估）已存在。
- [ ] `products/reports/data_profile_report.md`（Phase 1 数据画像）已存在。
- [ ] `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏检测）已存在。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-05）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/`，最终交付输出至 `products/experiments/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。
- [ ] 本 Skill 不执行任何实验代码，只生成计划方案。

## 2. 分层策略设计 (Layered Strategy)
- [ ] 任务类型已正确识别（时序回归/表格分类/表格回归/文本分类/小样本/聚类/异常检测）。
- [ ] 已根据任务类型选择了正确的分层模板（参考 `references/layered_strategy_templates.md`）。
- [ ] 分层策略完整：每层有层名、描述、固定配置、变量定义、实验组列表、通过门槛、回退路径。
- [ ] 子层按影响大小正确排序（如降采样 > 滤波 > 离群处理）。
- [ ] 每个子层有明确的决策规则（如"差异 < 0.02 保留当前"）。
- [ ] 实验组列表完整：exp_id 不重复、变量值正确、角色标注正确、优先级正确。
- [ ] 分层策略摘要已写入 experiment_plan.md。

## 3. 超参搜索空间 (Hyperparameter Spaces)
- [ ] 所有涉及的模型都有独立的超参搜索空间定义。
- [ ] 每个搜索空间包含：search_strategy、n_trials、space（超参字典）、fixed_params（固定参数）。
- [ ] 搜索范围已基于数据规模调整（N < 1K 收紧，N > 50K 可放宽）。
- [ ] 可学性评分 < 40 时搜索空间已大幅收紧。
- [ ] 采样策略合理（小数据用 Grid、大数据用 Random）。
- [ ] 防过拟合规则已应用（N/p < 10 限制 max_depth ≤ 3）。

## 4. 评估指标与层间决策闸门 (Metrics & Decision Gates)
- [ ] 评估指标按任务类型定义：主指标 + 辅指标 + metric_definitions。
- [ ] 每个指标有明确的 range、最优值、基线值。
- [ ] 每层有明确的决策闸门：pass_criteria（通过门槛）+ fallback_action（回退路径）。
- [ ] 通过门槛引用了 Phase 4 定义的阈值（回归 R² > 0.1 / 分类 AUC > 0.55）。
- [ ] 回退路径包含具体检查项和重试选项，回退到指定层或终止条件明确。
- [ ] 子层决策规则已定义（如"差异 < 0.02 保留当前"）。
- [ ] 基线对比方案已定义（相对提升/绝对提升/降低率公式）。
- [ ] baseline_metrics 已从 baseline_report.md 提取并写入。

## 5. 任务自适应配置 (Task-Specific Configs)
- [ ] 5 种可选配置已逐项检查并标记 triggered: true/false。
- [ ] 类别不平衡：已检查最大类占比，若 > 80% 已触发并推荐 SMOTE/重采样/AUC-PR。
- [ ] 时序适配：已检查是否有时间列，若有时序已触发 walk-forward 验证。
- [ ] 小样本：已检查 N < 500，若是已触发 K 折 CV/简化搜索空间。
- [ ] 可解释性：已检查用户要求，若需要已触发线性模型强制/SHAP 配置。
- [ ] 推理延迟：已检查延迟约束，若有已触发轻量模型优先。

## 6. 基础设施与执行优先级 (Infrastructure & Priority)
- [ ] 每层实验的资源需求已估算（耗时、GPU、内存）。
- [ ] 执行优先级已定义（P1-P7，按层排序）。
- [ ] 运行命令模板已生成（每层实验都有对应的 python 命令）。
- [ ] 并行策略已定义：同层可并行，跨层必须串行。
- [ ] GPU 需求已标注（哪些层需要 GPU、最小 VRAM 要求）。
- [ ] CPU 需求已标注（最小/推荐核心数）。
- [ ] 总耗时估算已给出（全串行 vs 层内并行两种场景）。

## 7. 实验计划方案组装 (Plan Assembly)
- [ ] `products/experiments/experiment_plan.json`（最终文件）已生成，JSON 格式正确。
- [ ] `products/experiments/experiment_plan.md`（最终文件）已生成，人类可读。
- [ ] JSON 包含完整结构：metadata / experiment_strategy / decision_gates / hyperparameter_spaces / evaluation_metrics / task_specific_configs / infrastructure_plan / data_contract。
- [ ] JSON 和 Markdown 内容一致。
- [ ] 数据契约明确：输入/输出路径规范 + 特征列对齐要求。
- [ ] 最终验证全部通过（exp_id 唯一性、层间依赖正确、无遗漏）。

## 8. 证据驱动 (Evidence-Driven)
- [ ] 分层变量选择引用了 fe_report.md 的策略卡片。
- [ ] 候选模型引用了 model_selection_report.md 的选型理由。
- [ ] 通过门槛引用了 baseline_report.md 的可学性评分。
- [ ] 回退路径引用了 quality_report.md 的缺陷清单和 pattern_report.md 的泄漏检测。

## 9. 跨 Skill 一致性
- [ ] 分层策略中的模型列表与 model_selection_report.md 中的候选模型一致（3-6 个）。
- [ ] 分层策略中的 FE 策略列表与 fe_report.md 中的策略一致（3-5 组）。
- [ ] 评估指标与 data_split_plan.md 中的任务类型一致。
- [ ] 种子设置与 data_split_plan.md 中的种子一致。
- [ ] 数据 SHA256 与 Phase 1 记录的 SHA256 一致。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 分层策略完整性 | 通过/需返工 | | High | |
| 超参搜索空间 | 通过/需返工 | | High | |
| 评估指标与决策闸门 | 通过/需返工 | | High | |
| 任务自适应配置 | 通过/需返工 | | Med | |
| 基础设施规划 | 通过/需返工 | | Med | |
| 计划方案组装 | 通过/需返工 | | High | |
| 证据驱动 | 通过/需返工 | | Low | |
| 跨 Skill 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
