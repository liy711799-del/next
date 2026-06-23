# 任务画像报告

> 项目: ${project_name}
> 日期: ${date}

## 1. 任务判定

| 维度 | 值 | 来源 | 对选型的影响 |
|------|----|------|-------------|
| 任务类型 | ${task_type} | schema_report | ${task_type_impact} |
| 数据模态 | ${modality} | data_profile_report | ${modality_impact} |
| 样本数 N | ${n_samples} | data_profile_report | ${scale_impact} |
| 原始特征数 p_raw | ${n_features_raw} | data_profile_report | ${dimensionality_impact} |
| 预期特征数范围 | [${p_min}, ${p_max}] | fe_report.md 策略卡片 | 参考 e1~e5 预期特征数 |
| 信号特性 | ${signal_characteristics} | correlation_report | ${signal_impact} |
| 可解释性需求 | ${explainability} | 用户要求/默认 | ${explainability_impact} |
| 计算资源 | ${compute} | 用户提供/默认 | ${compute_impact} |
| 推理延迟要求 | ${latency} | 用户要求/默认 | ${latency_impact} |
| 可学性综合评分 | ${learnability_score} | baseline_report | ${learnability_impact} |

## 2. 约束条件分类

### 2.1 硬性约束（不可违反）

| 约束 | 描述 | 影响的模型 |
|------|------|-----------|
${hard_constraint_rows}

### 2.2 软性约束（可权衡）

| 约束 | 描述 | 影响的模型 |
|------|------|-----------|
${soft_constraint_rows}

## 3. 信号特性分析

| 信号类型 | 判断依据 | 偏好模型类别 |
|---------|---------|-------------|
| 线性/非线性主导 | ${linearity_evidence} | ${linear_preference} |
| 时序依赖 | ${temporal_evidence} | ${temporal_preference} |
| 空间依赖 | ${spatial_evidence} | ${spatial_preference} |
| 混合信号 | ${mixed_evidence} | ${mixed_preference} |

## 4. 数据规模适配建议

| 样本量区间 | 推荐模型类别 | 排除模型类别 | 理由 |
|-----------|-------------|-------------|------|
| N < 1,000 | 树模型/线性模型 | 大型 DL | 过拟合风险 |
| 1K - 50K | 树模型/中型 DL | 大型 Transformer | 数据不足以训练 |
| > 50K | 全部类别 | 无 | 大部分模型可用 |

## 5. 可学性评分详情

| 分项 | 分数 (0-20) | 说明 |
|------|------------|------|
| 信号强度 | ${signal_score} | ${signal_note} |
| 数据质量 | ${quality_score} | ${quality_note} |
| 特征丰富度 | ${feature_score} | ${feature_note} |
| 分布稳定性 | ${stability_score} | ${stability_note} |
| 任务清晰度 | ${task_score} | ${task_note} |
| **综合** | **${total_score}/100** | — |

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${date} | ${reviewer} | 通过/需调整 | ${notes} |
