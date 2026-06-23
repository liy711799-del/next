# Workflow 02: 测试报告生成

## 1. 目标
基于后端执行 Phase 7 评估代码后的测试结果，生成包含三列对比和泛化能力评估的测试报告。回答"模型在未见过的数据上表现如何，是否足以部署"。

## 前置依赖

- `products/reports/training_report.md`（Workflow 01 训练报告）
- `lab/experiments/exp_best/eval/test_metrics.json`（Phase 7 评估代码执行产出）
- `lab/experiments/exp_best/eval/figures/`（Phase 7 评估代码执行产出的可视化图）
- `lab/experiments/exp_best/eval/uncertainty_results.json`（Phase 7 不确定性分析产出）
- `lab/experiments/exp_best/baseline_metrics.json`（基线评估产出）
- `lab/experiments/exp_best/`（最优实验目录：含 metrics.json、模型权重、train.log）

## 2. 详细步骤

### Step 1: 读取测试集评估结果

从后端执行 Phase 7 产出的文件中读取：
1. 读取 `lab/experiments/exp_best/eval/test_metrics.json`，提取：测试集指标、基线对比
2. 读取 `lab/experiments/exp_best/metrics.json`，提取：验证集指标、训练集指标
3. 读取 `lab/experiments/exp_best/eval/uncertainty_results.json`，提取：Bootstrap CI、校准指标、高不确定性样本
4. 读取 `lab/experiments/exp_best/eval/baseline_metrics.json`（如有），提取：基线模型在测试集上的性能

**测试集质量检查**（评估前由 Phase 7 evaluate.py 执行）：

| 检查项 | 要求 | 验证结果 |
|:---|:---|:---|
| 样本量 | 测试集样本数 ≥ 总样本的 10% | 从 test_metrics.json 读取 |
| 缺失值 | 测试集缺失值比例与训练集接近（差异 < 5%） | 从 test_metrics.json 读取 |
| 特征范围 | 测试集特征值在训练集范围内（或标注超范围比例） | 从 test_metrics.json 读取 |
| 分布一致性 | 测试集目标分布与训练集接近（KS 检验 p > 0.05） | 从 test_metrics.json 读取 |
| 特征管道 | feature_pipeline.pkl 可正常加载并 transform | Phase 7 evaluate.py 启动时验证 |

### Step 2: 填充测试报告模板

使用 `templates/test_report.md.tpl`，逐项填充以下章节：

#### 2.1 测试数据描述

| 字段 | 值 | 说明 |
|:---|:---|:---|
| 测试集样本数 | ${n_test} | 占总样本 ${pct}% |
| 特征数 | ${n_features} | 与训练集一致（FE 后） |
| 数据来源 | ${source} | 时间范围/采样方式 |
| 时间范围 | ${time_range} | 测试数据覆盖的时间段 |

#### 2.2 质量检查

逐项读取 Phase 7 evaluate.py 执行时的质量检查结果：
- 缺失值比例
- 离群值数量（与训练集对比）
- 分布与训练集一致性（KS 检验结果）
- 特征范围覆盖率

#### 2.3 三列对比表

核心章节——必须同时展示训练集、验证集、测试集三套指标：

| 指标 | 训练集 | 验证集 | 测试集 | Train-Test Gap | Val-Test Gap |
|:---|:---|:---|:---|:---|:---|
| RMSE | ${train_rmse} | ${val_rmse} | ${test_rmse} | ${gap_train_test} | ${gap_val_test} |
| MAE | ${train_mae} | ${val_mae} | ${test_mae} | ${gap_train_test} | ${gap_val_test} |
| R² | ${train_r2} | ${val_r2} | ${test_r2} | ${gap_train_test} | ${gap_val_test} |

**泛化能力判定标准**：
- Val-Test Gap < 0.05：泛化良好
- Val-Test Gap 0.05-0.10：泛化可接受
- Val-Test Gap > 0.10：可能过拟合或不稳定

#### 2.4 与基线对比

| 模型 | RMSE | MAE | R² | 相对提升 |
|:---|:---|:---|:---|:---|
| 基线 | ${base_rmse} | ${base_mae} | ${base_r2} | - |
| 当前 | ${test_rmse} | ${test_mae} | ${test_r2} | +${improvement}% |

基线对比数据从 `test_metrics.json` 的 `baseline_comparison` 字段读取。

#### 2.5 分步表现（时序专属）

仅时序任务填写：
- 各预测步长（Step 1, 2, ..., H）的 RMSE/MAE/方向准确率（从 test_metrics.json 的 stepwise_rmse 读取）
- 预测区间覆盖率（实际值落入区间的比例 vs 名义覆盖率，从 uncertainty_results.json 读取）

#### 2.6 可视化

嵌入以下图表（从 `lab/experiments/exp_best/eval/figures/` 引用）：
- 预测 vs 实际散点图（`pred_vs_actual.png`）
- 残差直方图 + QQ 图（`residual_hist.png`、`residual_qq.png`）
- 混淆矩阵 / ROC/PR 曲线（分类任务：`confusion_matrix.png`、`roc_curve.png`）
- 校准曲线（分类任务：`calibration_curve.png`）

#### 2.7 残差分析（回归专属）

| 统计量 | 值 | 判定 |
|:---|:---|:---|
| 残差均值 | ${mean} | 接近 0 = 无系统性偏差 |
| 残差标准差 | ${std} | 越小 = 预测越精确 |
| 残差偏度 | ${skew} | 接近 0 = 对称分布 |
| 残差峰度 | ${kurt} | 接近 3 = 接近正态 |
| 正态性检验 p-value | ${p} | p > 0.05 = 残差正态 |

#### 2.8 错误案例分析

Top-5 最大误差样本（从 test_metrics.json 或评估日志中读取）：

| 排名 | 样本 ID | 预测值 | 实际值 | 误差 | 可能原因 |
|:---|:---|:---|:---|:---|:---|
| 1 | ${id} | ${pred} | ${actual} | ${err} | ${reason} |

#### 2.9 置信区间（Bootstrap, n=1000）

从 Phase 7 uncertainty_analysis.py 产出的 `uncertainty_results.json` 读取：

| 指标 | 95% CI 下限 | 点估计 | 95% CI 上限 | CI 宽度 |
|:---|:---|:---|:---|:---|
| RMSE | ${rmse_lo} | ${rmse_pt} | ${rmse_hi} | ${rmse_w} |
| MAE | ${mae_lo} | ${mae_pt} | ${mae_hi} | ${mae_w} |
| R² | ${r2_lo} | ${r2_pt} | ${r2_hi} | ${r2_w} |

#### 2.10 可部署性评估

| 标准 | 阈值 | 结果 | 说明 |
|:---|:---|:---|:---|
| 测试集主指标 | ${metric_threshold} | 通过/不通过 | ${metric_note} |
| Val-Test Gap | < 0.05 | 通过/不通过 | ${gap_note} |
| 残差正态性 | p > 0.05 | 通过/不通过 | ${normal_note} |
| 无系统性偏差 | 残差均值 ≈ 0 | 通过/不通过 | ${bias_note} |
| 校准质量（分类） | ECE < 0.05 | 通过/不通过 | ${calibration_note} |

### Step 3: 质量自检

- **Bad**: "测试集 R²=0.79"
- **Good**: "Train R²=0.87 | Val R²=0.82 | Test R²=0.79 | Val-Test gap=0.03 (< 0.05 阈值，泛化良好)"
- 确保报告达到 Good 级别

## 3. 产出物

| 产出物 | 路径 | 类型 |
|:---|:---|:---|
| 测试报告 | `products/reports/test_report.md` | products |
| 测试预测结果 | `lab/experiments/exp_best/eval/test_predictions.csv` | lab |
| 所有测试集可视化图 | `lab/experiments/exp_best/eval/figures/test_*.png` | lab |

## 闸门（确认后进入下一 Workflow）

在进入 `workflows/03-model-card.md` 前，必须确认本 workflow 产出无误并追加"确认记录"（日期/确认人/结论/疑点与后续动作）。最少确认：

- **强制产出物是否齐全**：test_report.md 已生成且内容完整。
- 三列对比完整：Train / Val / Test 三套指标对比，Gap 已计算并判定泛化能力。
- 基线对比表已包含（相对提升百分比，从 test_metrics.json 读取）。
- 测试集质量检查已通过（缺失值/特征范围/分布一致性，从 Phase 7 产出读取）。
- 错误案例分析（Top-5 最大误差样本）已列出，含原因推测。
- Bootstrap 置信区间已从 uncertainty_results.json 读取并填入报告。
- 可部署性评估结论明确，各标准通过/不通过判定已记录。
- 质量自检达到"Good"级别：描述包含具体数值、Gap 分析、泛化判定。
