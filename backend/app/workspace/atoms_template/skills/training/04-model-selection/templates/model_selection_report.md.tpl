# 模型选型决策报告

> 项目: ${project_name}
> 日期: ${date}

## 1. 任务判定

| 维度 | 值 |
|------|-----|
| 任务类型 | ${task_type} |
| 数据规模 | ${n_samples} 样本, 原始特征 ${n_features_raw}, 预期特征数范围 [${p_min}, ${p_max}] |
| 预期实验组（来自 fe_report.md） | ${fe_experiment_groups} |
| 信号特性 | ${signal_characteristics} |
| 可解释性需求 | ${interpretability_requirement} |
| 计算资源约束 | ${compute_constraints} |

## 2. 候选模型及理由

### 2.1 基线模型

| 模型 | 选择理由 | 预期表现 |
|------|---------|---------|
${baseline_models_rows}

### 2.2 主力候选模型

| 模型 | 选择理由 | 预期优势 | 预期风险 |
|------|---------|---------|---------|
${main_candidates_rows}

### 2.3 探索性模型

| 模型 | 选择理由 | 期望验证的假设 |
|------|---------|---------------|
${exploratory_models_rows}

## 3. 实验矩阵设计（Layer 1: 信号可学性）

| 实验编号 | 模型 | 关键超参 | 目的 |
|---------|------|---------|------|
${layer1_experiments_rows}

## 4. 排除的模型及原因

| 模型 | 排除原因 |
|------|---------|
${excluded_models_rows}

## 5. 选型决策依据

- 模型库参考: `references/model_decision_matrix.md`
- 特征工程报告: `products/reports/fe_report.md`
- 数据分析参考: `products/reports/correlation_report.md` + `products/reports/baseline_report.md`
- 数据规模适配: ${scale_recommendation}

## 6. 下一步

- 进入实验计划制定阶段（Skill 5）
- 候选模型数量: ${n_candidates} 个
- 预计实验总数: ${estimated_total_experiments} 个
