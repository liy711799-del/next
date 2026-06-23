# 分层实验计划方案 (Layered Experiment Plan)

> 生成时间: ${generated_at}
> 项目: ${project_name}
> 策略类型: layered_sequential（分层递进，逐层固定）

---

## 0. 基本信息

| 项目 | 值 |
|------|-----|
| 任务类型 | ${task_type} |
| 数据模态 | ${data_modality} |
| 目标列 | ${target_column} |
| 样本数 (N) | ${n_samples} |
| 原始特征数 (p) | ${n_raw_features} |
| 预期特征数范围 | [${p_min}, ${p_max}] |
| 可学性评分 | ${learnability_score}/100 |
| 随机种子 | ${seed} |
| 分层策略 | ${total_layers} 层递进 |
| 预计实验总数 | ${total_experiments} |
| 预计总耗时 | ${estimated_hours} 小时 |

### 0.1 FE 策略摘要

| 策略 | 名称 | 清洗 | 编码/缩放 | 构造 | 降维 | 选择 | 预期特征数 |
|------|------|------|----------|------|------|------|-----------|
| e1 | ${name} | ${method} | ${method} | ${method} | ${method} | ${method} | ${n} |
| e2 | ${name} | ${method} | ${method} | ${method} | ${method} | ${method} | ${n} |
| e3 | ${name} | ${method} | ${method} | ${method} | ${method} | ${method} | ${n} |

### 0.2 候选模型摘要

| 模型 | 角色 | 家族 | 选择理由 |
|------|------|------|---------|
| ${model} | ${role} | ${family} | ${reason} |

---

## 1. 分层实验策略

### Layer 1: 信号可学性验证

- **搜索空间**: 全量模型 × 全量 FE 策略，使用默认超参快速验证
- **变量**: model × fe_strategy
- **模型候选**: Dummy/LogisticRegression/Ridge/Lasso/SVM/KNN/DecisionTree/RandomForest/XGBoost/LightGBM/CatBoost/AdaBoost/MLP/LinearRegression 等
- **FE 候选**: e1（保守）/ e2（标准）/ e3（激进）/ e4（模态特化）/ e5（降维特化）
- **预计实验数**: ${n_experiments_l1}
- **固定配置**: 无
- **通过条件**: ${pass_criteria_description}
- **回退路径**: ${fallback_description}

### Layer 2: FE 策略确定

- **搜索空间**: 固定 Layer 1 最优模型，搜索所有 FE 策略
- **变量**: fe_strategy（仅变这一项）
- **固定项**: model ← 来自 Layer 1 真实结果
- **预计实验数**: 5
- **通过条件**: ${pass_criteria_description}
- **回退路径**: ${fallback_description}

### Layer 3: 模型架构与窗口确定

- **搜索空间**: 固定最优模型+FE，搜索网络架构、输入/输出窗口
- **变量**: architecture × input_window × output_window
- **固定项**: model + fe_strategy ← 来自 Layer 1/2 真实结果
- **预计实验数**: 12
- **通过条件**: ${pass_criteria_description}
- **回退路径**: ${fallback_description}

### Layer 4: 损失函数与训练策略确定

- **搜索空间**: 固定全部上游配置，搜索损失函数和优化器
- **变量**: loss_function × optimizer × lr_scheduler
- **固定项**: model + fe + arch + window ← 来自 Layer 1/2/3 真实结果
- **预计实验数**: 15
- **通过条件**: ${pass_criteria_description}
- **回退路径**: ${fallback_description}

### Layer 5: 超参精调

- **搜索空间**: 固定全部配置，仅搜索细粒度超参（学习率/dropout/batch_size/weight_decay）
- **变量**: hyperparams（15 组 Random Search）
- **固定项**: model + fe + arch + window + loss ← 来自 Layer 1/2/3/4 真实结果
- **搜索策略**: Random Search，${n_trials} 组
- **回退**: 无（本层为最终层，直接输出最优配置）

---

## 2. 超参搜索空间

### 2.1 ${Model_Name}

| 参数 | 候选值 | 采样方式 | 说明 |
|------|--------|---------|------|
| ${param} | [${values}] | ${sampling} | ${description} |

- **搜索策略**: ${grid|random|bayesian}
- **推荐搜索组数**: ${n_trials}
- **数据规模调整**: ${adjustment_description}

### 2.2 ${Model_Name}

...

---

## 3. 评估指标

### 3.1 指标定义

| 类型 | 指标 | 范围 | 最优值 | 基线值 |
|------|------|------|--------|--------|
| **主指标** | ${metric} | ${range} | ${best} | ${baseline} |
| 辅指标 | ${metric} | ${range} | ${best} | ${baseline} |

### 3.2 基线对比方案

- **基线模型**: ${baseline_model}
- **基线预期 ${primary_metric}**: ${value}
- **相对提升公式**: `(model - baseline) / abs(baseline) * 100%`

---

## 4. 层间决策闸门

| 层 | 通过条件 | 回退动作 | 终止条件 |
|----|---------|---------|---------|
| Layer 1 | ${condition1} | ${fallback1} | ${terminate1} |
| Layer 2 | ${condition2} | ${fallback2} | ${terminate2} |
| Layer 3 | ${condition3} | ${fallback3} | ${terminate3} |
| Layer 4 | ${condition4} | ${fallback4} | ${terminate4} |
| Layer 5 | ${condition5} | 无回退 | — |

---

## 5. 任务自适应配置

| 配置项 | 是否触发 | 触发条件 | 推荐操作 |
|--------|---------|---------|---------|
| 类别不平衡 | ${Yes/No} | 最大类占比 ${ratio}% | ${actions} |
| 时序适配 | ${Yes/No} | ${condition} | ${actions} |
| 小样本适配 | ${Yes/No} | N=${n} | ${actions} |
| 可解释性适配 | ${Yes/No} | ${condition} | ${actions} |
| 推理延迟适配 | ${Yes/No} | 延迟要求 ${ms}ms | ${actions} |

---

## 6. 基础设施规划

### 6.1 资源需求估算

| 层 | 实验数 | 单实验耗时 | GPU | 内存 | 本层总耗时 |
|----|--------|-----------|-----|------|-----------|
| Layer 1 | ${n} | ${time} | 无 | ${gb}GB | ${time} |
| Layer 2 | ${n} | ${time} | 无 | ${gb}GB | ${time} |
| Layer 3 | ${n} | ${time} | 无 | ${gb}GB | ${time} |
| Layer 4 | ${n} | ${time} | 需 ≥ ${gb}GB VRAM | ${gb}GB | ${time} |
| Layer 5 | ${n} | ${time} | 需 ≥ ${gb}GB VRAM | ${gb}GB | ${time} |
| **合计** | **${n}** | — | — | — | **${total_time}** |

### 6.2 GPU 需求
- Layer 1-3：纯 CPU 即可
- Layer 4-5：需要 GPU ≥ ${vram}GB VRAM（推荐 ${recommended_gpu}）

### 6.3 并行策略
- 同层内相同模型的不同实验：可并行
- 同层内不同模型的不同实验：可并行
- 跨层实验：**必须串行**（后层依赖前层最优配置）

---

## 7. 数据契约

### 7.1 输入规范
- **原始数据目录**: `input/raw/`
- **必须文件**: `train.csv`, `val.csv`, `test.csv`
- **特征列表**: 通过 fe_report.md 中的策略卡片定义
- **列对齐要求**: 所有实验组必须使用 fe_report.md 中定义的列名和顺序

### 7.2 输出规范
- **实验输出目录**: `lab/experiments/{exp_id}/`
- **每组实验产出**: `best_model.pkl/.pth`, `metrics.json`, `train.log`, `config.json`, `feature_pipeline.pkl`
- **评估输出目录**: `lab/experiments/{exp_id}/eval/`
- **评估产出**: `test_metrics.json`, `uncertainty_results.json`

---

## 8. 后端执行指南

### Step 1: 按层生成代码（Phase 6/7）
```
Layer 1 代码生成 → 后端执行 Layer 1 → 层间决策
  ↓ 通过
Layer 2 代码生成 → 后端执行 Layer 2 → 层间决策
  ↓ 通过
...
```

### Step 2: 执行训练（按层顺序）
```bash
# Layer 1 实验
python lab/scripts/exp_l1_${model}/train.py --config lab/scripts/exp_l1_${model}/config.json --seed ${seed}
```

### Step 3: 层间决策
- 读取 Layer 1 结果，评估是否通过门槛
- 通过 → 生成 Layer 2 代码
- 不通过 → 触发回退，修改实验计划后重试

### Step 4: 汇总结果
将各层实验结果汇总，最终选出最优配置。

### Step 5: 回传结果
将 `lab/experiments/` 目录回传给 09-model-deliverables skill 生成最终报告。

---

*本计划由 05-experiment-planning skill v3.0 自动生成，采用分层递进策略。所有决策基于上游报告的具体发现。*
