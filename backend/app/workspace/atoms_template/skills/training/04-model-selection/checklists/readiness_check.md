# 模型选型交付自检清单（Readiness Checklist: Workflow 01-04）

> 在宣布"模型选型完成"前，必须通过以下所有检查。

## 0. 前置依赖存在性
- [ ] `products/reports/fe_report.md`（Phase 3 特征工程报告，含 5 组实验策略卡片、预期特征数）已存在。
- [ ] `products/data/train.csv`、`val.csv`、`test.csv`（Phase 1 原始切分数据）已存在。
- [ ] `products/reports/correlation_report.md`（Phase 2 相关性）已存在。
- [ ] `products/reports/baseline_report.md`（Phase 2 基线/可学性）已存在。
- [ ] `products/reports/schema_report.md`（Phase 1 Schema 审计）已存在。
- [ ] `products/reports/data_profile_report.md`（Phase 1 数据画像）已存在。

## 1. 执行计划与交付分区 (Plan & Delivery)
- [ ] 已在执行第一个 workflow 前输出"覆盖本次所有 workflows（01-04）的统一 plan"并获得用户确认。
- [ ] plan 已逐 workflow 列出强制产出物清单：task_profile.md、candidate_models.md、model_selection_report.md、model_capability_matrix.md。
- [ ] plan 已显式声明产物分区：过程文件输出至 `lab/`，最终交付输出至 `products/`。
- [ ] plan 包含"产出物对照表"，已逐条对照 workflows 文件的 `## 产出物` 清单逐行复制。

## 2. 任务画像 (Task Profiling)
- [ ] task_profile.md 已生成，6+ 维度完整填写：类型（二分类/多分类/回归）、规模（N/p_raw/预期特征数范围）、信号（baseline_report 可学性评分）、可解释性要求、资源约束（GPU/内存）、延迟要求（ms）。
- [ ] 预期特征数来自 fe_report.md 的策略卡片（e1~e5 各组预期特征数），非 final_feature_list.json。
- [ ] 信号特性已判断：线性 vs 非线性主导（correlation_report 中 Pearson 与互信息的差异）。
- [ ] 硬性约束（必须满足）和软性约束（优先满足）已分类。
- [ ] 约束条件已显式写入 task_profile.md 的 constraints 区块。
- [ ] 数据规模 N 已记录，所属区间已标注（<1K / 1K-50K / 50K-500K / >500K）。

## 3. 模型匹配 (Model Matching)
- [ ] candidate_models.md 已生成。
- [ ] 候选模型数量在 3-6 个范围内（太少 <3 无法对比，太多 >6 浪费资源）。
- [ ] 覆盖三个角色：基线（1-2 个）+ 主力（2-3 个）+ 探索（1-2 个）。
- [ ] 基线模型至少包含 1 个（Dummy/Linear）。
- [ ] 每个候选模型的选择理由关联了具体数据特征或约束（Good：有数据引用；Bad：无理由）。
- [ ] 每个排除模型的排除原因关联了具体约束条件（数据规模/模态/资源/延迟/可解释性）。
- [ ] 数据规模适配已检查：N < 1K 不含大型 DL，N > 500K 不排除 DL。
- [ ] 模态适配已检查：表格/时序/文本/图数据选择了正确的候选模型集合。

## 4. 实验矩阵 (Experiment Matrix)
- [ ] 每个候选模型都有 1 个 Layer 1 实验设计（默认超参快速验证）。
- [ ] 默认超参已设置（不做精调），使用文献/文档推荐值。
- [ ] 通过/回退条件已定义：回归 R² > 0.1 / 分类 AUC > 0.55。
- [ ] 评估指标已确定（主指标 + 辅助指标），与任务类型匹配。
- [ ] CV 策略已选择（按数据规模：N < 5K 用 5-fold，N >= 50K 用单次评估）。
- [ ] 预计实验总数已估算，受预算控制约束。

## 5. 选型报告 (Selection Report)
- [ ] `products/reports/model_selection_report.md` 已生成。
- [ ] 报告包含：任务判定、候选模型及理由、实验矩阵、排除模型及原因。
- [ ] model_capability_matrix.md 已生成（模型能力对比表）。
- [ ] 候选模型数量确认（3-6 个，覆盖基线+主力+探索）。
- [ ] Layer 1 实验通过门槛和回退路径已记录。

## 6. 跨 Workflow 一致性
- [ ] 任务画像中的约束条件在模型匹配中实际被执行（排除/降权）。
- [ ] 实验矩阵中的模型与候选模型清单一一对应。
- [ ] 候选模型列表与下游训练代码生成的 MODEL_REGISTRY 一致。
- [ ] baseline_report 中的基线模型在候选模型中作为"基线角色"存在。
- [ ] 特征数引用自 fe_report.md（预期特征数），与 task_profile.md 一致。
- [ ] 所有 workflow 的确认记录已填写，且确认发生在进入下一 workflow 之前（可追溯）。

---

**自检结论**:

| 项目 | 结论 | 问题描述（如有） | 严重程度 | 修复建议 |
|:---|:---|:---|:---|:---|
| 任务画像 | 通过/需返工 | | High/Med/Low | |
| 模型匹配 | 通过/需返工 | | High/Med/Low | |
| 实验矩阵 | 通过/需返工 | | High/Med/Low | |
| 选型报告 | 通过/需返工 | | High/Med/Low | |
| 跨 Workflow 一致性 | 一致/不一致 | | High | |

- [ ] 通过 (Ready to Submit)
- [ ] 需返工 (Needs Rework) — High 级问题必须修复后重新确认
