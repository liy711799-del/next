# 数据清洗报告

> 项目: ${project_name}
> 日期: ${date}
> 基于: `products/reports/quality_report.md`（质量评估）+ `products/reports/data_profile_report.md`（数据画像）

## 1. 清洗前数据质量概况

| 指标 | 值 |
|------|-----|
| 总样本数（训练集） | ${n_train} |
| 总样本数（验证集） | ${n_val} |
| 总样本数（测试集） | ${n_test} |
| 总特征数 | ${n_features} |
| 总缺失值数 | ${total_missing} |
| 总缺失率 | ${total_missing_rate}% |
| Critical 级缺陷数 | ${critical_count} |
| Warning 级缺陷数 | ${warning_count} |

## 2. 清洗需求清单

| 缺陷类型 | 涉及列 | 严重程度 | 质量报告中的具体发现 | 建议策略 |
|----------|--------|----------|---------------------|---------|
${defect_list_rows}

## 3. 缺失值处理

| 列名 | 缺失率 | 分级 | 处理策略 | 填充值/参数 | 来源数据集 | 备注 |
|------|--------|------|---------|------------|-----------|------|
${missing_value_rows}

### 3.1 缺失值处理规则

| 缺失率区间 | 分级 | 数值列策略 | 类别列策略 | 时序列策略 |
|-----------|------|-----------|-----------|-----------|
| < 5% | Green | 均值/中位数填充 | 众数/Unknown 填充 | 前向填充 (ffill) |
| 5% - 30% | Yellow | KNN (k=5) / MICE | 基于模型预测填充 | 插值 (linear/spline) |
| 30% - 50% | Orange | 缺失指示器 + 填充 | Unknown + 缺失指示器 | 评估是否保留 |
| > 50% | Red | 删除列（除非业务关键） | 删除列（除非业务关键） | 删除列 |

## 4. 异常值处理

| 列名 | 检测方法 | 异常样本数 | 处理策略 | 处理后异常数 | 备注 |
|------|---------|-----------|---------|-------------|------|
${outlier_rows}

## 5. 重复值处理

| 检查项 | 重复行数 | 占比 | 处理 |
|--------|---------|------|------|
| 完全重复 | ${full_dup_count} | ${full_dup_pct}% | ${full_dup_action} |
| 关键字段组合重复 | ${key_dup_count} | ${key_dup_pct}% | ${key_dup_action} |

## 6. 不合理值修正

| 约束类型 | 列名 | 约束规则 | 违反样本数 | 处理策略 |
|---------|------|---------|-----------|---------|
${constraint_violation_rows}

## 7. 类型转换记录

| 列名 | 原始类型 | 目标类型 | 转换理由 | 转换函数 |
|------|---------|---------|---------|---------|
${type_conversion_rows}

## 8. 清洗后数据质量对比

| 指标 | 清洗前 | 清洗后 | 变化 |
|------|--------|--------|------|
| 总样本数 | ${n_before} | ${n_after} | ${n_change} |
| 缺失率 | ${missing_before}% | ${missing_after}% | ${missing_change}% |
| 异常值比例 | ${outlier_before}% | ${outlier_after}% | ${outlier_change}% |
| 重复行数 | ${dup_before} | ${dup_after} | ${dup_change} |

## 9. 残留问题（Warning 级别）

${residual_issues_list}

## 10. 清洗后数据路径

| 数据集 | 路径 | SHA256 |
|--------|------|--------|
| 训练集 | `lab/data/cleaned_train.csv` | ${train_sha256} |
| 验证集 | `lab/data/cleaned_val.csv` | ${val_sha256} |
| 测试集 | `lab/data/cleaned_test.csv` | ${test_sha256} |
| 清洗管道 | `lab/models/cleaning_pipeline.pkl` | — |

## 11. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${date} | ${reviewer} | 通过/需调整 | ${notes} |
