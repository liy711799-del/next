# Workflow 03: 层间决策 + 继续下一层 (Decision & Continue)

> 读取 Workflow 02 收集的 decision_result.json，执行层间决策。通过 → 生成并提交下一层 package；重试 → 重新打包当前层；终止 → 汇总结果并进入 Phase 8（交付产物）。

## 前置依赖

- `lab/experiments/layer_{N}_decision.json`（Workflow 02 从 LaunchPad 产物回写的决策结果）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划，含所有层的定义）
- `lab/packaging/layer_{N}_execution_record.json`（Workflow 02 的执行记录）

## 执行步骤

### Step 1: 读取决策结果

```python
import json

with open("lab/experiments/layer_{N}_decision.json", "r") as f:
    decision = json.load(f)

status = decision["status"]
action = decision["action"]
passed_count = decision["passed_count"]
total_count = decision["total_experiments"]
best_exp = decision.get("best_experiment")

print(f"Layer {N} 决策结果:")
print(f"  状态: {status}")
print(f"  通过: {passed_count}/{total_count}")
print(f"  最优: {best_exp}")
print(f"  下一步: {action}")
```

### Step 2: 执行决策分支

#### 分支 A: proceed_to_next_layer（通过）

**Step 2A-1：确认下一层信息**

```python
with open("products/experiments/experiment_plan.json", "r") as f:
    plan = json.load(f)

layers = plan["experiment_strategy"]["layers"]
current_idx = next(i for i, l in enumerate(layers) if l["layer_id"] == {N})

if current_idx + 1 >= len(layers):
    print("✓ 所有层已完成！进入 Phase 8 交付产物。")
    next_layer = None
else:
    next_layer = layers[current_idx + 1]
    print(f"→ 下一层: Layer {next_layer['layer_id']} ({next_layer['name']})")
    print(f"  实验数: {len(next_layer['experiments'])}")
    print(f"  通过门槛: {next_layer['decision_gate']['pass_criteria']}")
    print(f"  固定配置: {next_layer['fixed_configs']}")
```

**Step 2A-2：记录上一层最优配置到下一层**

如果下一层有 `fixed_configs`，需要将上一层的最优实验配置写入：

```python
# 从 experiment_plan.json 读取下一层的 fixed_configs 定义
next_layer_fixed = next_layer.get("fixed_configs", {})

# 如果有 "layer_{N-1}_best_model" 等引用，需要替换为实际值
if "layer_{N-1}_best_model" in str(next_layer_fixed):
    best_exp_id = best_exp.get("experiment_id") if best_exp else None
    if best_exp_id:
        print(f"  将 {best_exp_id} 的最优配置固定到下一层")
        # 记录到 orchestrator 状态，供下一层打包时读取
```

**Step 2A-3：检查下一层代码是否已生成**

确认下一层实验的 train.py / config.json / evaluate.py 是否已由 Phase 6/7 生成：

```bash
# 假设下一层实验 ID 从 experiment_plan.json 读取
for exp_id in <next_layer_experiment_ids>; do
    if [ ! -f "lab/scripts/$exp_id/train.py" ]; then
        echo "✗ 下一层实验 $exp_id 的 train.py 未生成"
        echo "→ 需要先执行 Phase 6 训练代码生成"
        exit 1
    fi
    if [ ! -f "lab/scripts/$exp_id/evaluate.py" ]; then
        echo "✗ 下一层实验 $exp_id 的 evaluate.py 未生成"
        echo "→ 需要先执行 Phase 7 评估代码生成"
        exit 1
    fi
done
echo "✓ 下一层代码已就绪"
```

**Step 2A-4：进入下一层的打包提交流程**

如果代码已就绪 → 进入 **Workflow 01**（用下一层的层号）。
如果代码未就绪 → 报告用户，需要先跑 Phase 6/7 生成下一层代码。

#### 分支 B: retry_layer（不通过，重试当前层）

**Step 2B-1：读取重试次数**

```python
retry_info = action  # "retry_layer (attempt 2/2)" 等格式
# 或用 decision 中的 failed_experiments 分析

# 从 gate_config 读取当前重试次数
with open("layer_{N}_{name}/scripts/config/gate_layer_{N}.json", "r") as f:
    gate = json.load(f)

current_retry = gate["fallback_action"].get("current_retry", 0)
max_retries = gate["fallback_action"].get("max_retries", 2)

print(f"当前重试: {current_retry}/{max_retries}")
```

**Step 2B-2：分析失败原因**

```python
failed_exps = decision.get("failed_experiments", [])
print("失败实验列表:")
for exp in failed_exps:
    print(f"  - {exp['experiment_id']}: {decision['primary_metric']} = {exp.get(decision['primary_metric'], 'N/A')}")
    if exp.get("error"):
        print(f"    错误: {exp['error']}")
```

**Step 2B-3：决定回退策略**

- 如果失败是因为实验没跑完（timeout / 异常）→ 直接重试
- 如果失败是因为指标不达标（metric < threshold）→ 需要分析原因：
  - 数据问题 → 回到 Phase 1/2 重新分析
  - 模型不匹配 → 回到 Phase 4 重新选型
  - 超参不优 → 检查超参搜索空间是否合理

**Step 2B-4：更新 gate config 并重试**

```python
gate["fallback_action"]["current_retry"] = current_retry + 1
with open("layer_{N}_{name}/scripts/config/gate_layer_{N}.json", "w") as f:
    json.dump(gate, f, indent=2)
```

然后进入 **Workflow 01**（重新打包当前层并再次提交）。

#### 分支 C: terminate（终止流水线）

**Step 2C-1：汇总终止原因**

```python
print("=== 流水线终止 ===")
print(f"终止层: Layer {N}")
print(f"原因: {action}")
print(f"已完成层数: {decision.get('completed_layers', 0)}")

if decision.get("failed_experiments"):
    print("失败实验:")
    for exp in decision["failed_experiments"]:
        print(f"  - {exp['experiment_id']}: {decision['primary_metric']} = {exp.get(decision['primary_metric'], 'N/A')}")
```

**Step 2C-2：收集已有产物**

即使终止，也要把已完成的实验产物整理好：

```bash
# 已完成的层产物
ls lab/experiments/
# 已回写的 metrics / 模型 / 评估结果

# 生成阶段汇总报告
python3 -c "
import json, glob, os

results = []
for f in sorted(glob.glob('lab/packaging/layer_*_execution_record.json')):
    with open(f) as fh:
        rec = json.load(fh)
    results.append({
        'layer': rec['layer_id'],
        'status': rec['status'],
        'train_shards': rec.get('train_shards_completed', 0),
        'decision': rec.get('decision_status', '?'),
        'passed': len(rec.get('passed_experiments', [])),
    })

print(json.dumps(results, indent=2, ensure_ascii=False))
"
```

**Step 2C-3：进入 Phase 8 交付产物**

即使部分层未完成，已有结果仍应交付。将已有产物交给 Phase 8（09_deliverables）生成：
- 训练报告（基于已有实验）
- 测试报告（基于已有评估）
- 模型卡片（基于最优已完成实验）
- 局限性说明（说明未完成层及原因）

### Step 3: 更新 Orchestrator 状态

无论哪个分支，都要更新 orchestrator 状态文件：

```python
import json
from datetime import datetime

state_path = "lab/.orchestrator_state.json"

# 读取或初始化状态
if os.path.exists(state_path):
    with open(state_path) as f:
        state = json.load(f)
else:
    state = {"completed_phases": [], "current_phase": 8, "layers_completed": []}

# 更新
state["layers_completed"].append({N})
state["layer_{N}_decision"] = {
    "status": status,
    "action": action,
    "passed_experiments": decision.get("passed_experiments", []),
    "finished_at": datetime.now().isoformat(),
}

if status == "pass" and next_layer:
    state["current_layer"] = next_layer["layer_id"]
    state["next_action"] = "package_layer"
elif status == "terminate":
    state["next_action"] = "deliverables"
    state["current_phase"] = 9  # 进入 Phase 9 (09-model-deliverables)

with open(state_path, "w") as f:
    json.dump(state, f, indent=2, ensure_ascii=False)
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 更新后的 orchestrator 状态 | `lab/.orchestrator_state.json` | lab |
| 阶段汇总报告 | `lab/packaging/pipeline_summary.md` | lab |
| 下一层打包指令（如通过） | `lab/packaging/next_layer_instructions.json` | lab |

## 闸门确认 (Gate Check)
- [ ] `lab/experiments/layer_{N}_decision.json` 已读取，status/action/passed_count/best_experiment 已确认
- [ ] 分支 A (proceed)：下一层信息已确认（层号/实验数/通过门槛/固定配置），下一层代码就绪检查已通过（train.py + evaluate.py 存在），`lab/packaging/next_layer_instructions.json` 已生成
- [ ] 分支 B (retry)：重试次数未超 max_retries，失败原因已分析（未跑完/指标不达标/数据问题/模型不匹配/超参不优），gate config 已更新 current_retry，回退到 Workflow 01
- [ ] 分支 C (terminate)：终止原因已汇总，已完成层产物已收集，阶段汇总报告 `lab/packaging/pipeline_summary.md` 已生成
- [ ] `lab/.orchestrator_state.json` 已更新（current_layer / layers_completed / layer_{N}_decision / next_action）
- [ ] 可进入下一 Workflow
