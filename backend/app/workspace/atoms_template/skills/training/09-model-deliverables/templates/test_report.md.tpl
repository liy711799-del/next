# 测试报告：${project_name}

## 1. 测试数据描述

| 字段 | 值 |
|------|-----|
| 测试集样本数 | ${n_test} |
| 特征数 | ${n_features} |
| 数据来源 | ${test_data_source} |
| 时间范围 | ${time_range} |

## 2. 质量检查

- [ ] 缺失值比例: ${missing_pct}%
- [ ] 离群值数量: ${outlier_count}
- [ ] 数据分布与训练集一致: ${distribution_match}
- [ ] 特征范围在训练集范围内: ${feature_range_ok}

## 3. 核心指标

### 3.1 三集对比

| 指标 | 训练集 | 验证集 | 测试集 |
|------|--------|--------|--------|
| RMSE | ${train_rmse} | ${val_rmse} | ${test_rmse} |
| MAE | ${train_mae} | ${val_mae} | ${test_mae} |
| R² | ${train_r2} | ${val_r2} | ${test_r2} |
| ${task_specific_metric} | ${train_val} | ${val_val} | ${test_val} |

### 3.2 与基线对比

| 模型 | RMSE | MAE | R² | 改善幅度 |
|------|------|-----|-----|---------|
| 基线 | ${baseline_rmse} | ${baseline_mae} | ${baseline_r2} | - |
| 当前 | ${test_rmse} | ${test_mae} | ${test_r2} | ${improvement}% |

## 4. 分步表现（时序专属）

| 预测步长 | RMSE | MAE | 方向准确率 |
|---------|------|-----|-----------|
| Step 1 | ${step1_rmse} | ${step1_mae} | ${step1_dir} |
| Step 2 | ${step2_rmse} | ${step2_mae} | ${step2_dir} |
${step_rows}

## 5. 预测曲线可视化

![Prediction vs Actual](../../lab/experiments/${best_exp_id}/eval/figures/pred_vs_actual.png)
![Residual Distribution](../../lab/experiments/${best_exp_id}/eval/figures/residual_hist.png)
![Residual QQ Plot](../../lab/experiments/${best_exp_id}/eval/figures/residual_qq.png)

## 6. 残差分析

| 统计量 | 值 |
|--------|-----|
| 残差均值 | ${residual_mean} |
| 残差标准差 | ${residual_std} |
| 残差偏度 | ${residual_skewness} |
| 残差峰度 | ${residual_kurtosis} |
| 正态性检验 p-value | ${normality_pvalue} |

## 7. 错误案例分析

### Top-5 最大误差

| 排名 | 样本ID | 预测值 | 实际值 | 误差 | 可能原因 |
|------|--------|--------|--------|------|---------|
${error_case_rows}

## 8. 分类任务专属（如适用）

### 8.1 混淆矩阵

![Confusion Matrix](../../lab/experiments/${best_exp_id}/eval/figures/confusion_matrix.png)

### 8.2 ROC / PR 曲线

![ROC Curve](../../lab/experiments/${best_exp_id}/eval/figures/roc_curve.png)
![PR Curve](../../lab/experiments/${best_exp_id}/eval/figures/pr_curve.png)

### 8.3 校准曲线

![Calibration Curve](../../lab/experiments/${best_exp_id}/eval/figures/calibration_curve.png)

### 8.3 各类别表现

| 类别 | Precision | Recall | F1 | Support |
|------|-----------|--------|-----|---------|
${class_performance_rows}

## 9. 置信区间（Bootstrap, n=1000）

| 指标 | 95% CI 下限 | 点估计 | 95% CI 上限 |
|------|------------|--------|------------|
| RMSE | ${rmse_lower} | ${rmse_point} | ${rmse_upper} |
| MAE | ${mae_lower} | ${mae_point} | ${mae_upper} |
| R² | ${r2_lower} | ${r2_point} | ${r2_upper} |

## 10. 结论

### 10.1 可部署性评估

| 标准 | 结果 | 说明 |
|------|------|------|
| 测试集 R² > ${threshold} | ${deploy_pass_fail_1} | ${deploy_note_1} |
| 验证-测试差距 < 5% | ${deploy_pass_fail_2} | ${deploy_note_2} |
| 残差正态性 | ${deploy_pass_fail_3} | ${deploy_note_3} |
| 无系统性偏差 | ${deploy_pass_fail_4} | ${deploy_note_4} |

### 10.2 改进建议

1. ${suggestion_1}
2. ${suggestion_2}
3. ${suggestion_3}

### 10.3 最终结论

${conclusion}
