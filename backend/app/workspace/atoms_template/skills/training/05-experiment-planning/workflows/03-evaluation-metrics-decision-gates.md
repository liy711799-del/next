# Workflow 03: 评估指标与层间决策闸门设计 (Evaluation Metrics & Decision Gates)

> 定义每层实验的评估指标体系、主指标/辅指标、基线对比方案，以及层间决策闸门（通过/回退条件）。

## 前置依赖

- `lab/planning/layered_strategy_draft.json`（Workflow 01-02 分层策略草稿 + 超参空间）
- `products/experiments/experiment_plan.md`（Workflow 01-02 分层策略摘要）
- `products/reports/baseline_report.md`（Phase 2 基线定义，含基线模型性能）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含通过门槛定义）
- `products/reports/data_split_plan.md`（Phase 1 切分方案，含任务类型）

## 执行步骤

### Step 1: 定义评估指标

根据任务类型定义主指标和辅指标：

| 任务类型 | 主指标 | 辅指标 | 说明 |
|---------|--------|--------|------|
| 时序回归 | R²（主）、RMSE、MAE、方向准确率 | sMAPE、MASE、分步 RMSE、物理 RMSE | R² 用于层间决策，方向准确率用于业务评估 |
| 表格回归 | R²（主）、RMSE、MAE | Adjusted R²、MAPE、MedAE | 同上 |
| 二分类 | AUC-ROC（主）、F1-macro | Accuracy、Precision、Recall、LogLoss、AUC-PR | AUC-ROC 用于层间决策；类别不平衡时关注 AUC-PR |
| 多分类 | Macro-F1（主）、Accuracy | Per-class Precision/Recall、Weighted F1、Cohen's Kappa | Macro-F1 关注少数类表现 |
| 聚类 | Silhouette（主）、Calinski-Harabasz | Davies-Bouldin、Inertia | Silhouette 用于层间决策 |
| 异常检测 | AUC-PR（主）、F1@top-k | ROC-AUC、Precision@K、Recall@K | PR-AUC 在正样本少时更可靠 |

**指标写入位置**：`experiment_plan.json` 的 `evaluation_metrics` 字段

```json
{
  "evaluation_metrics": {
    "task_type": "time_series_regression",
    "primary_metric": "r2",
    "secondary_metrics": ["rmse", "mae", "direction_accuracy", "smape", "mase", "stepwise_rmse", "physical_rmse"],
    "metric_definitions": {
      "r2": {"description": "R² 决定系数", "range": "(-∞, 1]", "best": 1, "baseline": 0.0},
      "rmse": {"description": "均方根误差（归一化空间）", "range": "[0, ∞)", "best": 0, "baseline": 0.029},
      "mae": {"description": "平均绝对误差（归一化空间）", "range": "[0, ∞)", "best": 0, "baseline": 0.018},
      "direction_accuracy": {"description": "涨跌方向正确率", "range": "[0, 1]", "best": 1, "baseline": 0.5},
      "smape": {"description": "对称 MAPE（百分比）", "range": "[0, 200]", "best": 0, "baseline": null},
      "physical_rmse": {"description": "物理单位 RMSE（m）", "range": "[0, ∞)", "best": 0, "baseline": null}
    },
    "baseline_metrics": {
      "dummy_last_value": {"rmse": 0.029, "mae": 0.018, "r2": 0.0}
    }
  }
}
```

### Step 2: 定义层间决策闸门（Decision Gates）

为每层定义明确的通过/回退条件：

#### 2.1 Layer 1 决策闸门

```json
{
  "decision_gates": [
    {
      "layer_id": 1,
      "layer_name": "信号可学性验证",
      "pass_criteria": {
        "primary_metric": "r2",
        "threshold": 0.1,
        "condition": "any_experiment_above",
        "description": "任意模型 R² > 0.1 则信号存在，进入第2层"
      },
      "fallback_action": {
        "trigger_condition": "all_experiments_below_threshold",
        "check_items": [
          "delta 目标定义是否合理（当前 T-A2 增量单点基准，可尝试切换 T-A3 窗口均值基准）",
          "数据划分是否有泄漏（检查 pattern_report 中的泄漏检测结果：是否有 |r| > 0.99 的特征）",
          "特征是否与目标时间对齐（检查时序数据的 lag 设置是否考虑了传输延迟）"
        ],
        "retry_options": [
          "切换目标形式为 T-A3（窗口均值基准）后重跑 Layer 1",
          "排除 pattern_report 标记的泄漏特征后重跑 Layer 1",
          "检查并修复 quality_report 中的 High 级缺陷后重跑 Layer 1"
        ],
        "fallback_to_layer": null,
        "terminate_condition": "2次重试后仍不通过 → 终止流水线，输出回退报告"
      }
    }
  ]
}
```

#### 2.2 Layer 2-4 决策闸门

格式同上，但门槛可以逐层收紧（按任务类型区分）：

**回归任务**：

| 层 | 通过门槛 | 回退动作 |
|----|---------|---------|
| Layer 1 | R² > 0.1（宽松） | 检查目标定义/泄漏/时间对齐 |
| Layer 2 | 最优配置 R² > 0.1 | 检查FE策略参数，回退到 Layer 1 重试 |
| Layer 3 | 最优配置 R² > 0.1 | 检查模型架构，回退到 Layer 2 重试 |
| Layer 4 | 最优配置 R² > 0.1 | 检查训练策略（损失/优化器/调度器），回退到 Layer 3 重试 |
| Layer 5 | 最优配置 R² > 0.1（或比 Layer 4 提升 > 0.02） | 无回退，直接输出最优配置 |

**分类任务**：

| 层 | 通过门槛 | 回退动作 |
|----|---------|---------|
| Layer 1 | AUC > 0.55（宽松） | 检查目标定义/泄漏/类别平衡 |
| Layer 2 | 最优配置 AUC > 0.55 | 检查FE策略参数，回退到 Layer 1 重试 |
| Layer 3 | 最优配置 AUC > 0.55 | 检查模型架构，回退到 Layer 2 重试 |
| Layer 4 | 最优配置 AUC > 0.55 | 检查训练策略（损失/优化器/调度器），回退到 Layer 3 重试 |
| Layer 5 | 最优配置 AUC > 0.55（或比 Layer 4 提升 > 0.02） | 无回退，直接输出最优配置 |

> **注意**：若可学性评分 < 40，门槛可酌情降低（回归 R² > 0.05 / 分类 AUC > 0.50），但需在决策记录中注明。

#### 2.3 子层决策规则

同一层内的子层也需要决策规则：

| 子层 | 决策规则 | 示例 |
|------|---------|------|
| 2a 降采样 | 差异 < 0.02（R²）则保留当前 | P-R2 vs P-R3 差距 0.01 → 保留 P-R3（更简单） |
| 2b 滤波 | 差异 < 0.02 则保留当前 | P-F1 vs P-F2 差距 0.005 → 保留 P-F1（不滤波） |
| 3a 特征选择 | 差异 < 0.02 则选更少特征 | F-S2 vs F-S3 差距 0.01 → 选 F-S2（9 特征，更简洁） |

### Step 3: 定义基线对比方案

从 `baseline_report.md` 提取基线模型性能，定义对比方案：

| 对比项 | 公式 | 适用指标 | 说明 |
|--------|------|---------|------|
| 相对提升 | `(current - baseline) / \|baseline\| × 100%` | R²/AUC/F1 等"越大越好" | 基线 ≠ 0 时使用 |
| 绝对提升 | `current - baseline` | R²/AUC 等 [0,1] 指标 | 基线 = 0 时使用（如 Dummy 的 R²=0） |
| 降低率 | `(baseline - current) / baseline × 100%` | RMSE/MAE 等"越小越好" | 正数表示改善 |

**对比结果写入位置**：每个实验的 `exp_id` 对应结果中需包含 `baseline_comparison` 字段。

### Step 4: 填写评估指标摘要

在 `experiment_plan.md` 中生成人类可读的摘要：

```markdown
## 评估指标

### 主指标：R²
- 定义：1 - SS_res/SS_tot，解释方差比例
- 范围：(-∞, 1]，最优值 = 1
- 基线（Dummy 最后值）：R² = 0.0

### 辅指标
| 指标 | 定义 | 基线值 |
|------|------|--------|
| RMSE | 均方根误差（归一化空间） | 0.029 |
| MAE | 平均绝对误差（归一化空间） | 0.018 |
| 方向准确率 | 涨跌方向正确率 | 0.5（随机） |

## 层间决策闸门

### Layer 1: 信号可学性验证
- 通过条件：任意模型 R² > 0.1
- 回退：检查目标定义 → 泄漏检测 → 时间对齐 → 2 次重试后终止

### Layer 2: 特征工程策略确定
- 通过条件：最优配置 R² > 0.1
- 子层决策：差异 < 0.02 保留当前
...
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 评估指标与决策闸门设计结果（中间产物） | 写入 `lab/planning/layered_strategy_draft.json` 的 `evaluation_metrics` 和 `decision_gates` 字段 | lab |
| 评估指标摘要（人类可读） | 写入 `products/experiments/experiment_plan.md` 的"评估指标"和"层间决策闸门"章节 | products |

## 闸门确认 (Gate Check)
- [ ] `lab/planning/layered_strategy_draft.json` 的 `evaluation_metrics` 和 `decision_gates` 字段已写入，`products/experiments/experiment_plan.md` 已写入评估指标和层间决策闸门章节
- [ ] 评估指标已按任务类型定义（主指标+辅指标），每个指标含 range/best/baseline 定义，基线性能已从 baseline_report.md 提取
- [ ] 每层（L1-L5）的决策闸门已定义：pass_criteria（含 primary_metric/threshold/condition）、fallback_action（含 check_items/retry_options/fallback_to_layer/terminate_condition）
- [ ] 子层决策规则已定义（差异<0.02 保留当前配置）
- [ ] 基线对比方案已定义（相对提升/绝对提升/降低率三种公式）
- [ ] 可学性评分 < 40 时已酌情降低门槛并记录
- [ ] 可进入下一 Workflow
