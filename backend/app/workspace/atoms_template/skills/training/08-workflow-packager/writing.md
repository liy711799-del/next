# Writing a Layer Workflow Package

> **何时读这个文件**：第一次编写 layer package 的 `workflow.yaml` 或 runner 脚本之前，或修改这些文件时。
> SKILL.md §4 列了硬底线 15 条，本文给完整规约 + 模板指针 + 适配指南。

---

## 1. workflow.yaml schema 硬约束

| # | 规则 | 反例（禁止） |
|---|---|---|
| 1 | 顶层只有 `name` / `version` / `tasks` 三段 | 顶层加 `description` / `inputs` / `outputs` / `nodes` / `steps` |
| 2 | `tasks` 是 list，每项 `- name: xxx` | `tasks: { train: {...}, gate: {...} }` dict 形式 |
| 3 | `version: '{N}.0.0'`（必须加引号，N 为层号） | `version: 1.0`（YAML float）/ `version: v1` |
| 4 | task 字段：`name` / `script` / `adapter?` / `depends_on?` / `inputs?` / `map_over?` / `outputs?` | task 内写不存在的字段（preflight extra=forbid 拒绝） |
| 5 | `script` 带 `scripts/` 前缀 | `script: train_runner.py` |
| 6 | 上游引用 `${tasks.X.outputs.Y}` | `${nodes.X...}` / `${steps.X...}` / `${inputs.X}` |
| 7 | 用 `${tasks.X...}` 就必须在 `depends_on` 列 X | 漏写 depends_on（框架不会从表达式推断） |

## 2. Layer Package 标准 DAG 结构

每层 package 固定包含 3 个 task，构成 `fan-out → reducer → fan-out` 模式：

```yaml
name: layer_{LAYER_ID}_{LAYER_NAME_SNAKE}
version: '{LAYER_ID}.0.0'
tasks:
  - name: train_experiments        # fan-out: 每个实验一个 shard
  - name: decision_gate            # reducer: 收集所有训练结果，做决策
  - name: evaluate_experiments     # fan-out: 仅对通过的实验做评估
```

### 2.1 train_experiments task（fan-out 训练）

```yaml
  - name: train_experiments
    script: scripts/train_runner.py
    adapter: docker
    container_config:
      image: atoms-train:latest
      nano_cpus: 8000000000
      mem_limit: "16g"
      gpu: "1"
    map_over:
      field: experiment_config
      values:
        - package://scripts/config/experiments/exp_l1_e1_xgb.json
        - package://scripts/config/experiments/exp_l1_e2_xgb.json
        # ... 当前层所有实验的 config URI
      map_pod_num: 5
    inputs:
      experiment_config: ${field}
      train_data: workspace://input/train.csv
      val_data: workspace://input/val.csv
      test_data: workspace://input/test.csv
    outputs:
      - metrics_json
      - model_checkpoint
      - feature_pipeline
      - train_log
```

**关键约束**：
- `map_over.values` 中的每个 URI 必须指向 `scripts/config/experiments/` 下的 `.json` 文件
- 每个 shard 的 `inputs.experiment_config` 会收到对应 JSON 文件解析后的文件路径
- `map_pod_num` 控制并行上限（默认 10），建议设为当前层实验数或 5（取较小值）
- `adapter: docker` 表示在容器内执行，需要 GPU 的训练实验用此路径

### 2.2 decision_gate task（reducer 决策）

```yaml
  - name: decision_gate
    script: scripts/decision_gate.py
    adapter: local
    depends_on:
      - train_experiments
    inputs:
      train_metrics_list: ${tasks.train_experiments.outputs.metrics_json}
      gate_config: package://scripts/config/gate_layer_{N}.json
    params:
      layer_id: {N}
    outputs:
      - decision_result
      - passed_experiments_list
```

**关键约束**：
- `${tasks.train_experiments.outputs.metrics_json}` 会被框架解析为 **list of file paths**（所有 shard 产出的 metrics.json）
- decision_gate 脚本必须用 `isinstance(metrics_list, list)` 判断输入类型
- `adapter: local` 表示在本地执行（无需 GPU，轻量计算）

### 2.3 evaluate_experiments task（fan-out 评估）

```yaml
  - name: evaluate_experiments
    script: scripts/evaluate_runner.py
    adapter: local
    depends_on:
      - decision_gate
    map_over: ${tasks.decision_gate.outputs.passed_experiments_list}
    map_pod_num: 5
    inputs:
      experiment_config: ${field}
      model_checkpoint: ${tasks.train_experiments.outputs.model_checkpoint}
      feature_pipeline: ${tasks.train_experiments.outputs.feature_pipeline}
      test_data: workspace://input/test.csv
    outputs:
      - test_metrics
      - shap_plots
      - uncertainty_report
      - evaluate_log
```

**关键约束**：
- `map_over` 直接引用 decision_gate 产出的 `passed_experiments_list.json`
- 框架自动解析 JSON list 并做 fan-out，每个 shard 拿到一个实验的配置
- `${tasks.train_experiments.outputs.model_checkpoint}` 与当前 shard 按 idx 对齐

## 3. inputs 四种合法写法（仅此四种）

| 场景 | 写法 | 示例 |
|---|---|---|
| 静态值 | 直接写值 | `layer_id: 1` |
| 单个上游产出 | `${tasks.X.outputs.Y}` | `metrics: ${tasks.train_experiments.outputs.metrics_json}` |
| package 内静态资源 | `package://` URI | `config: package://scripts/config/gate_layer_1.json` |
| workspace 外部文件 | `workspace://` URI | `train_data: workspace://input/train.csv` |

**关键约束**：`${...}` 必须是整个字符串值（不支持插值拼接，如 `"prefix-${tasks.X.outputs.Y}"`）。LaunchPad 递归解析 list / nested dict 内的 `${}`。

**`map_over` 场景**：fan-out / fan-in 时框架自动把分片输出收集成 list 注入 reducer task；reducer 脚本需要 `isinstance(v, list)` 判断。

**关键速查**：
- 变量名字段是 `field`（不是 4_MATRIX 的 `var`）
- 引用 shard 值用 `${field_name}`
- shard 隔离自动到 `outputs/{idx}/`（同级 `inputs/{idx}/` 放 pointer JSON），脚本无需处理
- `map_pod_num`（默认 10）控进程内 fan-out 上限；与 `concurrency.{tag, limit}`（跨工作流 GCL）正交

## 4. Runner 脚本契约（D⁺ 3-dict 契约）

### 4.1 签名固定

所有 runner 脚本（train_runner.py / decision_gate.py / evaluate_runner.py）入口固定：

```python
def run(inputs, params, outputs) -> dict:
    ...
```

3 个参数：
- **inputs**: `dict[str, Path-like]` —— 所有 yaml `inputs:` 块字段 resolve 后的**文件路径**
- **params**: `dict[str, Any]` —— 所有 yaml `params:` 块字段 resolve 后的**非文件值**
- **outputs**: `TaskOutputs` 对象 —— framework 注入的 helpers（仅属性访问）：
  - `outputs.output_dir: Path` —— framework 预创建的隔离目录
  - `outputs.write_json(name, obj, *, write_meta=True) -> Path`
  - `outputs.write_text(name, content, *, write_meta=True) -> Path`
  - `outputs.write_parquet(name, df, *, write_meta=True) -> Path`
  - `outputs.get_output_path(name) -> Path` —— 拿路径自己写（第三方库 `torch.save` / `cv2.imwrite` 等），自动 `mkdir parent`，不预创文件
  - 日志：`logging.getLogger(__name__)`（自动 forward 到 Prefect UI），不再有 `outputs.logger` / `outputs["logger"]`

所有 write_* 自动生成 `.{filename}.meta.json` 伴生元数据（含 produced_by / file_size / record_count）。

### 4.2 return 必须是扁平 dict

```python
return {
    "metrics_json": str(p1),      # ← key 名匹配 yaml outputs slot
    "model_checkpoint": str(p2),  # 同
    "train_log": str(p3),         # 同
}
```

- key 名必须匹配 yaml `outputs:` 中声明的 slot 名
- value 必须是文件路径（str 或 Path）
- 允许 return 多余 key（不在 yaml outputs 中的字段不暴露给下游，postflight 不 raise）

### 4.3 顶层零副作用

runner 脚本顶层只能：
- `import` / `from ... import`
- `def` / `async def` / `class`
- 常量赋值（RHS 是 Constant / list/tuple/dict of Constants）
- docstring

禁止：顶层 `print` / `for` / 函数调用 / 任何会执行的语句。preflight AST 校验。

### 4.4 禁止

- `def run(inputs, outputs)` 旧 2-arg 契约（缺 params 块）
- `outputs["write_json"]` / `outputs["logger"]` dict 访问（已删 → TypeError）
- `import launchpad.*`
- 硬编码输出路径

### 4.5 自包含铁律（实验代码强制）

**所有实验目录内的 .py 文件（train.py / evaluate.py / shap_analysis.py / uncertainty_analysis.py）必须能独立运行，不 import 实验目录之外的任何本地 .py 文件。**

> **重要澄清**：自包含的边界是**实验目录**（如 `scripts/shared/train_scripts/exp_l1_xgb_e1/`），不是单个文件。同一实验目录内的 `.py` 文件之间**允许互相 import**。如果需要拆分大文件，可以将共享逻辑提取到同目录的 `utils.py` / `fe_pipeline.py` 等文件中。

**禁止的写法**（跨实验目录引用）：

```python
# ❌ 禁止！跨目录 import 本地模块
from fe_e1 import fe_pipeline                    # 引用 lab/scripts/ 下的文件
from architecture_code_mlp import MLPModel       # 引用 lab/scripts/ 下的文件
from baseline_eval import compute_baseline       # 引用 lab/scripts/ 下的文件
import sys; sys.path.append("lab/scripts")       # 路径 hack
exec(open("lab/scripts/fe_e1.py").read())        # 动态执行外部文件

# ❌ 禁止！硬编码读取外部文件
with open("lab/scripts/architecture_code_mlp.py") as f: ...
with open("products/reports/fe_report.md") as f: ...
json.load(open("lab/reports/architecture_spec.json"))
```

**允许的写法**：

```python
# ✅ 允许！第三方库 import
from xgboost import XGBClassifier
from sklearn.dummy import DummyClassifier
import shap
import torch.nn as nn

# ✅ 允许！同目录 .py 文件互相 import
from fe_pipeline import apply_fe                 # 同目录内的 fe_pipeline.py
from utils import load_config, compute_metrics   # 同目录内的 utils.py

# ✅ 允许！读取同目录文件
config = json.load(open(os.path.join(os.path.dirname(__file__), "config.json")))
model = joblib.load(os.path.join(os.path.dirname(__file__), "best_model.pkl"))
```

**原理**：LaunchPad 打包只上传 `scripts/` 子树。运行时环境中 `lab/`、`products/` 等目录不可访问。任何引用这些目录的代码必然在运行时失败。但同一实验目录内的文件会被一起打包，因此同目录 import 是安全的。

**验证**：提交前必须执行 Step 5.5 的自包含扫描（3 步检查），全部通过才能提交。扫描只检查跨目录引用，同目录 import 不触发违规。

## 5. 目录骨架 + 打包白名单

```
layer_{N}_{name}/
├── workflow.yaml                        # 必须在根目录
└── scripts/                             # 整棵子树递归打包
    ├── train_runner.py                  # 训练 worker
    ├── decision_gate.py                 # 决策 reducer
    ├── evaluate_runner.py               # 评估 worker
    ├── config/
    │   ├── experiments/
    │   │   ├── exp_l1_e1_xgb.json          # 实验1 完整配置（来自 Phase 6 config.json）
    │   │   ├── exp_l1_e2_xgb.json          # 实验2 完整配置
    │   │   └── ...
    │   └── gate_layer_{N}.json          # 决策闸门配置（从 experiment_plan.json 提取）
    └── shared/
        ├── train_scripts/               # Phase 6 生成的 train.py（按实验分目录）
        │   └── exp_l1_e1_xgb/
        │       └── train.py
        └── eval_scripts/                # Phase 7 生成的 evaluate.py（按实验分目录）
            └── exp_l1_e1_xgb/
                └── evaluate.py
```

> **🚨 不要在 package 内放 test_data / sample 文件**：input 数据已在 workspace，用 `workspace://` 直接引用真实文件。

**Atoms-next 打包白名单**（见 `agent-tools/agent_tools/core/package_builder.py`）—— 只打包：
1. `workflow.yaml`
2. 每个 task 对应的 `scripts/{task}.py`（train_runner.py / decision_gate.py / evaluate_runner.py）
3. task 脚本所在目录及子目录的所有文件（递归 → config/ 和 shared/ 都会被带进去）
4. `scripts/reference/*`（如有）

**与 `scripts/` 平级的目录会被默默丢弃**（package 根目录下的 `test_data/`、`data/`、`fixtures/` 都不会上传）。要让文件被 LaunchPad 看到，**必须放在 `scripts/` 子树内**，用 `package://scripts/<相对路径>` 引用。

## 6. Phase 6/7 代码适配指南

Phase 6 生成的 `train.py` 和 Phase 7 生成的 `evaluate.py` **不需要修改**——train_runner.py 和 evaluate_runner.py 通过 `subprocess.run()` 调用它们，作为独立子进程执行。

### 6.1 适配方式：subprocess 隔离

```python
# train_runner.py 内部
result = subprocess.run(
    [sys.executable, str(train_script), "--config", str(config_path), "--output-dir", str(save_dir)],
    capture_output=True, text=True, timeout=7200
)
```

**为什么用 subprocess 而不是 import**：
1. Phase 6 生成的 train.py 有复杂的顶层 import（torch/tensorflow/xgboost），动态加载容易冲突
2. subprocess 天然隔离，一个实验崩了不影响其他 shard
3. 超时控制更可靠（`subprocess.run(timeout=7200)`）
4. stdout/stderr 独立捕获，便于诊断

### 6.2 数据路径覆盖

Phase 6 生成的 config.json 中的数据路径是原始值（如 `"input/raw/"`）。train_runner.py 在运行时覆盖为 LaunchPad resolve 后的真实路径：

```python
runtime_config = {**exp_config}
runtime_config["raw_data_dir"] = str(inputs["train_data"].parent)  # workspace:// 解析后的路径
runtime_config["train_file"] = inputs["train_data"].name
runtime_config["val_file"] = inputs["val_data"].name
runtime_config["test_file"] = inputs["test_data"].name
runtime_config["save_dir"] = str(save_dir)  # outputs.output_dir / exp_id
```

### 6.3 产物收集

训练完成后，train_runner.py 从 save_dir 收集产物并写入 LaunchPad outputs：

```python
# metrics.json → write_json（自动带 meta.json）
p_metrics = outputs.write_json("metrics.json", json.loads(metrics_path.read_text()))

# 模型文件 → 二进制直写到 outputs.output_dir
p_model = outputs.output_dir / exp_id / "model_checkpoint" / model_files[0].name
p_model.parent.mkdir(parents=True, exist_ok=True)
p_model.write_bytes(model_files[0].read_bytes())

# 训练日志 → write_text
p_log = outputs.write_text("train.log", log_file.read_text(encoding="utf-8"))
```

## 7. 行为修饰字段

```yaml
  - name: train_experiments
    script: scripts/train_runner.py
    retries: 2
    retry_delay_seconds: [30, 120]
    timeout_seconds: 7200
    adapter: docker
    ...
```

| 字段 | 用途 | 推荐值 |
|---|---|---|
| `retries: int` | 失败自动重试次数 | train: 2, evaluate: 1 |
| `retry_delay_seconds: int | list` | 重试间隔 | `[30, 120]`（指数退避） |
| `timeout_seconds: int` | 超时自动失败 | train: 7200 (2h), evaluate: 3600 (1h) |
| `concurrency: {tag, limit}` | 全局并发限制 | 一般不需要，GPU 受限场景可加 |

## 8. AI 容易踩的偏差

| # | 错误写法 | 正确写法 | 触发场景 |
|---|---|---|---|
| 1 | `nodes:` 作为顶层 | `tasks:` | 套用 Argo / Prefect 经验 |
| 2 | `${nodes.X.outputs.Y}` / `${steps.X...}` | `${tasks.X.outputs.Y}` | 同上 |
| 3 | `tasks: { train: {...}, gate: {...} }` dict 形式 | `tasks: - name: train_experiments` list 形式 | 类比 Compose / k8s |
| 4 | 顶层 `inputs:` / `description:` 段 | 顶层只允许 `name` / `version` / `tasks` | 想做 "global params" |
| 5 | `version: 1.0` 没加引号（YAML float） | `version: '1.0.0'` | semver 习惯但漏引号 |
| 6 | `outputs["write_json"]` / `outputs["logger"]` | `outputs.write_json()` / `logging.getLogger(__name__)` | 旧代码/LLM 生成 |
| 7 | `package://config/experiments/...`（不在 scripts/ 子树内） | `package://scripts/config/experiments/...` | 混淆 package root 和 scripts root |
| 8 | map_over.values 用 workspace:// | map_over.values 用 package:// | 实验配置是包内资源，不是 workspace 数据 |
| 9 | decision_gate 把 metrics_list 当单个文件 | `isinstance(metrics_list, list)` 判断 | reducer 收到 list 但按 dict/str 处理 |
| 10 | return 的 path value 不 str() | `str(path)` | `TypeError: expected str, got PosixPath` |
| 11 | runner 脚本顶层有执行语句 | 只有 import/def/class/常量 | preflight AST 校验拒绝 |
| 12 | 在 package 内造 test_data/ sample | **禁止**——用 workspace:// 引用真实数据 | 无效劳动 |

## 9. 模板代码 = `templates/` 目录

```
templates/
├── workflow_layer.yaml.tpl       # 按层打包的 workflow.yaml 模板（含 3 个 task）
├── train_runner.py.tpl           # 训练 worker 模板（subprocess 调用 Phase 6 train.py）
├── decision_gate.py.tpl          # 决策 reducer 模板（收集 metrics，判断 pass/fail）
├── evaluate_runner.py.tpl        # 评估 worker 模板（subprocess 调用 Phase 7 evaluate.py）
└── gate_config.json.tpl          # 决策闸门配置模板（从 experiment_plan.json 提取）
```

## 10. 边界：`workspace://` vs `package://`

| URI | 解析到 | 用途 |
|---|---|---|
| `workspace://X` | `<workspace_root>/X` | 用户数据（CSV、上传文件、跨 workflow 共享产物） |
| `package://X` | `<package_root>/X` | package 内置静态资源（实验配置 JSON、闸门配置、Phase 6/7 脚本），随 package 上传 |

**关键区分**：实验的 train.py / evaluate.py 代码放在 `scripts/shared/` 子树内，随 package 上传。实验的数据（train.csv/val.csv/test.csv）在 workspace，用 `workspace://` 引用。实验的配置（config.json）放在 `scripts/config/experiments/` 子树内，用 `package://` 引用。

## 11. preflight 错误（一次性全收）

注册 workflow_package 时，所有错误一次性 raise（不是首错 raise），方便一次改完。

常见错误：
- "YAML schema 校验失败" —— 字段名拼错 / 类型不对 / 未知字段（pydantic extra=forbid）
- "task 'X' depends_on 引用了不存在的 task 'Y'"
- "DAG 中存在环（cycle）"
- "task 'X' inputs 含表达式 ... 引用了不存在的 task 'Y'"
- "task 'X' inputs 含表达式 ...，但 task 'Y' 的 TypedDict 无字段 'Z'"（提示可用字段）
- "task 'X' script '...' 在 package zip 中不存在"
- "task 'X' artifacts.from '...' 不在 TypedDict 字段中"
- "脚本 'X.py' 顶层包含副作用代码（违反契约硬约束）"
- "task 'X' 脚本 run() 缺少 TypedDict return 注解"
- "task 'X' inputs 含未知引用命名空间 '...'"（如 `${task.X}` 漏 s）
- "map_over.values 中 package:// URI 指向的文件不在 package zip 中"
