# 数据浅层理解报告

> 项目: ${project_name}
> 日期: ${date}

## 1. 数据概况

| 指标 | 值 |
|------|-----|
| 样本数 | ${n_samples} |
| 特征数 | ${n_features} |
| 目标变量 | ${target_name} |
| 任务类型 | ${task_type} |
| 数据文件 SHA256 | ${data_sha256} |

## 2. 字段类型分布

| 字段 | 类型 | 缺失率 | 唯一值 | 备注 |
|------|------|--------|--------|------|
${column_rows}

## 3. 目标变量分布

${target_distribution_description}

## 4. 数据质量问题

${data_quality_issues_list}

## 5. 基线策略

- 基线模型: ${baseline_model}
- 预期指标: ${baseline_metric} ≈ ${baseline_value}

## 6. 业务约束

- 推理延迟要求: ${inference_latency_requirement}
- 可解释性要求: ${interpretability_requirement}
- 模型大小限制: ${model_size_limit}

## 7. 下一步建议

- 重点关注: ${key_focus}
- 潜在风险: ${potential_risks}
- 建议进入深层分析: ✅ / ❌
