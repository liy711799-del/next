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
| 时序回归（时序数据 + 连续目标） | 信号验证 → FE策略 → 架构/窗口 → 损失/训练策略 → 超参精调（5 层） | data_split_plan.md + data_profile_report.md |
| 表格分类（非时序 + 离散目标） | 信号验证 → FE策略 → 架构 → 损失/训练策略 → 超参精调（5 层） | 同上 |
| 表格回归（非时序 + 连续目标） | 信号验证 → FE策略 → 架构 → 损失/训练策略 → 超参精调（5 层） | 同上 |
| 文本分类/回归 | 信号验证 → FE策略(嵌入) → 架构 → 损失/训练策略 → 超参精调（5 层） | 同上 |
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

### Step 2.0: 搜索空间收缩路径设计（强制）

**这是关键步骤**。在设计每层搜索空间之前，必须先规划完整的收缩路径。

#### 2.0.1 构建模型池并按任务筛选

**模型池定义**：`model_pool.full` 包含所有可用的 ML + DL 模型（约 30 个），按任务类型、数据规模、数据模态进行筛选。

**筛选规则**（必须逐项执行）：

1. **按任务类型过滤**：
   - 分类任务：排除回归类模型（`dummy_regressor`, `linear_regression`, `ridge`, `lasso` 等）
   - 回归任务：排除分类类模型（`dummy_classifier`, `logistic_regression`, `linear_svm`, `naive_bayes` 等）

2. **按数据规模过滤**：
   - N < 1K：排除全部 DL 模型，仅保留传统 ML
   - 1K-50K：仅保留轻量 DL（MLP/DNN），排除复杂 DL（LSTM/Transformer 等）
   - > 50K：全部 DL 模型可用

3. **按数据模态过滤**：
   - 时序任务：时序专用模型（LSTM/TCN/iTransformer/N-BEATS/TimeMixer）优先级提升
   - 表格任务：XGBoost/LightGBM/CatBoost/RF 优先级提升
   - 文本任务：Transformer/CNN 优先级提升

4. **从筛选后的池中选出 Layer 1 代表**：
   - 基线角色 1 个（Dummy/Linear）
   - 主力角色 1 个（XGBoost/RF/轻量 DL）
   - 探索角色 1 个（复杂 DL/前沿模型，若数据规模允许）

**输出**：`model_pool` 对象中的 `selection_rules` 必须完整填写上述 4 步的筛选结果。

#### 2.0.2 计算每层的搜索空间大小

每层必须计算 `size_metrics`：

| 字段 | 计算方法 | 示例（L1） | 示例（L2） |
|------|---------|-----------|-----------|
| `before_this_layer` | 进入本层前的变量组合总数 | 75 (3模型×5FE×5组默认超参) | 5 (1模型×5FE) |
| `after_this_layer` | 本层选出最优后，剩余搜索空间 | 5 (1模型×5FE) | 12 (1模型×1FE×4架构×3窗口) |
| `variables_changing` | `variables_this_layer` 的数量 | 2 | 1 |
| `variables_fixed` | `fixed_from_previous` 的数量 | 0 | 1 (model) |

#### 2.0.3 填写全局收缩路径

`narrowing_path` 数组中的 `space_description` **禁止写死具体模型名**（如 LSTM、XGBoost），必须使用占位符格式：
- `${L1_best_model}` 表示 Layer 1 实验结果中最优的模型
- `${L2_best_fe}` 表示 Layer 2 实验结果中最优的 FE 策略
- 必须在 `selection_note` 中说明该值来自哪一层的真实执行结果

`narrowing_path` 数组中每层必须填写：
- `space_description`：用占位符+具体数值描述（如"${L1_best_model}×所有FE(5)×默认超参"）
- `expected_experiments`：本层预计实验数
- `percentage_of_total`：占 Layer 1 总搜索空间的百分比
- `selection_note`：说明具体值来源（模型池筛选 或 真实执行结果）

#### 2.0.4 闸门检查

- [ ] `model_pool.full` 包含所有 ML + DL 模型
- [ ] `model_pool.selection_rules` 完整填写了 4 步筛选规则（任务类型/数据规模/数据模态/Layer1代表选择）
- [ ] 每层的 `size_metrics` 已填写，有具体数值
- [ ] `narrowing_path` 数组包含所有层，`space_description` 使用占位符（禁止写死具体模型名）
- [ ] 每层的 `narrowing_description` 使用占位符格式
- [ ] 确认记录已填写

### Step 2: 定义每层的搜索空间（search_space）

**这是关键步骤**。每层必须明确定义：当前层在搜什么、固定了什么、来自哪里。

#### 2.0 全量模型候选列表（已由 Step 2.0.1 的 model_pool 覆盖）

> **注意**：模型池定义和筛选规则已在 Step 2.0.1 中详细描述并写入 `model_pool` 对象。本小节保留作为快速参考。

根据 Phase 4 的候选模型和任务类型，生成全量模型候选列表（用于 Layer 1 的 `model_candidates`）：

**机器学习模型（表格数据）**:
- 基线：`dummy_classifier`, `dummy_regressor`, `linear_regression`, `logistic_regression`
- 线性：`ridge_regression`, `lasso_regression`, `elastic_net`, `linear_svm`, `sgd_classifier`
- 树/集成：`decision_tree`, `random_forest`, `extra_trees`, `gradient_boosting`, `adaboost`, `hist_gradient_boosting`
- 提升树：`xgboost`, `lightgbm`, `catboost`
- 距离：`knn`, `naive_bayes`
- 其他：`polynomial_regression`, `kernel_ridge`, `svm_rbf`

**深度学习模型（需要自定义架构）**:
- 全连接：`mlp`, `dnn`
- 循环：`lstm`, `gru`, `bilstm`, `bigru`
- 卷积：`tcn`, `cnn_1d`
- 注意力：`transformer`, `transformer_encoder`, `patch_tst`, `i_transformer`
- 时序专用：`n_beats`, `time_mixer`, `deep_ar`

**根据任务类型过滤**（筛选逻辑已由 `model_pool.selection_rules` 覆盖）：
- 分类任务：排除 `dummy_regressor`, `linear_regression`, `ridge`, `lasso`, `kernel_ridge`
- 回归任务：排除 `dummy_classifier`, `logistic_regression`, `linear_svm`, `sgd_classifier`, `naive_bayes`
- 小样本（N < 500）：仅保留基线 + 线性 + 简单树（5-8 个）
- 时序任务：额外包含 LSTM/TCN/iTransformer/TimeMixer/N-BEATS
- 文本任务：额外包含 TextCNN/BERT/Transformer

#### 2.1 每层的搜索空间定义（增强）

每层必须定义以下字段：

| 字段 | 说明 | Layer 1 示例 |
|---|---|---|
| `description` | 本层搜索空间的文字描述 | "全量模型 × 全量 FE 策略" |
| `variables_this_layer` | 当前层唯一改变的变量列表 | `["model", "fe_strategy"]` |
| `fixed_from_previous` | 从上一层继承的固定配置（含来源追溯） | `{}`（L1 无固定项） |
| `model_candidates` | 当前层涉及的模型候选列表 | 过滤后的全量列表 |
| `model_pool` | 完整模型池 + 筛选规则（见 Step 2.0.1） | 仅 Layer 1 填写 |
| `fe_candidates` | 当前层涉及的 FE 候选列表 | `["e1","e2","e3","e4","e5"]` |
| `hyperparam_mode` | 超参搜索模式 | `"default_only"`（L1-L4）/ `"search"`（L5） |
| `expected_experiment_count` | 预计实验数 | 30 |
| `reduction_from_previous` | 相比上一层的缩减描述 | `null`（L1）/ "缩小到单模型×全量FE"（L2） |
| `size_metrics` | 搜索空间大小量化（before/after/changing/fixed） | 见 Step 2.0.2 |
| `narrowing_description` | 收缩路径描述（使用占位符，禁止写死模型名） | 见 Step 2.0.3 |

**`fixed_from_previous` 的每个固定项必须包含**：
- `value`: 固定值（占位符如 `"${layer_1_best_model}"`）
- `source`: 来源路径（如 `"layer_1_result.best_experiment.model"`）
- `description`: 文字说明

### Step 3: 设计分层结构

根据选择的模板和定义的搜索空间，设计完整的分层结构。每层包含以下字段：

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

#### 2.2 Layer 2: 特征工程策略确定

**固定配置**：Layer 1 最优模型 + 默认目标/窗口/特征

**变量**：
- `fe_strategy`：从 Phase 3 产出的 FE 策略中搜索最优（e1~e5）
  每个 FE 策略是"预处理 + 编码/缩放 + 特征构造/选择"的整体打包方案，
  选择 FE 策略即同时选定了其内置的预处理配置。

**子层（可选，串行）**：
如果某个 FE 策略内部存在多种预处理或特征变体，可定义子层进行对比：
- 子层 2a：FE 策略对比（e1 vs e2 vs e3 vs e4 vs e5）
- 子层 2b（可选）：最优 FE 策略的预处理变体对比
  （如 e4 的 P-R2 vs P-R3 vs P-R4 变体）
- 子层 2c（可选）：最优 FE 策略的特征选择变体对比
  （如 e4 的 F-S1 vs F-S2 vs F-S3 变体）

**变量定义**：

| 子层 | 变量名 | 对比值 | 固定配置 | 决策规则 |
|------|--------|--------|---------|---------|
| 2a | fe_strategy | [e1, e2, e3, e4, e5] | Layer 1 最优模型 | 差异 < 0.02 保留当前 |
| 2b（可选） | preprocessing_variant | [当前 FE 的预处理变体] | 2a 最优 FE | 同上 |
| 2c（可选） | feature_selection_variant | [当前 FE 的特征变体] | 2a+2b 最优配置 | 同上 |

**通过门槛**：最优 FE 策略的验证集主指标 ≥ Layer 1 最优模型指标
（预期 FE 策略应带来提升；若全部低于 Layer 1，回退检查）

**回退**：不通过 → 检查 FE 策略是否与模型兼容 → 回退到 Layer 1 或终止

#### 2.3 Layer 3: 模型架构确定

**固定配置**：Layer 1 最优模型 + Layer 2 最优 FE 策略 + 默认目标/窗口

**变量**：
- `architecture`：网络架构对比（如 1层/32 vs 2层/64 vs 3层/64 vs 2层/128）
- `input_window`：输入窗口对比（如 20 vs 60 vs 120）
- `output_window`：输出窗口对比（如 5 vs 10 vs 30）

**子层（串行）**：
- 子层 3a：网络架构对比
- 子层 3b：输入/输出窗口组合对比

（非 DL 模型跳过本层，直接使用 L1 模型类别的默认配置，进入 L4）

**通过门槛**：最优架构+窗口组合 ≥ Layer 2 最优指标
**回退**：不通过 → 检查架构复杂度与数据规模是否匹配 → 回退 Layer 2 或终止

#### 2.4 Layer 4: 训练策略确定

**固定配置**：Layer 1 最优模型 + Layer 2 最优 FE 策略 + Layer 3 最优架构+窗口

**变量**：
- `loss_function`：损失函数对比（MSE vs MAE vs Huber vs 复合趋势 vs 复合方向）
- `optimizer`：优化器对比（Adam vs AdamW vs SGD_Momentum）
- `lr_scheduler`：学习率调度对比（Cosine vs StepReduce vs Plateau vs None）

**子层（串行）**：
- 子层 4a：损失函数对比
- 子层 4b：优化器对比（使用 4a 最优损失）
- 子层 4c：学习率调度对比（使用 4a+4b 最优配置）

（非 DL 模型仅搜索 loss_function，优化器和调度器使用默认值）

**通过门槛**：最优损失+训练策略 ≥ Layer 3 最优指标
**回退**：不通过 → 检查损失函数与任务类型是否匹配 → 回退 Layer 3 或终止

#### 2.5 Layer 5: 超参精调

**固定配置**：Layer 1-4 所有最优配置（model + fe_strategy + architecture + window + loss + optimizer + lr_scheduler）

**变量**：细粒度超参联合搜索（学习率、隐层维度、Dropout、Batch size、Weight decay 等），10-15 组 Random/Bayesian Search

**无回退**：本层为最终层，直接选出最优超参组合，输出最终唯一配置

### Step 4: 生成实验组列表

根据分层结构和搜索空间，为每层展开具体的实验组：

**exp_id 命名规范（强制，Phase 5/6/7/8 统一遵守）**：`exp_l{N}_{变量值缩写}`，每层根据当前层的变量组合生成：

| 层级 | 变量 | 命名规则 | 示例 |
|------|------|---------|------|
| L1 | model + fe_strategy | `exp_l1_{model简写}_{fe}` | `exp_l1_xgb_e1`, `exp_l1_mlp_e2` |
| L2 | fe_strategy | `exp_l2_{fe}` | `exp_l2_e1`, `exp_l2_e4` |
| L3 | architecture + window | `exp_l3_{arch简写}_{window简写}` | `exp_l3_2l64_w60_5` |
| L4 | loss + optimizer | `exp_l4_{loss}_{opt}` | `exp_l4_huber_adamw` |
| L5 | 超参搜索 | `exp_l5_trial_{N}` | `exp_l5_trial_07` |

具体实验列表：

| exp_id | layer_id | sub_layer_id | model | fe_strategy | 变量 | 角色 | 优先级 | 说明 |
|--------|----------|-------------|-------|-------------|------|------|--------|------|
| exp_l1_xgb_e1 | 1 | - | xgboost | e1 | model=xgb | main | P1 | 信号验证 |
| exp_l1_mlp_e1 | 1 | - | mlp | e1 | model=mlp | main | P1 | 信号验证 |
| exp_l1_linear_e1 | 1 | - | linear_regression | e1 | model=linear | baseline | P1 | 信号验证 |
| exp_l1_xgb_e2 | 1 | - | xgboost | e2 | model=xgb, fe=e2 | exploratory | P2 | 信号验证 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... |
| exp_l2_e1 | 2 | 2a | ${L1_best_model} | e1 | fe_strategy=e1 | - | P2 | FE策略对比 |
| exp_l2_e2 | 2 | 2a | ${L1_best_model} | e2 | fe_strategy=e2 | - | P2 | FE策略对比 |
| exp_l2_e3 | 2 | 2a | ${L1_best_model} | e3 | fe_strategy=e3 | - | P2 | FE策略对比 |
| exp_l2_e4 | 2 | 2a | ${L1_best_model} | e4 | fe_strategy=e4 | - | P2 | FE策略对比 |
| exp_l2_e5 | 2 | 2a | ${L1_best_model} | e5 | fe_strategy=e5 | - | P2 | FE策略对比 |
| exp_l3_2l64_w60_5 | 3 | 3a | ${L1_best_model} | ${L2_best_fe} | arch=2层/64 | - | P3 | 架构对比 |
| exp_l3_3l64_w60_5 | 3 | 3a | ${L1_best_model} | ${L2_best_fe} | arch=3层/64 | - | P3 | 架构对比 |
| exp_l3_2l64_w120_10 | 3 | 3b | ${L1_best_model} | ${L2_best_fe} | win=120→10 | - | P3 | 窗口对比 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... |
| exp_l4_huber_adamw | 4 | 4a | ${L1_best_model} | ${L2_best_fe} | loss=huber, opt=adamw | - | P4 | 损失对比 |
| exp_l4_mse_adam | 4 | 4a | ${L1_best_model} | ${L2_best_fe} | loss=mse, opt=adam | - | P4 | 损失对比 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... |
| exp_l5_trial_07 | 5 | - | ${L1_best_model} | ${L2_best_fe} | hyperparams=trial_07 | - | P5 | 超参精调 |

### Step 5: 填写分层策略摘要

在 `experiment_plan.md` 中生成人类可读的分层策略摘要（含搜索空间说明）：

```markdown
## 分层实验策略

### Layer 1: 信号可学性验证（3~15 个实验）
- 固定配置：FE=e1, 目标=T-A2, 窗口=60→30, 特征=12
- 变量：model ∈ [linear, mlp, xgboost] × fe_strategy ∈ [e1~e5]
- 通过条件：任意模型 R² > 0.1
- 回退：检查目标定义/泄漏/时间对齐

### Layer 2: 特征工程策略确定（5~15 个实验，可选子层）
- 固定配置：Layer 1 最优模型, 目标=T-A2, 窗口=60→30, 特征=12
- 子层 2a：fe_strategy ∈ [e1, e2, e3, e4, e5]
- 子层 2b（可选）：最优 FE 的预处理变体对比
- 子层 2c（可选）：最优 FE 的特征选择变体对比
- 通过条件：最优 FE 策略指标 ≥ Layer 1 最优指标
...
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 分层策略设计结果（中间产物） | `lab/planning/layered_strategy_draft.json` | lab |
| 分层策略摘要（人类可读） | 写入 `products/experiments/experiment_plan.md` 的"分层实验策略"章节 | products |

## 闸门确认 (Gate Check)
- [ ] `lab/planning/layered_strategy_draft.json` 已生成，`products/experiments/experiment_plan.md` 已写入分层策略章节
- [ ] 任务类型已从上游报告判定，分层模板已选择（含任务判定表全部 10 个字段已填写）
- [ ] 搜索空间收缩路径已设计：`model_pool.full` 包含所有 ML+DL 模型，`model_pool.selection_rules` 完成 4 步筛选（任务类型/数据规模/数据模态/Layer1代表），每层 `size_metrics` 有具体数值，`narrowing_path` 使用占位符（禁止写死模型名）
- [ ] 每层（L1-L5）的搜索空间已定义完整：`variables_this_layer`、`fixed_from_previous`（含 value/source/description）、`model_candidates`、`fe_candidates`、`hyperparam_mode`、`expected_experiment_count`、`size_metrics`、`narrowing_description`
- [ ] 每层含通过门槛和回退路径：L1 信号可学性验证（回归 R²>0.1 / 分类 AUC>0.55）、L2 FE 策略确定（≥L1 最优指标）、L3 架构确定（≥L2 最优指标）、L4 训练策略确定（≥L3 最优指标）、L5 超参精调（无回退，直接输出最优）
- [ ] exp_id 命名规范强制遵守（`exp_l{N}_{变量值缩写}`），实验组列表已按层展开
- [ ] 可进入下一 Workflow
