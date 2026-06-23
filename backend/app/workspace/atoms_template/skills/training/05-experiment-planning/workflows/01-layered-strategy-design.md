# Workflow 01: 分层策略设计 (Layered Strategy Design)

> 根据上游 Phase 3-4 的报告，设计分层递进的实验策略蓝图。每层定义层名、固定配置、变量、子层（串行）、实验组、通过门槛、回退路径。

## 前置依赖

- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 3-5 组 FE 策略、策略卡片）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含 3-6 个候选模型、基线定义、通过门槛）
- `products/reports/data_split_plan.md`（Phase 1 数据切分方案，含任务类型、切分比例、随机种子）
- `products/reports/baseline_report.md`（Phase 2 基线定义与可学性评分）
- `products/reports/correlation_report.md`（Phase 2 相关性分析）
- `products/reports/quality_report.md`（Phase 1 质量评估）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）
- `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏检测）
- `references/layered_strategy_templates.md`（任务适配模板参考）

## 执行步骤

### Step 1: 识别任务类型并选择分层模板

从上游报告中提取任务类型，选择对应的分层策略模板：

| 任务类型 | 分层模板 | 来源 |
|---------|---------|------|
| 时序回归（时序数据 + 连续目标） | 信号验证 → 预处理 → 特征 → 模型架构 → 超参精调（5 层） | data_split_plan.md + data_profile_report.md |
| 表格分类（非时序 + 离散目标） | 信号验证 → 预处理/编码 → 特征选择 → 模型架构 → 超参精调（5 层） | 同上 |
| 表格回归（非时序 + 连续目标） | 信号验证 → 预处理/缩放 → 特征构造 → 模型架构 → 超参精调（5 层） | 同上 |
| 文本分类/回归 | 信号验证 → 文本预处理 → 嵌入选择 → 模型架构 → 超参精调（5 层） | 同上 |
| 小样本（N < 500） | 信号验证 → CV 策略 → 简化模型集 → 超参精调（4 层，合并模型+超参） | data_profile_report.md |
| 聚类（无监督） | 簇结构验证 → 距离度量 → 簇数选择 → 算法对比 → 超参精调（5 层） | data_split_plan.md |
| 异常检测 | 信号验证 → 阈值策略 → 算法对比 → 超参精调（4 层） | baseline_report.md |

**任务类型判定依据**：
- 从 `data_split_plan.md` 读取 `task_type` 字段
- 从 `data_profile_report.md` 读取 `data_modality`（表格/时序/文本/图）
- 从 `baseline_report.md` 读取 `learnability_score`（0-100）
- 从 `data_profile_report.md` 读取 `n_samples`（判断是否小样本）

**填写任务判定表**：

| 字段 | 值 | 来源 |
|------|----|------|
| task_type | 时序回归 / 表格分类 / 表格回归 / ... | data_split_plan.md |
| data_modality | 表格 / 时序 / 文本 / 图 | data_profile_report.md |
| n_samples | ${N} | data_profile_report.md |
| n_raw_features | ${P_RAW} | data_profile_report.md |
| n_expected_features | [${P_MIN}, ${P_MAX}] | fe_report.md 策略卡片 |
| learnability_score | ${SCORE}/100 | baseline_report.md |
| is_small_sample | true/false（N < 500） | data_profile_report.md |
| is_imbalanced | true/false（最大类占比 > 80%） | data_profile_report.md |
| is_time_series | true/false（有时间列） | data_profile_report.md |
| selected_template | 时序回归 / 表格分类 / ... | Step 1 选择结果 |

### Step 2: 设计分层结构

根据选择的模板，设计完整的分层结构。每层包含以下字段：

```json
{
  "layer_id": 1,
  "name": "信号可学性验证",
  "description": "用最简单的模型验证信号是否存在，决定是否继续后续实验",
  "layer_type": "signal_validation",
  "fixed_configs": {},
  "sub_layers": [],
  "variables": [
    {
      "name": "model",
      "description": "候选模型对比（基线/主力/探索各选一个代表）",
      "values": ["linear_regression", "mlp", "xgboost"],
      "rationale": "用最简单模型快速验证信号，成本最低"
    }
  ],
  "experiments": [
    {
      "exp_id": "exp_l1_linear",
      "layer_id": 1,
      "model": "linear_regression",
      "fe_strategy": "e1",
      "role": "baseline",
      "config_overrides": {},
      "priority": "P1",
      "rationale": "线性回归成本最低，验证线性信号是否存在"
    }
  ],
  "decision_gate": {
    "pass_criteria": {
      "primary_metric": "r2",
      "threshold": 0.1,
      "condition": "any_experiment_above",
      "description": "任意模型 R² > 0.1 则信号存在，进入第2层"
    },
    "fallback_action": {
      "trigger_condition": "all_experiments_below_threshold",
      "check_items": [
        "delta 目标定义是否合理（当前为 T-A2 增量，可尝试切换 T-A3 窗口均值基准）",
        "数据划分是否有泄漏（检查 pattern_report 中的泄漏检测结果）",
        "特征是否与目标时间对齐（检查时序数据的 lag 设置）"
      ],
      "retry_options": [
        "切换目标形式为 T-A3（窗口均值基准）后重跑 Layer 1",
        "检查并修复 quality_report 中的 High 级缺陷后重跑 Layer 1"
      ],
      "fallback_to_layer": null
    }
  }
}
```

#### 2.1 Layer 1: 信号可学性验证

**固定配置**：使用默认配置（来自 Phase 3/4 报告）
- FE 策略：e1（最保守/最简单）
- 目标形式：Phase 3 推荐默认
- 输入/输出窗口：Phase 3 推荐默认
- 特征集：Phase 3 推荐默认

**变量**：
- `model`：从 Phase 4 候选模型中各选一个代表（基线 1 个 + 主力 1 个 + 探索 1 个）

**通过门槛**：
- 回归：任意模型 R² > 0.1
- 分类：任意模型 AUC > 0.55
- 聚类：Silhouette > 0.2

**回退**：全部不通过 → 检查目标定义/泄漏/时间对齐 → 重跑或终止

#### 2.2 Layer 2: 预处理配置确定

**固定配置**：Layer 1 最优模型 + 默认目标/窗口/特征

**子层（串行）**：
- 子层 2a：降采样方式对比（P-R2 vs P-R3 vs P-R4）
- 子层 2b：滤波方式对比（P-F1 vs P-F2 vs P-F5）
- 子层 2c：离群值处理对比（P-O1 vs P-O2 vs P-O6）

每个子层选出最优后固定，再进入下一子层。

**变量定义**：

| 子层 | 变量名 | 对比值 | 固定配置 | 决策规则 |
|------|--------|--------|---------|---------|
| 2a | resampling | [P-R2, P-R3, P-R4] | 默认滤波+离群处理 | 差异 < 0.02 保留当前 |
| 2b | filtering | [P-F1, P-F2, P-F5] | 2a 最优降采样 + 默认离群处理 | 同上 |
| 2c | outlier_handling | [P-O1, P-O2, P-O6] | 2a+2b 最优配置 | 同上 |

**通过门槛**：与 Layer 1 相同（R² > 0.1 / AUC > 0.55）

**回退**：不通过 → 检查数据质量 → 回退到 Layer 1 或终止

#### 2.3 Layer 3: 特征工程确定

**固定配置**：Layer 1 最优模型 + Layer 2 最优预处理 + 默认目标/窗口

**子层（串行）**：
- 子层 3a：特征选择对比（F-S1 vs F-S2 vs F-S3）
- 子层 3b：显式滞后对比（F-L1 vs F-L2 vs F-L3）（时序任务适用）
- 子层 3c：衍生特征对比（F-D1 vs F-D2 vs F-D3）（可选）

#### 2.4 Layer 4: 模型架构选型

**固定配置**：Layer 1 最优模型类别 + Layer 2 最优预处理 + Layer 3 最优特征 + 默认目标/窗口

**子层（串行）**：
- 子层 4a：模型架构对比（LSTM vs TCN vs iTransformer vs TimeMixer）
- 子层 4b：目标形式对比（T-A1 vs T-A2 vs T-A3）
- 子层 4c：损失函数对比（L1-MSE vs L4-复合趋势 vs L5-复合方向）
- 子层 4d：预测窗口对比（T-H1 vs T-H2 vs T-H4）

#### 2.5 Layer 5: 超参精调

**固定配置**：Layer 1-4 所有最优配置

**变量**：学习率、隐层维度、Dropout、Batch size（Random Search，10-15 组）

**无回退**：本层为最终层，直接选出最优配置

### Step 3: 生成实验组列表

根据分层结构，为每层展开具体的实验组：

| exp_id | layer_id | sub_layer_id | model | fe_strategy | 变量 | 角色 | 优先级 | 说明 |
|--------|----------|-------------|-------|-------------|------|------|--------|------|
| exp_l1_linear | 1 | - | linear_regression | e1 | model=linear | baseline | P1 | 信号验证 |
| exp_l1_mlp | 1 | - | mlp | e1 | model=mlp | main | P1 | 信号验证 |
| exp_l1_xgboost | 1 | - | xgboost | e1 | model=xgboost | main | P1 | 信号验证 |
| exp_l2_r2 | 2 | 2a | layer1_best_model | e1 | resampling=P-R2 | - | P2 | 降采样对比 |
| exp_l2_r3 | 2 | 2a | layer1_best_model | e1 | resampling=P-R3 | - | P2 | 降采样对比 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... |

### Step 4: 填写分层策略摘要

在 `experiment_plan.md` 中生成人类可读的分层策略摘要：

```markdown
## 分层实验策略

### Layer 1: 信号可学性验证（3 个实验）
- 固定配置：FE=e1, 目标=T-A2, 窗口=60→30, 特征=12
- 变量：model ∈ [linear, mlp, xgboost]
- 通过条件：任意模型 R² > 0.1
- 回退：检查目标定义/泄漏/时间对齐

### Layer 2: 预处理配置确定（7 个实验，3 个子层）
- 固定配置：Layer 1 最优模型, 目标=T-A2, 窗口=60→30, 特征=12
- 子层 2a：resampling ∈ [P-R2, P-R3, P-R4]
- 子层 2b：filtering ∈ [P-F1, P-F2, P-F5]（使用 2a 最优）
- 子层 2c：outlier ∈ [P-O1, P-O2, P-O6]（使用 2a+2b 最优）
- 通过条件：最优配置 R² > 0.1
...
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 分层策略设计结果（中间产物） | `lab/planning/layered_strategy_draft.json` | lab |
| 分层策略摘要（人类可读） | 写入 `products/experiments/experiment_plan.md` 的"分层实验策略"章节 | products |

## 闸门（确认后进入下一 Workflow）

进入 `workflows/02-hyperparameter-space.md` 前，必须确认：

- [ ] 任务类型已正确识别，选择了正确的分层模板
- [ ] 分层结构完整：每层有层名、描述、固定配置、变量定义、实验组、通过门槛、回退路径
- [ ] 子层按影响大小正确排序（如降采样 > 滤波 > 离群处理）
- [ ] 每个子层有明确的决策规则（如"差异 < 0.02 保留当前"）
- [ ] 通过门槛引用了 Phase 4 定义的阈值
- [ ] 回退路径明确到具体层和检查项
- [ ] 实验组列表完整（exp_id 不重复、变量值正确、角色标注正确、优先级正确）
- [ ] 分层策略摘要已写入 experiment_plan.md
- [ ] 每个决策引用了上游报告的具体发现
- [ ] 确认记录已填写
- [ ] 确认：未执行任何实验代码
