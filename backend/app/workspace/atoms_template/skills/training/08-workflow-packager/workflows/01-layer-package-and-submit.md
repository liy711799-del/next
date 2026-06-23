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
                ├── evaluate.py      # ← 从 lab/scripts/exp_e1_xgb/evaluate.py 复制
                ├── shap_analysis.py # ← 从 lab/scripts/exp_e1_xgb/shap_analysis.py 复制
                └── uncertainty_analysis.py  # ← 从 lab/scripts/exp_e1_xgb/uncertainty_analysis.py 复制
```

**操作**：
1. 创建目录结构
2. 将 Phase 6 的 `train.py` 复制到 `scripts/shared/train_scripts/{exp_id}/train.py`
3. 将 Phase 6 的 `config.json` 复制到 `scripts/config/experiments/{exp_id}.json`
4. 将 Phase 7 的 `evaluate.py`、`shap_analysis.py`、`uncertainty_analysis.py` 复制到 `scripts/shared/eval_scripts/{exp_id}/`

> **⚠️ 打包白名单说明**：
> - **必须打包**：每个实验目录下的 train.py、config.json、evaluate.py、shap_analysis.py、uncertainty_analysis.py
> - **不打包**：`lab/scripts/baseline_eval.py`（全局共享文件，evaluate.py 不依赖它）
> - **不打包**：`lab/scripts/experiment_runner.py`（本地运行器，LaunchPad 使用 train_runner.py / evaluate_runner.py 代替）
> - 所有打包规则详见 `writing.md §5`（打包白名单）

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

### Step 5.5: 打包完整性 + 自包含验证（强制，3 步检查）

> 提交前必须执行以下 3 步验证，任何一步不通过 = 禁止提交。

**检查 1：实验完整性**（每个实验必须有完整的文件集）

```python
import json, os
from pathlib import Path

plan = json.load(open("products/experiments/experiment_plan.json"))
current_layer_experiments = plan["experiment_strategy"]["layers"][current_layer_id - 1]["experiments"]

REQUIRED_PER_EXPERIMENT = {
    "train.py": "scripts/shared/train_scripts/{exp_id}/train.py",
    "config.json": "scripts/config/experiments/{exp_id}.json",
    "evaluate.py": "scripts/shared/eval_scripts/{exp_id}/evaluate.py",
    "shap_analysis.py": "scripts/shared/eval_scripts/{exp_id}/shap_analysis.py",
    "uncertainty_analysis.py": "scripts/shared/eval_scripts/{exp_id}/uncertainty_analysis.py",
}

missing = []
for exp in current_layer_experiments:
    exp_id = exp["experiment_id"]
    for file_name, template_path in REQUIRED_PER_EXPERIMENT.items():
        actual_path = template_path.format(exp_id=exp_id)
        if not Path(actual_path).exists():
            missing.append(f"{exp_id}/{file_name} → {actual_path}")

if missing:
    print(f"❌ 缺失文件 ({len(missing)} 个):")
    for m in missing:
        print(f"  - {m}")
    raise RuntimeError(f"打包不完整: {len(missing)} 个文件缺失")
else:
    print(f"✅ 实验完整性检查通过: {len(current_layer_experiments)} 个实验 × {len(REQUIRED_PER_EXPERIMENT)} 个文件 = 全部存在")
```

**检查 2：自包含扫描**（禁止引用实验目录之外的路径，同目录 import 允许）

```python
import re

# 以下模式只检测跨目录引用。同目录内的 import（如 from utils import ...）不会触发违规。
FORBIDDEN_PATTERNS = [
    r'from\s+fe_e\d+\s+import',           # 禁止 import fe_eX（在其他目录）
    r'from\s+architecture_code_\w+\s+import', # 禁止 import architecture_code_xxx（在其他目录）
    r'from\s+baseline_eval\s+import',       # 禁止 import baseline_eval（在其他目录）
    r'from\s+experiment_runner\s+import',   # 禁止 import experiment_runner（在其他目录）
    r'sys\.path\.append.*lab/',            # 禁止路径 hack
    r'sys\.path\.append.*products/',       # 禁止路径 hack
    r'open\(["\']lab/',                    # 禁止读取 lab/ 下的外部文件
    r'open\(["\']products/',               # 禁止读取 products/ 下的外部文件
    r'exec\(open\(',                        # 禁止动态执行外部文件
]

errors = []
for py_file in Path("layer_{N}_{name}/scripts/").rglob("*.py"):
    content = py_file.read_text()
    for pattern in FORBIDDEN_PATTERNS:
        matches = re.findall(pattern, content)
        if matches:
            errors.append(f"{py_file}: 匹配到禁止模式 '{pattern}' → {matches}")

if errors:
    print(f"❌ 自包含检查失败 ({len(errors)} 个违规):")
    for e in errors:
        print(f"  - {e}")
    raise RuntimeError("自包含检查失败，请修复后重新打包")
else:
    print(f"✅ 自包含检查通过: 所有 .py 文件无外部引用")
```

**检查 3：config.json 无外部路径**

```python
for cfg_file in Path("scripts/config/experiments/").glob("*.json"):
    cfg = json.load(open(cfg_file))
    # 旧版字段已废弃
    if "architecture_file" in cfg:
        errors.append(f"{cfg_file}: 包含废弃字段 'architecture_file'，架构代码应已内嵌到 train.py")
    if "fe_pipeline_path" in cfg:
        errors.append(f"{cfg_file}: 包含废弃字段 'fe_pipeline_path'，FE pipeline 应已内嵌到 train.py")
    # 新字段应存在
    if cfg.get("dl_model", {}).get("is_dl") and not cfg.get("dl_model", {}).get("architecture_inlined"):
        errors.append(f"{cfg_file}: DL 模型但 architecture_inlined 不为 true")
    if not cfg.get("fe_inlined"):
        errors.append(f"{cfg_file}: 缺少 fe_inlined: true 字段")
```

**检查 4：目录结构对齐 + 实验 ID 一致性**

```python
import json, re
from pathlib import Path

plan = json.load(open("products/experiments/experiment_plan.json"))
current_layer_experiments = plan["experiment_strategy"]["layers"][current_layer_id - 1]["experiments"]

errors = []

for exp in current_layer_experiments:
    exp_id = exp["experiment_id"]

    # 4a. 实验 ID 命名规范检查
    if not re.match(r'^exp_l\d+_\w+_\w+$', exp_id):
        errors.append(f"实验 ID 格式不规范: {exp_id}（应为 exp_l{{N}}_{{model}}_{{fe}} 格式）")

    # 4b. train.py 和 config.json 的 experiment_id 一致
    train_script = Path(f"scripts/shared/train_scripts/{exp_id}/train.py")
    config_file = Path(f"scripts/config/experiments/{exp_id}.json")
    if config_file.exists():
        cfg = json.load(open(config_file))
        if cfg.get("experiment_id") != exp_id:
            errors.append(f"experiment_id 不一致: plan={exp_id}, config.json={cfg.get('experiment_id')}")

    # 4c. 关键文件大小检查（不应为空或过小）
    for check_file in [train_script, config_file]:
        if check_file.exists():
            size = check_file.stat().st_size
            if size < 50:
                errors.append(f"文件过小（可能未正确生成）: {check_file} ({size} bytes)")

    # 4d. DL 模型必须有 model_arch.py
    if config_file.exists():
        cfg = json.load(open(config_file))
        if cfg.get("dl_model", {}).get("is_dl"):
            model_arch = Path(f"scripts/shared/train_scripts/{exp_id}/model_arch.py")
            if not model_arch.exists():
                errors.append(f"DL 模型缺少 model_arch.py: {exp_id}")

if errors:
    print(f"❌ 目录结构/一致性检查失败 ({len(errors)} 个问题):")
    for e in errors:
        print(f"  - {e}")
    raise RuntimeError("目录结构检查失败，请修复后重新打包")
else:
    print(f"✅ 目录结构对齐检查通过: {len(current_layer_experiments)} 个实验全部一致")
```

**检查 5：Python 语法验证 + 占位符残留检查**

```python
import py_compile, re, tempfile

syntax_errors = []
placeholder_errors = []

for py_file in Path("layer_{N}_{name}/scripts/").rglob("*.py"):
    # 5a. Python 语法检查
    try:
        py_compile.compile(str(py_file), doraise=True)
    except py_compile.PyCompileError as e:
        syntax_errors.append(f"{py_file}: {e}")

    # 5b. 占位符残留检查（排除注释行和文档字符串中的占位符）
    content = py_file.read_text(encoding="utf-8")
    for line_no, line in enumerate(content.split("\n"), 1):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith('"""') or stripped.startswith("'''"):
            continue  # 跳过注释和文档字符串
        # 检查未替换的 {UPPER_CASE} 占位符
        placeholders = re.findall(r'\{([A-Z][A-Z0-9_]+)\}', line)
        # 排除已知的文档标识符（非占位符）
        DOC_IDENTIFIERS = {"EXPERIMENT_REF", "FE_REF", "MODEL_REF"}
        real_placeholders = [p for p in placeholders if p not in DOC_IDENTIFIERS]
        if real_placeholders:
            placeholder_errors.append(f"{py_file}:{line_no}: 未替换占位符 {real_placeholders}")

if syntax_errors:
    print(f"❌ Python 语法错误 ({len(syntax_errors)} 个):")
    for e in syntax_errors[:5]:  # 只显示前 5 个
        print(f"  - {e}")
    raise RuntimeError("语法检查失败，请修复后重新打包")

if placeholder_errors:
    print(f"❌ 占位符残留 ({len(placeholder_errors)} 处):")
    for e in placeholder_errors[:5]:
        print(f"  - {e}")
    raise RuntimeError("占位符未完全替换，请检查代码生成步骤")

print(f"✅ 语法检查通过 + 无占位符残留")
```

**检查 6：train.py 输出 Schema → evaluate.py 输入兼容性**

```python
# 验证每个实验的 train.py 和 evaluate.py 使用统一的指标键名
for exp in current_layer_experiments:
    exp_id = exp["experiment_id"]

    # 检查 train.py 是否包含标准化 metrics 字段
    train_script = Path(f"scripts/shared/train_scripts/{exp_id}/train.py")
    if train_script.exists():
        train_content = train_script.read_text(encoding="utf-8")
        required_in_train = [
            "artifact_paths",    # 产物路径字典
            "val_metrics",       # 验证集指标
            "data_sha256",       # 数据完整性
        ]
        for field in required_in_train:
            if field not in train_content:
                print(f"⚠️ {exp_id}/train.py 可能缺少标准化字段: {field}")

    # 检查 evaluate.py 是否包含标准化输出字段
    eval_script = Path(f"scripts/shared/eval_scripts/{exp_id}/evaluate.py")
    if eval_script.exists():
        eval_content = eval_script.read_text(encoding="utf-8")
        required_in_eval = [
            "test_metrics",              # 测试集指标
            "baseline_comparison",       # 基线对比
            "artifact_paths",            # 产物路径字典
        ]
        for field in required_in_eval:
            if field not in eval_content:
                print(f"⚠️ {exp_id}/evaluate.py 可能缺少标准化字段: {field}")

print(f"✅ Schema 兼容性检查完成")
```

**6 步全过 → 进入 Step 6 预检。任一步失败 → 停止，修复后重新打包。**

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
| Phase 7 SHAP 脚本（副本） | `layer_{N}_{name}/scripts/shared/eval_scripts/{exp_id}/shap_analysis.py` | lab |
| Phase 7 不确定性脚本（副本） | `layer_{N}_{name}/scripts/shared/eval_scripts/{exp_id}/uncertainty_analysis.py` | lab |
| 提交记录 | `lab/packaging/layer_{N}_submit_record.json` | lab |

## 闸门确认 (Gate Check)
- [ ] `layer_{N}_{name}/workflow.yaml` 已生成，schema 合规（顶层 name/version/tasks，tasks 为 list，version 加引号，script 带 scripts/ 前缀，depends_on 完整，map_over.values 用 package:// URI）
- [ ] `scripts/train_runner.py` / `scripts/decision_gate.py` / `scripts/evaluate_runner.py` 已从模板填充
- [ ] `scripts/config/experiments/*.json` 覆盖当前层全部实验（数目与 experiment_plan.json 一致），`scripts/config/gate_layer_{N}.json` 已生成
- [ ] `scripts/shared/train_scripts/{exp_id}/train.py` 和 `scripts/shared/eval_scripts/{exp_id}/` 下所有 .py 文件已复制，打包白名单合规（无 baseline_eval.py / experiment_runner.py 误打包）
- [ ] 打包完整性 6 步预检全部通过：实验完整性 → 自包含扫描 → config 无外部路径 → 目录结构对齐 + ID 一致性 → 语法 + 占位符残留 → train/eval Schema 兼容性
- [ ] 提交前预检 3 步通过（workspace 数据齐全性 → package 形状自检 → decision_gate.py 本地 mock 试跑）
- [ ] `TriggerWorkflow` 已调用，`job_id` + `prefect_url` 已记录到 `lab/packaging/layer_{N}_submit_record.json`
- [ ] 可进入下一 Workflow
