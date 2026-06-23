# Workflow 01: 按层打包 + 提交执行 (Layer Package & Submit)

> 读取 experiment_plan.json 和 Phase 6/7 生成的代码，为当前层生成 workflow package（workflow.yaml + scripts/ 子树），执行提交前预检，调 TriggerWorkflow 提交到 LaunchPad。不执行实验，只生成 package 并提交。

## 前置依赖

- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含 experiment_strategy.layers）
- `lab/scripts/exp_*/train.py`（Phase 6 生成的训练脚本，当前层的所有实验）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的实验配置）
- `lab/scripts/exp_*/evaluate.py`（Phase 7 生成的评估脚本，当前层的所有实验）
- `workspace://input/train.csv` / `val.csv` / `test.csv`（数据文件已确认存在）

## 执行步骤

### Step 1: 读取实验计划，确定当前层

```python
import json

with open("products/experiments/experiment_plan.json", "r") as f:
    plan = json.load(f)

layers = plan["experiment_strategy"]["layers"]
# 当前层号（从 orchestrator 状态或用户指定）
current_layer_id = {N}  # 替换为实际层号
current_layer = next(l for l in layers if l["layer_id"] == current_layer_id)

print(f"当前层: {current_layer['name']}")
print(f"实验列表: {[e['experiment_id'] for e in current_layer['experiments']]}")
```

**确认**：当前层号、层名、实验列表与 experiment_plan.json 一致。

### Step 2: 生成 package 目录结构

```
layer_{N}_{name}/
├── workflow.yaml
└── scripts/
    ├── train_runner.py          # ← 从 templates/train_runner.py.tpl 填充
    ├── decision_gate.py         # ← 从 templates/decision_gate.py.tpl 填充
    ├── evaluate_runner.py       # ← 从 templates/evaluate_runner.py.tpl 填充
    ├── config/
    │   ├── experiments/
    │   │   ├── exp_e1_xgb.json  # ← 从 lab/scripts/exp_e1_xgb/config.json 复制
    │   │   ├── exp_e2_xgb.json
    │   │   └── ...
    │   └── gate_layer_{N}.json  # ← 从 templates/gate_config.json.tpl 填充
    └── shared/
        ├── train_scripts/
        │   └── exp_e1_xgb/
        │       └── train.py     # ← 从 lab/scripts/exp_e1_xgb/train.py 复制
        └── eval_scripts/
            └── exp_e1_xgb/
                └── evaluate.py  # ← 从 lab/scripts/exp_e1_xgb/evaluate.py 复制
```

**操作**：
1. 创建目录结构
2. 将 Phase 6 的 `train.py` 复制到 `scripts/shared/train_scripts/{exp_id}/train.py`
3. 将 Phase 6 的 `config.json` 复制到 `scripts/config/experiments/{exp_id}.json`
4. 将 Phase 7 的 `evaluate.py` 复制到 `scripts/shared/eval_scripts/{exp_id}/evaluate.py`

### Step 3: 生成 workflow.yaml

从 `templates/workflow_layer.yaml.tpl` 填充变量：

| 变量 | 来源 | 示例值 |
|---|---|---|
| `{LAYER_ID}` | current_layer["layer_id"] | `1` |
| `{LAYER_NAME_SNAKE}` | current_layer["name"] 转 snake_case | `signal_validation` |
| `{EXPERIMENT_LIST}` | 当前层实验列表 → `package://` URI 列表 | `- package://scripts/config/experiments/exp_e1_xgb.json`<br>`- package://scripts/config/experiments/exp_e2_xgb.json` |
| `{MAP_POD_NUM}` | min(实验数, 5) | `5` |
| `{NANO_CPUS}` | 基础设施规划或默认 | `8000000000` |
| `{MEM_LIMIT}` | 基础设施规划或默认 | `"16g"` |
| `{GPU}` | DL 模型需要 "1"，否则 "0" | `"1"` |
| `{RETRIES}` | 默认 | `2` |
| `{RETRY_DELAY}` | 默认 | `[30, 120]` |
| `{TRAIN_TIMEOUT}` | 默认 | `7200` |
| `{EVAL_TIMEOUT}` | 默认 | `3600` |
| `{PRIMARY_METRIC}` | current_layer["decision_gate"]["pass_criteria"]["primary_metric"] | `"r2"` |
| `{THRESHOLD}` | current_layer["decision_gate"]["pass_criteria"]["threshold"] | `0.1` |

**生成后确认**：
- [ ] workflow.yaml 顶层只有 name/version/tasks
- [ ] tasks 是 list
- [ ] version 加了引号
- [ ] 所有 script 带 scripts/ 前缀
- [ ] depends_on 完整
- [ ] map_over.values 全部用 package:// URI

### Step 4: 生成 decision gate 配置

从 `templates/gate_config.json.tpl` 填充，数据来源：

| 变量 | 来源 |
|---|---|
| `{LAYER_ID}` | current_layer["layer_id"] |
| `{LAYER_NAME}` | current_layer["name"] |
| `{PRIMARY_METRIC}` | current_layer["decision_gate"]["pass_criteria"]["primary_metric"] |
| `{THRESHOLD}` | current_layer["decision_gate"]["pass_criteria"]["threshold"] |
| `{CONDITION}` | current_layer["decision_gate"]["pass_criteria"]["condition"] |
| `{DESCRIPTION}` | current_layer["decision_gate"]["description"] |
| `{FALLBACK_ACTION}` | current_layer["decision_gate"]["fallback_action"]["action"] |
| `{MAX_RETRIES}` | current_layer["decision_gate"]["fallback_action"].get("max_retries", 2) |
| `{TARGET_LAYER}` | current_layer["decision_gate"]["fallback_action"].get("target_layer", 1) |

输出到 `scripts/config/gate_layer_{N}.json`。

### Step 5: 填充 runner 脚本

从 templates 复制 runner 脚本到 `scripts/` 目录：
- `templates/train_runner.py.tpl` → `scripts/train_runner.py`
- `templates/decision_gate.py.tpl` → `scripts/decision_gate.py`
- `templates/evaluate_runner.py.tpl` → `scripts/evaluate_runner.py`

> **注意**：runner 脚本是通用模板，不需要按实验填充变量。它们通过运行时读取 `inputs["experiment_config"]` 动态获取实验配置。

### Step 6: 提交前预检 3 步

按 `verifying.md §1` 执行：

**预检 1**：workspace 数据 + package 代码齐全性
```bash
ls -la /app/data/projects/<pid>/workspace/input/train.csv
ls -la /app/data/projects/<pid>/workspace/input/val.csv
ls -la /app/data/projects/<pid>/workspace/input/test.csv
# 确认非空

# 确认 package 内代码存在
find layer_{N}_{name}/scripts/ -type f | sort
```

**预检 2**：package 形状自检
- 对照 writing.md §1（schema 7 条）+ §4（script 契约）+ §5（打包白名单）逐条检查
- 重点：workflow.yaml schema、runner 脚本顶层零副作用、outputs API 属性访问

**预检 3**：核心 runner 脚本本地试跑
- 按 `verifying.md §1 预检 3` 的 mock 方法试跑 decision_gate.py
- 能跑通才能提交

**3 步全过 → 进入 Step 7。否则改代码不要提交。**

### Step 7: 提交到 LaunchPad

```
TriggerWorkflow(
    workflow_dir="layer_{N}_{name}",
    inputs={},
    wait=False
)
```

记录返回的 `job_id` 和 `prefect_url`。

**必须**：将 `prefect_url` 原样呈现给用户。若以 `http://localhost:` 开头，必须追加：
> 💡 如果你不是在 atoms-next 服务所在机器上访问，请把 localhost 替换为该机器的 IP / 域名。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| workflow.yaml | `layer_{N}_{name}/workflow.yaml` | lab |
| train_runner.py | `layer_{N}_{name}/scripts/train_runner.py` | lab |
| decision_gate.py | `layer_{N}_{name}/scripts/decision_gate.py` | lab |
| evaluate_runner.py | `layer_{N}_{name}/scripts/evaluate_runner.py` | lab |
| 实验配置（当前层） | `layer_{N}_{name}/scripts/config/experiments/*.json` | lab |
| 闸门配置 | `layer_{N}_{name}/scripts/config/gate_layer_{N}.json` | lab |
| Phase 6 训练脚本（副本） | `layer_{N}_{name}/scripts/shared/train_scripts/{exp_id}/train.py` | lab |
| Phase 7 评估脚本（副本） | `layer_{N}_{name}/scripts/shared/eval_scripts/{exp_id}/evaluate.py` | lab |
| 提交记录 | `lab/packaging/layer_{N}_submit_record.json` | lab |

## 闸门（Workflow 完成确认）

- [ ] 当前层实验列表与 experiment_plan.json 一致
- [ ] 所有实验的 train.py / config.json / evaluate.py 已复制到 package 内正确路径
- [ ] workflow.yaml 已生成，schema 7 条硬约束全部满足
- [ ] 3 个 runner 脚本已生成，契约合规（顶层零副作用、属性访问、扁平 return）
- [ ] decision gate 配置已生成，与 experiment_plan.json 一致
- [ ] 预检 3 步全通过
- [ ] TriggerWorkflow 已调用，返回 job_id + prefect_url
- [ ] prefect_url 已原样呈现给用户（含 localhost hint 如适用）
- [ ] **确认：未执行任何实验代码、未产出任何模型权重**
- [ ] 已核对 `checklists/packager_readiness.md` 全部项目
