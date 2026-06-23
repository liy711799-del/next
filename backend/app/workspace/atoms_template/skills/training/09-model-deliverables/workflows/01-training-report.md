# Workflow 01: 训练报告生成

## 1. 目标
基于后端执行 Phase 6（训练代码）和 Phase 7（评估代码）后的实验结果，生成完整的训练报告，记录从数据理解到模型交付的全路径。回答"我们做了什么、为什么这么做、结果如何"。

## 前置依赖

- `lab/experiments/exp_best/`（最优实验目录：含 metrics.json、模型权重、train.log）
- `lab/experiments/exp_best/eval/`（评估结果：test_metrics.json、不确定性分析）
- `lab/experiments/experiment_log.csv`（后端实验执行日志）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划）
- `products/reports/fe_report.md`（Phase 3 特征工程报告）
- `products/reports/model_selection_report.md`（Phase 4 模型选型报告）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）
- `products/reports/correlation_report.md`（Phase 2 相关性分析）
- `products/reports/baseline_report.md`（Phase 2 基线定义）

## 2. 详细步骤

### Step 1: 收集实验数据

1. 从 `experiment_log.csv` 中按验证集主指标排序找出最优实验（exp_best）
2. 读取 `lab/experiments/exp_best/metrics.json`，提取：验证集指标、训练耗时、early stopping 信息
3. 读取 `lab/experiments/exp_best/train.log`，提取：训练事件、epoch-by-epoch 指标（DL 模型）、early stopping 触发情况
4. 读取 `lab/experiments/exp_best/eval/test_metrics.json`，提取：测试集指标、基线对比
5. 读取 Phase 3-5 报告，提取 FE 策略选择理由、模型选型理由、实验计划决策

**数据收集检查表**：

| 数据源 | 文件 | 必填字段 | 是否齐全 |
|:---|:---|:---|:---|
| 最优实验指标 | exp_best/metrics.json | val_metrics, train_time_sec, model_name, fe_strategy | ☐ |
| 训练日志 | exp_best/train.log | epoch 记录/early stopping 事件 | ☐ |
| 测试评估 | exp_best/eval/test_metrics.json | test_metrics, baseline_comparison | ☐ |
| 实验计划 | experiment_plan.json | experiment_matrix, evaluation_metrics | ☐ |
| 特征工程 | fe_report.md | 策略卡片、FE 代码路径 | ☐ |
| 模型选型 | model_selection_report.md | 候选模型、选择理由 | ☐ |
| 数据画像 | data_profile_report.md | 样本数、特征数、切分比例 | ☐ |
| 基线定义 | baseline_report.md | 基线模型配置与性能 | ☐ |

### Step 2: 填充训练报告模板

使用 `templates/training_report.md.tpl`，逐项填充以下章节：

#### 2.1 基本信息

| 字段 | 值 | 说明 |
|:---|:---|:---|
| 项目 | ${project_name} | 用户指定的项目名 |
| 任务类型 | ${task_type} | 二分类/多分类/回归/时序/聚类等 |
| 目标列 | ${target_column} | Y 列名 |
| 随机种子 | ${seed} | 全局随机种子（来自 data_split_plan.md） |
| 创建时间 | ${created_at} | ISO 8601 时间戳 |
| 最优实验 | ${best_exp_id} | exp_l{LAYER}_{FE}_{MODEL} 标识 |

#### 2.2 数据概况

从 `data_profile_report.md` 提取：
- 总样本数、原始特征数、最终特征数（FE 后）
- train/val/test 拆分数量和比例
- 数据 SHA256（与 experiment_plan.json 比对确认一致）
- 缺失率概览、数据类型分布、数据模态

#### 2.3 预处理摘要

从 Phase 1-2 报告提取：
- 数据切分策略（StratifiedSplit/时间序切分）
- 质量闸门结果（High/Med/Low 缺陷处理情况）
- 泄漏检测结果（如有泄漏特征，已排除）
- 基线模型性能（DummyRegressor/DummyClassifier 等）

#### 2.4 模型配置

从 Phase 4（模型选型）和 Phase 5（实验计划）报告提取：
- 候选模型列表（3-6 个）及各自选择/排除理由
- 最终选中模型的原因（数据规模/信号特性/约束条件）
- FE 策略选择（e1/e2/e3... 中选哪个作为最优实验的 FE）
- 最终超参数（JSON 格式，完整无遗漏，来自 exp_best/config.json）
- 训练配置表（优化器、学习率、batch size、epochs、early stopping、损失函数）

#### 2.5 训练过程

从 `exp_best/train.log` 提取：
- 关键训练事件表：

| Epoch | 事件 | Train Loss | Val Loss | 说明 |
|:---|:---|:---|:---|:---|
| ${e1} | ${event1} | ${tl1} | ${vl1} | ${desc1} |

**质量自检**（Bad vs Good 对比）：
- **Bad**: "训练了 XGBoost，R²=0.82"
- **Good**: "XGBoost (exp_e2_xgboost): 100 轮训练，early stopping at epoch 73 (val_loss 未改善 15 轮), 最佳 val_R²=0.82, train_R²=0.87 (gap=0.05，轻微过拟合)"

#### 2.6 验证集表现

从 exp_best/metrics.json 提取：
- 验证集多指标对比表
- 与基线对比表（相对改善百分比，来自 baseline_comparison）

#### 2.7 实验路径回顾

从 Phase 1→7 完整链路提取每阶段的关键决策和发现：
- Phase 1（数据理解）：数据画像结论、质量闸门结果、切分策略
- Phase 2（深层分析）：相关性发现、泄漏检测、可学性评分、基线性能
- Phase 3（特征工程）：FE 策略数（e1~eN）、各策略差异、最终选择的 FE 策略及理由
- Phase 4（模型选型）：候选模型列表（3-6 个）、各模型选择/排除理由、最终选中模型
- Phase 5（实验计划）：实验矩阵规模（FE×模型）、剪枝决策（如有）、优先级排序
- Phase 6（训练执行）：各实验训练结果、最优实验的 train/val 指标
- Phase 7（评估执行）：最优实验的测试集指标、SHAP 发现、不确定性分析

**格式要求**：每阶段用 2-3 句话总结关键发现和决策理由，必须引用具体数值。

#### 2.8 关键发现

列出 Top-3 发现，每条必须是数值驱动的具体结论：
- 示例："RobustScaler 比 StandardScaler 提升 RMSE 3.2%（数据含离群值）"
- 示例："交互特征带来 5.1% 的 R² 提升，是最大的单一改善来源"
- 示例："线性模型表现接近 XGBoost（gap < 2%），说明信号以线性为主"
- 示例："SHAP 分析显示 Top-3 特征贡献了 67% 的预测力"

#### 2.9 风险与限制

诚实列出模型的已知风险和局限性：
- 数据覆盖范围（如"训练数据仅覆盖夏季，冬季表现未知"）
- 外推能力（如"超出训练范围的特征值可能导致预测失真"）
- 特定场景表现（如"对稀有类别的预测置信度低"）
- 评估不确定性（如"Bootstrap 95% CI 宽度为 0.02，说明指标估计存在不确定性"）

#### 2.10 复现信息

- 复现命令（可直接复制运行）
- 代码 SHA256（最优实验代码包中 4 个 .py 文件）
- 数据 SHA256
- 随机种子
- 依赖版本（Python、关键库版本）

### Step 3: 质量自检

确认报告达到"Good"级别：
- 每个章节都有具体数值支持，非模糊描述
- 训练过程描述包含 early stopping、gap 分析等细节
- 实验路径回顾清晰展示了从 Phase 1→7 的完整链路
- 关键发现是数值驱动的 Top-3 结论

## 3. 产出物

| 产出物 | 路径 | 类型 |
|:---|:---|:---|
| 训练报告 | `products/reports/training_report.md` | products |

## 闸门确认 (Gate Check)
- [ ] `products/reports/training_report.md` 已生成，10 个章节完整（基本信息 / 数据概况 / 预处理摘要 / 模型配置 / 训练过程 / 验证集表现 / 实验路径回顾 / 关键发现 / 风险与限制 / 复现信息）
- [ ] 数据收集检查表 8 项全部齐全（exp_best/metrics.json / train.log / test_metrics.json / experiment_plan.json / fe_report.md / model_selection_report.md / data_profile_report.md / baseline_report.md）
- [ ] 质量达到 Good 级别：训练过程包含 early stopping 细节和 gap 分析，实验路径回顾覆盖 Phase 1-7 完整链路，关键发现为数值驱动的 Top-3 结论
- [ ] 每个章节有具体数值支持（非模糊描述），超参数完整无遗漏，复现命令可直接执行
- [ ] 可进入下一 Workflow
