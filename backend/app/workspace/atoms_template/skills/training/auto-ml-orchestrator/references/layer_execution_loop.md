# 逐层执行循环 (Layer-by-Layer Execution Loop)

> 描述 Phase 5 实验计划生成后，Phase 6→7→8→决策→下一层 的完整执行循环。
> 每层独立执行，通过后固化最优配置，再进入下一层。
>
> **重要**：本文件中所有模型名均为占位符，具体模型由任务类型、数据规模、数据模态动态决定（参考 `@model-selection` 的决策矩阵和 `model_decision_matrix.md`）。

## 1. 状态机

当前状态 → 下一步动作 → 状态转换

```
初始化：
  读取 experiment_plan.json
  设置 current_layer = 1
  fixed_configs_snapshot = {}
  读取 data_profile_report.md（获取 data_modality、n_samples）
  读取 data_split_plan.md（获取 task_type）

┌─ Layer_N 循环开始 ────────────────────────────┐
│                                                │
│  阶段1 Phase 6: 生成当前层代码                  │
│    - 读取 current_layer 的实验列表               │
│    - 读取 fixed_configs_snapshot（获取上一层固化配置）│
│    - 生成 train.py + config.json（仅当前层）     │
│    - 代码包目录：exp_l{layer_id}_{FE_ID}_{MODEL_ID}/ │
│                                                │
│  阶段2 Phase 7: 生成当前层评估代码              │
│    - 生成 evaluate.py + shap_analysis.py        │
│    - 生成 uncertainty_analysis.py               │
│                                                │
│  阶段3 Phase 8: 打包→提交→执行→收集             │
│    - 打包为 LaunchPad workflow package           │
│    - 提交到训推引擎执行                          │
│    - 等待 Job 终态                              │
│    - 收集产物（metrics.json/模型权重/train.log）  │
│                                                │
│  阶段4 层间决策                                  │
│    - 读取所有实验的 metrics.json                 │
│    - 按验证集主指标排序，找出最优实验             │
│    - 与 decision_gate 通过门槛对比               │
│    ├─ pass → 提取最优配置 → 固化 → 进入 Layer_N+1│
│    ├─ fail_retry → 重试当前层（最多 2 次）       │
│    └─ terminate → 终止流水线，报告原因            │
│                                                │
│  阶段5 更新固定配置快照                           │
│    - 从 experiment_plan.json 读取当前层的          │
│      variables_this_layer（变量名列表）            │
│    - 从 decision_result.json 读取                  │
│      best_experiment.layer_variables（变量值）      │
│    - 对每个 var_name in variables_this_layer：      │
│        fixed[f"layer_{N}_result"]                 │
│          ["fixed_for_next_layer"][var_name]        │
│          = best_exp["layer_variables"][var_name]   │
│    - 将最优配置写入 fixed_configs_snapshot        │
│    - 供 Layer_N+1 的 fixed_from_previous 读取    │
│                                                │
│  阶段6 搜索空间收缩跟踪（新增）                    │
│    - 对比 experiment_plan.json narrowing_path    │
│      与当前层实际执行结果                         │
│    - 计算 skipped/failed experiment 差集          │
│    - 判定 deviation 等级并评估影响                 │
│    - 写入 lab/experiments/narrowing_tracking.json │
│    - 回填 experiment_plan.md 的"实际执行追踪"表格   │
│      （更新当前层行的实际数据、偏差状态、置信度）    │
└────────────────────────────────────────────────┘

current_layer += 1
若 current_layer <= total_layers，继续循环
否则 → 进入 Phase 9（交付产物）
```

## 2. 模型选择机制

### 2.1 模型不是固定的，由任务情况动态决定

Layer 1 的实验模型来自 **模型池筛选结果**（参考 `@experiment-planning` 的 `model_pool.selection_rules`），具体选择依据：

| 维度 | 筛选规则 | 来源 |
|------|---------|------|
| **任务类型** | 分类→分类模型池；回归→回归模型池；时序→时序模型池；文本→文本模型池 | `model_pool.selection_rules.by_task_type` |
| **数据规模** | N<1K→排除全部 DL；1K-50K→仅轻量 DL；>50K→全部 DL 可用 | `model_pool.selection_rules.by_data_scale` |
| **数据模态** | 时序→LSTM/TCN/iTransformer 优先级提升；表格→XGBoost/LGBM/RF 优先级提升 | `model_pool.selection_rules.by_modality` |
| **业务约束** | 可解释性要求高→排除 DL/复杂集成；延迟要求高→轻量模型优先 | `task_specific_configs.interpretability/latency` |

### 2.2 各任务类型下的典型模型选择示例

> **注意**：以下仅为示例，实际模型以筛选结果为准。

| 任务类型 | 数据规模 | Layer 1 典型代表（基线+主力+探索） | 来源 |
|---------|---------|----------------------------------|------|
| **分类** | N < 1K | LogisticRegression + XGBoost + RandomForest | 模型池筛选，排除 DL |
| **分类** | 1K-50K | LogisticRegression + XGBoost + MLP | 模型池筛选，轻量 DL 可用 |
| **分类** | > 50K | LogisticRegression + LightGBM + MLP | 模型池筛选，DL 充分发挥 |
| **回归** | N < 1K | Ridge + XGBoost + RandomForest | 模型池筛选，排除 DL |
| **回归** | 1K-50K | Ridge + XGBoost + MLP | 模型池筛选 |
| **时序** | N < 1K | ARIMA + XGBoost(lag) | 时序专用，排除 DL |
| **时序** | 1K-50K | XGBoost(lag) + LSTM + TCN | 时序专用，轻量 DL 可用 |
| **时序** | > 50K | XGBoost(lag) + LSTM + iTransformer | 时序专用，DL 充分发挥 |

### 2.3 Layer 2 起的模型固定

Layer 2 起的模型固定为 **Layer 1 实验结果中的最优模型**：

```
Layer 1 最优模型 = argmax_{exp ∈ Layer 1 experiments} (exp.validation_metrics.primary_metric)

fixed_configs_snapshot.layer_1_result.fixed_for_next_layer.model = "${Layer 1 最优模型}"
```

**该值来自真实执行结果，不是预设。** 例如：
- 若 Layer 1 中 XGBoost 验证集 R² 最高 → 固定 model = xgboost
- 若 Layer 1 中 LightGBM 验证集 R² 最高 → 固定 model = lightgbm
- 若 Layer 1 中 LSTM 验证集 R² 最高 → 固定 model = lstm

## 3. 固定配置传递机制

### 3.1 fixed_configs_snapshot 结构

每层执行完成后，将最优配置写入 `fixed_configs_snapshot`：

```json
{
  "fixed_configs_snapshot": {
    "layer_1_result": {
      "best_experiment_id": "exp_l1_${best_model_id}",
      "best_metric": { "name": "r2", "value": 0.35 },
      "fixed_for_next_layer": {
        "model": "${Layer 1 最优模型（来自真实执行结果）}"
      }
    },
    "layer_2_result": {
      "best_experiment_id": "exp_l2_${best_fe_id}",
      "best_metric": { "name": "r2", "value": 0.42 },
      "fixed_for_next_layer": {
        "model": "${Layer 1 最优模型}",
        "fe_strategy": "${Layer 2 最优 FE 策略（来自真实执行结果）}"
      }
    },
    "layer_3_result": {
      "best_experiment_id": "exp_l3_${best_arch_id}",
      "best_metric": { "name": "r2", "value": 0.48 },
      "fixed_for_next_layer": {
        "model": "${Layer 1 最优模型}",
        "fe_strategy": "${Layer 2 最优 FE 策略}",
        "architecture": "${Layer 3 最优架构（来自真实执行结果）}",
        "input_window": "${Layer 3 最优输入窗口}",
        "output_window": "${Layer 3 最优输出窗口}"
      }
    },
    "layer_4_result": {
      "best_experiment_id": "exp_l4_${best_loss_id}",
      "best_metric": { "name": "r2", "value": 0.51 },
      "fixed_for_next_layer": {
        "model": "${Layer 1 最优模型}",
        "fe_strategy": "${Layer 2 最优 FE 策略}",
        "architecture": "${Layer 3 最优架构}",
        "input_window": "${Layer 3 最优输入窗口}",
        "output_window": "${Layer 3 最优输出窗口}",
        "loss_function": "${Layer 4 最优损失函数（来自真实执行结果）}"
      }
    }
  }
}
```

### 3.2 传递规则

- 每层的 `fixed_from_previous` 必须读取 `fixed_configs_snapshot` 中对应层的结果
- 固定值是 **真实执行结果**，不是预设占位符
- `fixed_for_next_layer` 是 **累积的**（包含之前所有层的最优配置）
- Layer_N+1 的实验组读取 Layer_N 的 `fixed_for_next_layer` 作为自己的 `fixed_from_previous`

## 4. 层间决策执行流程

### 4.1 决策步骤

```
1. 读取 lab/experiments/exp_l{N}_*/metrics.json（当前层所有实验的指标）
2. 按验证集主指标排序，找出最优实验
3. 读取 experiment_plan.json 中该层的 decision_gate.pass_criteria
4. 对比最优实验的指标值与通过门槛
5. 产出 decision_result.json:
   {
     "layer_id": N,
     "status": "pass | fail_retry | terminate",
     "best_experiment_id": "exp_lN_${best_model_or_variable}",
     "best_metric_value": 0.35,
     "threshold": 0.1,
     "passed": true,
     "fixed_for_next_layer": {
       "model": "${Layer N 最优模型/变量（来自真实执行结果）}",
       "...": "${其他固定配置}"
     }
   }
```

### 4.2 状态转换表

| 当前状态 | 条件 | 下一状态 | 动作 |
|---------|------|---------|------|
| Layer_N 执行完成 | 最优实验 ≥ 通过门槛 | Layer_N+1 开始 | 固化最优配置，生成下一层代码 |
| Layer_N 执行完成 | 最优实验 < 通过门槛（首次） | Layer_N 重试 | 检查 decision_gate.check_items，修改后重跑 |
| Layer_N 执行完成 | 最优实验 < 通过门槛（2次后） | Layer_N-1 或 终止 | 回退到上一层或终止流水线 |
| Layer_N 执行完成 | 同类错误连续 ≥ 3 次 | 停手升级 | 停止盲改，贴日志给用户判断 |

### 4.3 通过门槛参考

| 任务类型 | Layer 1 通过门槛 | 来源 |
|---------|----------------|------|
| 回归 | 任意模型 R² > 0.1 | `@model-selection` 实验闸门 |
| 分类 | 任意模型 AUC > 0.55 | `@model-selection` 实验闸门 |
| 聚类 | Silhouette > 0.2 | `@model-selection` 实验闸门 |
| 时序回归 | R² > 0.1 + 方向准确率 > 0.5 | `layered_strategy_templates.md` |

## 5. 与现有 Skill 的对应关系

| 循环阶段 | 对应 Skill | 对应文件 |
|---------|-----------|---------|
| 阶段1 Phase 6 | @training-code-gen | `06-training-code-gen/SKILL.md` |
| 阶段2 Phase 7 | @evaluation-code-gen | `07-evaluation-code-gen/SKILL.md` |
| 阶段3 Phase 8 | @workflow-packager | `08-workflow-packager/SKILL.md` |
| 阶段4 层间决策 | @workflow-packager | `08-workflow-packager/workflows/03-decision-and-continue.md` |
| 阶段5 更新配置 | 本文件 | `layer_execution_loop.md` |
| 阶段6 收缩跟踪 | 本文件 | `layer_execution_loop.md` §7 + `narrowing_tracking.json.tpl` |
| 模型选择 | @model-selection | `04-model-selection/references/model_decision_matrix.md` |
| 模型池筛选 | @experiment-planning | `05-experiment-planning/templates/experiment_plan.json.tpl` 的 `model_pool` |

## 6. 约束规则

1. **逐层生成（强制）**：每次只生成当前层的代码，禁止一次性为所有层生成
2. **逐层打包（强制）**：每次只打包当前层的 package，禁止一次性打包所有层
3. **严格串行（强制）**：Phase 6→7→8 在同一层内必须严格按顺序执行
4. **决策前置（强制）**：Layer_N 的 decision_gate 必须通过后，才能开始 Layer_N+1
5. **真实值替换（强制）**：`fixed_configs_snapshot` 中的值必须来自真实执行结果，不是预设占位符
6. **模型动态选择（强制）**：Layer 1 的模型候选来自 `model_pool` 按任务类型/数据规模/数据模态筛选后的子集，不是固定列表。Layer 2 起的模型固定为 Layer 1 真实结果中的最优模型
7. **状态文件维护（强制）**：`lab/.orchestrator_state.json` 必须记录 `current_layer`、`fixed_configs_snapshot`、`retry_count`，支持断点续跑
8. **搜索空间收缩跟踪（条件强制：total_experiments > 50）**：每层执行完成后，必须对比计划（experiment_plan.json 的 narrowing_path + layers[N].experiments）与实际执行结果（metrics.json + execution_record.json + decision_result.json），计算偏差并写入 `lab/experiments/narrowing_tracking.json`。同时将实际数据回填到 `products/experiments/experiment_plan.md` 的"实际执行追踪"表格。禁止跳过此步骤。

## 7. 搜索空间收缩跟踪机制

> **适用条件**：本机制仅在 total_experiments > 50 时激活。对于小规模实验（≤ 50 个实验组合），搜索空间收缩追踪为可选步骤，可跳过以简化流程。

> 每层执行后自动对比"计划的搜索空间"与"实际执行的搜索空间"，记录偏差并评估对固化配置的影响。
> 所有实验 ID、固定配置字段名均来自 experiment_plan.json 动态读取，不预设任何固定值。

### 7.1 跟踪文件

- **路径**：`lab/experiments/narrowing_tracking.json`
- **模板**：`auto-ml-orchestrator/templates/narrowing_tracking.json.tpl`
- **更新方式**：每层执行后追加当前层数据到 `narrowing_tracking` 对象，更新 `global_summary`

### 7.2 对比逻辑

```
1. 读取计划值：
   plan = experiment_plan.json
   planned_experiments = plan.experiment_strategy.layers[N].experiments
   planned_ids = [exp.exp_id for exp in planned_experiments]
   expected_count = plan.experiment_strategy.layers[N].search_space.expected_experiment_count
   space_description = plan.narrowing_path[N-1].space_description

2. 读取实际值：
   executed_ids = 从 lab/experiments/exp_*/metrics.json 中提取所有实际存在的 exp_id
   decision = 从 lab/experiments/layer_{N}_decision.json 读取决策结果
   execution_record = 从 lab/packaging/layer_{N}_execution_record.json 读取执行记录

3. 计算差集：
   skipped_ids = set(planned_ids) - set(executed_ids)
   failed_ids = 从 execution_record 中提取失败实验 ID

4. 判定 deviation.status：
   - no_deviation：skipped_count == 0 且 failed_count == 0
   - partial_deviation：skipped_count > 0 或 failed_count > 0，但最优实验不在被跳过/失败的实验中
   - full_deviation：最优实验在被跳过的实验中，或 failed_count > 50% 的 planned experiments

5. 评估 impact_assessment：
   - 读取被跳过实验在 plan 中的 role（baseline/main/exploratory）
   - 如果跳过的是 exploratory → 影响低
   - 如果跳过的是 main → 影响中
   - 如果跳过的是 baseline → 影响高（无法建立可学性基线）
   - 综合文字描述写入 skipped_reason_summary

6. 判定 confidence_level：
   - high：所有已完成层都是 no_deviation
   - medium：有 partial_deviation 但不影响关键决策（跳过的非最优实验、非 baseline）
   - low：有 full_deviation 或 baseline 实验缺失

7. 写入 fixed_config_result：
   - 键名从 experiment_plan.json 的 layers[N].search_space.variables_this_layer 读取
   - 值从 decision_result.json.best_experiment.layer_variables 读取
   - 示例（占位符格式，不预设任何具体模型名/策略名/变量值）：
     Layer 1 → {"${var_1}": "${L1_best_var_1_value}", "${var_2}": "${L1_best_var_2_value}"}
     Layer N → {"${var_1}": "${LN_best_var_1_value}", ...}
   - 具体键名和值由真实执行结果决定

8. 回填 experiment_plan.md 的"实际执行追踪"表格：
   - 定位当前层（L{N}）在表格中的行
   - 更新"实际执行"、"跳过"、"失败"、"最优实验"、"主指标值"、"偏差状态"、"置信度"列
   - 更新底部的"整体置信度"行（基于所有已完成层的 deviation.status 综合评估）
   - 未执行的层保持"待执行"状态
```

### 7.3 偏差状态转换表

| 当前层状态 | 跳过/失败情况 | deviation.status | confidence_level | 动作 |
|-----------|-------------|-----------------|-----------------|------|
| 所有实验完成 | skipped=0, failed=0 | no_deviation | high | 正常进入下一层 |
| 部分实验跳过 | skipped>0，最优在被执行中 | partial_deviation | medium | 进入下一层，记录影响 |
| 部分实验失败 | failed>0，最优在被执行中 | partial_deviation | medium | 进入下一层，记录失败原因 |
| 最优实验被跳过 | 最优在 skipped_ids 中 | full_deviation | low | 告警，需用户确认是否继续 |
| 超过 50% 失败 | failed_count > 50% planned | full_deviation | low | 告警，建议回退或终止 |
| baseline 缺失 | baseline 角色实验全未执行 | partial_deviation | low | 记录无法建立基线 |

### 7.4 与现有文件的对应关系

| 数据源 | 提供内容 | 所在路径 |
|--------|---------|---------|
| experiment_plan.json | 计划实验列表、narrowing_path、search_space | `products/experiments/` |
| metrics.json | 实际执行的实验指标 | `lab/experiments/exp_*/` |
| decision_result.json | 最优实验 ID、指标值、决策状态 | `lab/experiments/layer_{N}_decision.json` |
| execution_record.json | 实际完成的实验数、Job 状态 | `lab/packaging/layer_{N}_execution_record.json` |
| narrowing_tracking.json | 计划 vs 实际对比结果（本机制产出） | `lab/experiments/` |

## 8. 回退与重试流程

> 当 Layer_N 的 decision_gate 返回 `fail_retry` 时，按以下流程处理。
> **retry_count 唯一来源**：`lab/.orchestrator_state.json`，不在其他地方重复记录。

### 8.1 重试触发条件

| 状态 | 条件 | 动作 |
|------|------|------|
| `fail_retry`（第 1 次） | 最优实验 < 通过门槛 | 分析原因 → **定向修复**（见 8.2）→ 重新验证 |
| `fail_retry`（第 2 次） | 第 1 次重试后仍不通过 | 分析原因 → **定向修复**（见 8.2）→ 重新验证 |
| `fail_retry`（第 3 次） | 第 2 次重试后仍不通过 | **终止流水线**（同类错误连续失败，不可继续盲试） |
| `terminate` | 任意层触发终止 | 进入 Phase 9，用已有结果生成交付物 |

### 8.2 重试执行步骤（定向修复，禁止整文件重写）

```
1. 读取失败原因，精确定位问题：
   - 从 decision_result.json 读取 failed_experiments 列表
   - 从 gate_config 读取 fallback_action.check_items（检查项）
   - 分类失败类型：
     a. 指标不达标（metrics below threshold）
     b. 代码执行错误（runtime error / exception）
     c. 资源不足（OOM / timeout）

2. 按失败类型选择修复策略（禁止一律重新生成整个文件）：

   ┌─────────────────────────────────────────────────────────────────┐
   │  失败类型          │ 修复策略               │ 禁止操作            │
   ├─────────────────────────────────────────────────────────────────┤
   │ a. 指标不达标      │ 修改 experiment_plan   │ 禁止重写代码文件    │
   │                    │ 中的超参/配置           │                    │
   ├─────────────────────────────────────────────────────────────────┤
   │ b. 代码执行错误    │ 定位具体错误行/函数     │ 禁止重写整个文件    │
   │   (bug)           │ → 用 Edit 工具          │ 禁止删除已有文件    │
   │                    │   定向修复该处          │                    │
   │                    │ → 只修改出错的函数/行   │                    │
   ├─────────────────────────────────────────────────────────────────┤
   │ c. 资源不足        │ 调整 batch_size/epochs │ 禁止重写代码文件    │
   │                    │ 修改 config.json 即可   │                    │
   └─────────────────────────────────────────────────────────────────┘

   关键原则：
   - **代码 bug → Edit 补丁**：找到出错的具体行/函数，用 Edit 工具修改该处，
     不重写整个文件。例如：函数参数错误 → 只修改该函数的参数行。
   - **配置问题 → 改 config**：修改 config.json 中的超参值，
     不重新生成 train.py。
   - **指标问题 → 改 experiment_plan**：修改实验计划的超参搜索范围，
     不重新生成代码文件。

3. 递增 retry_count（唯一来源：orchestrator 状态文件）：
   state["retry_count"] = state.get("retry_count", 0) + 1

4. 执行定向修复（不删除已有文件）：
   - 代码 bug：用 Edit 工具对 train.py / evaluate.py 的具体行做替换
   - 配置问题：用 Edit 工具修改 config.json 的具体字段
   - 指标问题：修改 experiment_plan.json 后只重新生成受影响的实验组

5. 重新验证（只验证修复的部分）：
   - 代码 bug 修复后：对修改的文件重新做语法检查 + 自包含检查
   - 配置修改后：重新运行受影响实验
   - 指标问题修改后：重新执行 Phase 8 打包提交

6. 重试后决策：
   - pass → 固化最优配置，进入 Layer_N+1，重置 retry_count=0
   - fail_retry → 回到步骤 1（最多 2 次重试）
   - terminate → 终止流水线
```

### 8.3 重试时不改变的项

- `fixed_configs_snapshot` 中 Layer_N 之前层的固化配置 **不变**
- `lab/.orchestrator_state.json` 中 `completed_phases`、`layers_completed` **不变**
- 之前已完成层的产物（metrics.json、模型权重等）**不删除**

---

## 9. 子层执行与汇聚机制

> Layer 2/3/4 内部有子层（如 2a→2b→2c 串行），本章节定义子层如何执行、结果如何汇聚为层结果。

### 9.1 子层的定义

子层是"同一层内的多个变量对比"，按影响大小排序，每子层选出最优后固定，再进入下一个子层。

示例（Layer 2）：
```
Layer 2: FE 策略确定
  子层 2a: fe_strategy 对比（e1 vs e2 vs e3 vs e4 vs e5） → 选出 e4
  子层 2b（可选）: 最优 FE 的预处理变体对比 → 选出 P-R3
  子层 2c（可选）: 最优 FE 的特征选择变体对比 → 选出 F-S2
  
  Layer 2 最终固化配置: {fe_strategy: "e4", preprocessing: "P-R3", feature_selection: "F-S2"}
```

### 9.2 子层的执行方式

**关键原则：子层串行 = 多次提交**

每个子层需要独立的 LaunchPad 提交，因为子层 N+1 的实验配置依赖子层 N 的最优结果：

```
子层 2a:
  Phase 6 生成 2a 的实验代码（e1~e5，5 个实验）
  Phase 8 打包 → 提交 → 等待 → 收集 → decision_gate 选出 e4
  固化: sub_layer_2a_result = {fe_strategy: "e4"}

子层 2b（如果定义）:
  Phase 6 生成 2b 的实验代码（基于 e4 的预处理变体）
  Phase 8 打包 → 提交 → 等待 → 收集 → decision_gate 选出 P-R3
  固化: sub_layer_2b_result = {preprocessing: "P-R3"}

子层 2c（如果定义）:
  Phase 6 生成 2c 的实验代码（基于 e4+P-R3 的特征变体）
  Phase 8 打包 → 提交 → 等待 → 收集 → decision_gate 选出 F-S2
  固化: sub_layer_2c_result = {feature_selection: "F-S2"}

Layer 2 最终固化:
  fixed_for_next_layer = {fe_strategy: "e4", preprocessing: "P-R3", feature_selection: "F-S2"}
```

### 9.3 子层结果汇聚为层结果

层结果 = 所有子层结果的**并集**：

```
layer_N_result.fixed_for_next_layer = merge(
    sub_layer_Na_result,
    sub_layer_Nb_result,
    sub_layer_Nc_result,
    ...
)
```

如果层内没有子层（如 Layer 1、Layer 5），则层结果 = 该层唯一决策的结果。

### 9.4 无子层的情况

Layer 1（信号可学性）和 Layer 5（超参精调）没有子层，只有一组实验，决策直接产出层结果：

```
Layer 1: 无子层 → 最优实验的 model 和 fe_strategy 直接固化
Layer 5: 无子层 → 最优超参组合直接输出最终配置
```

## 10. Workflow 顺序保障机制

> 每个 Skill 内部有多个 workflow，按依赖关系顺序执行。本章节定义编排器如何确保上一个 workflow 的产出物存在后，才进入下一个 workflow。

### 10.1 产出物确认规则

每个 workflow 末尾有"产出物"清单。编排器在进入下一个 workflow 之前，必须**逐个检查上一个 workflow 的产出物是否已存在于预期路径**。如果任一产出物缺失，不得进入下一个 workflow。

| Skill | Workflow 链 | 产出物确认点 |
|-------|-----------|-------------|
| 03-feature-engineering | 01→02→03 | 01 产出 cleaning/encoding/construction 策略 → 02 产出 dim_reduction/selection 策略 → 03 产出 fe_e*.py + fe_report.md |
| 05-experiment-planning | 01→02→03→04→05 | 每个 workflow 产出 plan 章节后确认 |
| 06-training-code-gen | 01→02→03 | 01 产出 train.py → 02 产出 config.json → 03 产出 experiment_runner.py |
| 07-evaluation-code-gen | 01→02→03 | 01 产出 evaluate.py → 02 产出 shap_analysis.py → 03 产出 uncertainty_analysis.py |
| 08-workflow-packager | 01→02→03 | 01 产出 package → 02 产出 metrics.json → 03 产出 decision_result.json |

### 10.2 检查方法

```
进入 Workflow N+1 前:
  读取 Workflow N 的"产出物"清单（每个 workflow 文件末尾的产出物表）
  逐个确认产出物文件是否存在于预期路径
  如果全部存在 → 进入 Workflow N+1
  如果有缺失 → 报错："Workflow N 的产出物不完整，缺失: [文件列表]，请重新执行 Workflow N"
```

### 10.3 Phase 6→7→8 之间的产出物确认（关键路径）

Phase 6 到 Phase 7 之间：
```
确认 Phase 6 产出物:
  - lab/scripts/exp_l{N}_*/train.py（每个实验的训练脚本）
  - lab/scripts/exp_l{N}_*/config.json（每个实验的配置文件）
  如果全部存在 → 进入 Phase 7
  如果有缺失 → 不进入 Phase 7
```

Phase 7 到 Phase 8 之间：
```
确认 Phase 7 产出物:
  - lab/scripts/exp_l{N}_*/evaluate.py（每个实验的评估脚本）
  - lab/scripts/exp_l{N}_*/shap_analysis.py（每个实验的 SHAP 分析脚本）
  - lab/scripts/exp_l{N}_*/uncertainty_analysis.py（每个实验的不确定性分析脚本）
  如果全部存在 → 进入 Phase 8
  如果有缺失 → 不进入 Phase 8
```

### 10.4 与现有文件的对应关系

| 确认步骤 | 在哪个文件中执行 | 对应产出物清单 |
|---------|----------------|---------------|
| Phase 6 产出物确认 | `workflows/02-phase5-6-7-sequential.md` Step 2b 末尾 | `06-training-code-gen/workflows/01` 和 `02` 的产出物表 |
| Phase 7 产出物确认 | `workflows/02-phase5-6-7-sequential.md` Step 2c 末尾 | `07-evaluation-code-gen/workflows/01~03` 的产出物表 |
| Phase 8 产物确认 | `workflows/02-phase5-6-7-sequential.md` Step 2d 末尾 | `08-workflow-packager/workflows/01~03` 的产出物表 |
