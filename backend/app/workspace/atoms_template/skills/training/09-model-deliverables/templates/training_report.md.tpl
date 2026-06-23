# 训练报告：${project_name}

## 1. 基本信息

| 字段 | 值 |
|------|-----|
| 项目 | ${project_name} |
| 任务类型 | ${task_type} |
| 目标列 | ${target_column} |
| 随机种子 | ${random_seed} |
| 创建时间 | ${created_at} |

## 2. 数据概况

| 字段 | 值 |
|------|-----|
| 总样本数 | ${n_samples} |
| 特征数 | ${n_features} |
| 训练集 | ${n_train} |
| 验证集 | ${n_val} |
| 测试集 | ${n_test} |
| 数据 SHA256 | ${data_sha256} |

## 3. 预处理摘要

- 缺失值处理: ${missing_values_strategy}
- 离群值处理: ${outliers_strategy}
- 标准化方法: ${normalization_method}
- 特征工程: ${feature_engineering_summary}

## 4. 模型配置

### 4.1 架构选择理由

${architecture_rationale}

### 4.2 最终超参数

```json
${hyperparameters_json}
```

### 4.3 训练配置

| 参数 | 值 |
|------|-----|
| 优化器 | ${optimizer} |
| 学习率 | ${learning_rate} |
| Batch Size | ${batch_size} |
| Epochs | ${epochs} |
| Early Stopping | ${early_stopping} |
| 损失函数 | ${loss_function} |

## 5. 训练过程

### 5.1 Loss 曲线

![Training Loss](../../lab/experiments/${best_exp_id}/figures/training_loss.png)

### 5.2 关键训练事件

| Epoch | 事件 | Train Loss | Val Loss | 说明 |
|-------|------|-----------|----------|------|
${training_events_rows}

## 6. 验证集表现

### 6.1 多指标对比

| 指标 | 基线 | 当前模型 | 改善 |
|------|------|---------|------|
${metrics_comparison_rows}

### 6.2 与基线对比

| 模型 | RMSE | MAE | R² | 训练时间(s) |
|------|------|-----|-----|-----------|
| 基线 | ${baseline_rmse} | ${baseline_mae} | ${baseline_r2} | ${baseline_time} |
| 当前 | ${current_rmse} | ${current_mae} | ${current_r2} | ${current_time} |

## 7. 实验路径回顾

### Phase 1: 数据理解与画像

${phase_1_summary}

### Phase 2: 深层数据分析

${phase_2_summary}

### Phase 3: 特征工程策略

${phase_3_summary}

### Phase 4: 模型选型

${phase_4_summary}

### Phase 5: 实验计划

${phase_5_summary}

### Phase 6: 训练执行

${phase_6_summary}

### Phase 7: 评估执行

${phase_7_summary}

## 8. 关键发现

- ${finding_1}
- ${finding_2}
- ${finding_3}

## 9. 风险与限制

- ${risk_1}
- ${risk_2}
- ${limitation_1}

## 10. 复现信息

```bash
${reproduction_command}
```

| 字段 | 值 |
|------|-----|
| 代码 SHA256 | ${code_sha256} |
| 数据 SHA256 | ${data_sha256} |
| 随机种子 | ${seed} |
