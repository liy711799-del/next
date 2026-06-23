# Writing a LaunchPad Workflow Package

> **何时读这个文件**：第一次编写 `workflow.yaml` 或 `scripts/*.py` 之前，或修改这两类文件时。
> SKILL.md §3 列了硬底线 12 条，本文给完整规约 + 12 偏差表 + 模板指针。

---

## 1. workflow.yaml schema 硬约束

| # | 规则 | 反例（禁止） |
|---|---|---|
| 1 | 顶层只有 `name` / `version` / `tasks` 三段 | 顶层加 `description` / `inputs` / `outputs` / `nodes` / `steps` |
| 2 | `tasks` 是 list，每项 `- name: xxx` | `tasks: { task_a: {...}, task_b: {...} }` dict 形式 |
| 3 | `version: 'v1'` 或 `version: '1.0.0'`（必须加引号） | `version: 1.0`（YAML float）/ `version: 2024-05-01` |
| 4 | task 字段：`name` / `script` / `adapter?` / `depends_on?` / `inputs?` / `map_over?` | task 内写 `outputs:` 段（输出由脚本决定，yaml 不声明） |
| 5 | `script` 带 `scripts/` 前缀 | `script: extract.py` |
| 6 | 上游引用 `${tasks.X.outputs.Y}` | `${nodes.X...}` / `${steps.X...}` / `${inputs.X}` |
| 7 | 用 `${tasks.X...}` 就必须在 `depends_on` 列 X | 漏写 depends_on（框架不会从表达式推断） |

## 2. inputs 四种合法写法（仅此四种）

| 场景 | 写法 | 示例 |
|---|---|---|
| 静态值 | 直接写值 | `threshold: "0.8"` |
| 单个上游产出 | `${tasks.X.outputs.Y}` | `entities_json: ${tasks.extract.outputs.entities_json}` |
| package 内静态资源 | `package://` URI | `tools_ref: package://scripts/reference/tools.json` |
| workspace 外部文件 | `workspace://` URI | `input_file: workspace://input/raw/订单.csv` |

**关键约束**：`${...}` 必须是整个字符串值（不支持插值拼接，如 `"prefix-${tasks.X.outputs.Y}"`）。LaunchPad 递归解析 list / nested dict 内的 `${}`。

**聚合多上游**可以用 list-of-refs，也可以拆成多个独立 key：

```yaml
# ✅ list 内的 ${} 递归解析，下游 inputs.entities_json 收到 list[str]
inputs:
  entities_json:
    - ${tasks.extract_orders.outputs.entities_json}
    - ${tasks.extract_products.outputs.entities_json}

# ✅ 等价写法：每个上游一个独立 key
inputs:
  orders_entities_json:   ${tasks.extract_orders.outputs.entities_json}
  products_entities_json: ${tasks.extract_products.outputs.entities_json}
```

**`map_over` 场景**：fan-out / fan-in 时框架自动把分片输出收集成 list 注入 reducer task；reducer 脚本需要 `isinstance(v, list)` 判断。

**map_over 完整 schema 与示例**（静态 list / 引用上游 / asset URI 三种形态、`map_pod_num` 并发上限、`${field}` 占位符规范）—— 见 LaunchPad **4.1_WORKFLOW_PACKAGE_DEVELOP_GUIDE.md §3.6**。

**关键速查**：
- 变量名字段是 `field`（不是 4_MATRIX 的 `var`）
- 引用 shard 值用 `${field_name}`
- shard 隔离自动到 `outputs/{idx}/`（同级 `inputs/{idx}/` 放 pointer JSON），脚本无需处理
- `map_pod_num`（默认 10）控进程内 fan-out 上限；与 `concurrency.{tag, limit}`（跨工作流 GCL）正交

**禁止伪造全局 inputs 段**（顶层 `inputs:` + 内部 `${inputs.xxx}`）—— LaunchPad 没有这层。

## 3. script 契约硬底线（D⁺，2026-05-24 起，唯一契约）

### outputs API（新写法 2026-05-26）

**推荐：属性访问 + stdlib logging**

```python
import logging
log = logging.getLogger(__name__)

def run(inputs, params, outputs):
    log.info("processing...")                          # 自动转 Prefect UI
    p = outputs.write_json("result.json", {...})       # 属性访问，IDE 补全
    return {"result_json": str(p)}
```

**第三方库直写**

```python
import torch
model_path = outputs.get_output_path("model.pt")  # 自动 mkdir parent，不预创文件
torch.save(model.state_dict(), model_path)
return {"model": str(model_path)}
```

**旧写法已删（2026-05-26 §4.5「不向后兼容」）**

`outputs["write_json"]` / `outputs["logger"]` 等 dict 访问会直接 `TypeError`（fail-fast）。
若 LLM/旧代码生成此写法，必须改为属性访问 + `logging.getLogger(__name__)`。

### 3.1 签名固定

```python
def run(inputs, params, outputs) -> dict:
    ...
```

3 个 dict 参数：
- **inputs**: `dict[str, Path-like]` —— 所有 yaml `inputs:` 块字段 resolve 后的**文件路径**
- **params**: `dict[str, Any]` —— 所有 yaml `params:` 块字段 resolve 后的**非文件值**（config / variable / secret / shard 值）
- **outputs**: `TaskOutputs` 对象 —— framework 注入的 helpers（仅属性访问，dict 访问已删 → `TypeError`）：
  - `outputs.output_dir: Path` —— framework 预创建的隔离目录
  - `outputs.write_json(name, obj, *, write_meta=True) -> Path`
  - `outputs.write_text(name, content, *, write_meta=True) -> Path`
  - `outputs.write_parquet(name, df, *, write_meta=True) -> Path`
  - `outputs.get_output_path(name) -> Path` —— 拿路径自己写（第三方库 `torch.save` / `cv2.imwrite` 等），自动 `mkdir parent`，不预创文件
  - 日志：`logging.getLogger(__name__)`（自动 forward 到 Prefect UI），不再有 `outputs.logger` / `outputs["logger"]`

所有 write_* 自动生成 `.{filename}.meta.json` 伴生元数据（含 produced_by / file_size / record_count）。

### 3.2 return 必须是扁平 dict

```python
return {
    "entities_json": str(p1),   # ← key 名匹配 yaml outputs slot
    "report_md": str(p2),       # 同
}
```

- key 名必须匹配 yaml `outputs:` 中声明的 slot 名
- value 必须是文件路径（str 或 Path）
- 允许 return 多余 key（不在 yaml outputs 中的字段不暴露给下游，postflight 不 raise）

### 3.3 inputs / outputs / params 三块职责

| 块 | 类型 | 用途 |
|---|---|---|
| `inputs` | 仅文件 | task 启动前从外部读的文件 |
| `params` | 仅非文件值 | 业务参数 / 配置 / 变量 / 密钥 / shard 值 |
| `outputs` | 文件 slot 名列表 | task 完成后承诺产出的文件 slot |

跨 task 数据流**只走文件**。想传 count / score / URL → 上游写 stats.json，下游读。

### 3.4 顶层零副作用

scripts/*.py 顶层只能：
- `import` / `from ... import`
- `def` / `async def` / `class`
- 常量赋值（RHS 是 Constant / list/tuple/dict of Constants）
- docstring

禁止：顶层 `print` / `for` / 函数调用 / 任何会执行的语句。preflight AST 校验。

### 3.5 禁止

- `def run(inputs, outputs)` 旧 2-arg 契约（缺 params 块）
- `def run(<typed kwargs>, *, output_dir, ...)` v2 风格（typed kwargs 已废）
- `import launchpad.*`
- 硬编码输出路径

### 3.6 完整示例

`./example/`（2 task 串行 + inputs/outputs 两块）。修饰字段 / params / artifacts / list-of-refs 等高级用法见本文 §3 各小节 + §6 偏差表。

## 4. 命名约定

- `workflow.name`：snake_case，业务语义，如 `mes_entity_extraction_pipeline`
- `task.name`：workflow 内唯一，`{action}_{source}` 格式，如 `extract_orders`、`merge_1_mes_cl`
- script 文件名：与 task 同名，`task: extract_orders` → `scripts/extract_orders.py`
- 返回 dict 的 key：语义后缀，如 `entities_json` / `merged_count` / `state_tools_map_json`

## 5. 目录骨架 + 打包白名单（**重要**）

```
{package_name}/
├── workflow.yaml          # 必须在根目录
└── scripts/               # 整棵子树递归打包
    ├── {task_name}.py     # 每个 task 一个
    ├── reference/         # 静态参考文件（JSON / 查找表），用 package:// 引用
    └── {helper_dir}/      # 辅助脚本子目录
```

> **🚨 不要在 package 内放 test_data / sample 文件**：input 数据已在 workspace，用 `workspace://` 直接引用真实文件。造 sample 是无效劳动，也会误导 package 的使用者。

**Atoms-next 打包白名单**（见 `agent-tools/agent_tools/core/package_builder.py`）—— 只打包：
1. `workflow.yaml`
2. 每个 task 对应的 `scripts/{task}.py`
3. task 脚本所在目录及子目录的所有文件（递归）
4. `scripts/reference/*`

**与 `scripts/` 平级的目录会被默默丢弃**（package 根目录下的 `test_data/`、`data/`、`fixtures/` 都不会上传）。要让文件被 LaunchPad 看到，**必须放在 `scripts/` 子树内**，用 `package://scripts/<相对路径>` 引用。

## 6. AI 容易踩的 12 偏差（baseline 实测）

| # | 错误写法 | 正确写法 | 触发场景 |
|---|---|---|---|
| 1 | `nodes:` 作为顶层 | `tasks:` | 套用 Argo / Prefect 经验 |
| 2 | `${nodes.X.outputs.Y}` / `${steps.X...}` | `${tasks.X.outputs.Y}` | 同上 |
| 3 | `tasks: { extract: {...} }` dict 形式 | `tasks: - name: extract` list 形式 | 类比 Compose / k8s |
| 4 | 顶层 `inputs:` / `description:` 段 | 顶层只允许 `name` / `version` / `tasks` | 想做 "global params" |
| 5 | `version: 1.0` 没加引号（YAML float） | `version: '1.0.0'` 或 `version: v1` | semver 习惯但漏引号 |
| 6 | yaml 里 `outputs: entities: output/x.json` | yaml 只声明 slot 名 list；脚本用 `outputs.output_dir` 或 `outputs.write_json(...)` 写文件 | "声明式"思维过头 |
| 7 | `Path(outputs["entities"])` | `outputs.write_json("entities.json", data)` 或 `outputs.get_output_path("entities.json")` | 与 #6 同因 |
| 8 | `${inputs.orders_csv}` | `workspace://input/raw/订单.csv` | 想做 workflow 级参数 |
| 9 | 完全不用 `workspace://` / `package://` URI | 外部文件用 `workspace://`，包内资源用 `package://` | 不知道这两个协议 |
| 10 | 把测试 CSV 放 package 内却用 `workspace://xxx.csv` 引用 | 包内资源必须 `package://xxx.csv`；workspace 根目录才用 `workspace://` | 混淆两个 root |
| 11 | 在 package 里造 `test_data/` / sample CSV | **禁止**——input 数据已在 workspace，用 `workspace://` 引用真实文件，不要造 sample | workspace 数据已存在时仍"先准备测试数据" |

## 7. 模板代码 = `example/` 目录

```
example/
├── workflow.yaml    # 2-task 串行 D⁺ 最小结构（无修饰字段）
└── scripts/
    ├── extract.py   # workspace:// → JSON 输出
    └── process.py   # 读上游 entities → 过滤后写 JSON
```

> **看 example 的正确方式**：把它当语法参考，而不是业务范式。任务命名只演示机制，实际 package 的任务数量、命名、层数完全由业务需求决定。

## 8. 边界：`workspace://` vs `package://`

| URI | 解析到 | 用途 |
|---|---|---|
| `workspace://X` | `<workspace_root>/X` | 用户数据（CSV、上传文件、跨 workflow 共享产物） |
| `package://X` | `<package_root>/X` | package 内置静态资源（reference JSON、查找表、helper 脚本），随 package 上传 |

测试数据**不放 package 里**：production workflow 处理的是用户上传到 workspace 的数据，example 必须示范这条主路径。`test_data_for_setup/` 只是"模拟用户上传"的素材，不属于 package。

## 9. 权威 schema 参考

`/Users/xiaoleng/code/LaunchPad/docs/4.1_WORKFLOW_PACKAGE_DEVELOP_GUIDE.md` —— LaunchPad 官方规范，与本文有出入时以本文为准（本文经实测验证）。

## 10. 行为修饰字段速查（自 2026-05-23；Plan A v2 后两路径对齐）

所有字段可选；按需声明。

**Plan A v2 后（2026-05-25, commit `3d96421`）**：
- `retries` / `retry_delay_seconds` / `timeout_seconds`：local + dispatched **两路径都支持**，
  统一走 Prefect `@task.with_options`（dispatched 路径通过 task_config 透传到容器内 subflow）。
- `cache` 字段**已整删**（preflight `extra=forbid` 拒绝）—— 容器临时盘永远 miss，
  设计不健全；如需缓存请改为上游 task 把结果落 workspace、下游通过 `${tasks.X.outputs.Y}` 引用。
- 仍支持：`concurrency` / `artifacts` / `map_over` / `params` / `inputs` / `outputs`。

## 10.0 Prefect UI 上看到什么

- **adapter: local**：每个 yaml task → 1 个 task run，name = yaml task name。
- **adapter: docker/k8s（dispatched）**：父 flow 1 个 task run 指向 child；点击进入
  `workflow-package-subflow` 看容器内 `user.run` 的 @task。
- **map_over**：N 个 task runs，name = `{task_name}-{idx}`。
- **retries**：UI 显示 attempt count（如 `extract (3/3)`）。
- **timeout_seconds**：UI task state = TimedOut；⚠️ sync `user.run` 不会被中断，仅 task state 失败。

**任务输出目录**：`/app/data/projects/{id}/prefect_workspace/{job_id}/{task_name}/`
- `inputs/` 自动写 `{key}.pointer.json`（零拷贝）
- `outputs/` user.run 写出文件 + `.{name}.meta.json` 伴生元数据

### retries / retry_delay_seconds
```yaml
- name: flaky_api_call
  script: scripts/call_api.py
  retries: 3
  retry_delay_seconds: [5, 30, 120]   # 三次重试的间隔（指数退避）
```
何时用：调外部 API、网络抖动、临时资源不足。

### timeout_seconds
```yaml
- name: expensive_compute
  script: scripts/compute.py
  timeout_seconds: 600
```
何时用：避免 task 卡死耗尽 worker。

### concurrency
```yaml
- name: openai_call
  script: scripts/openai.py
  concurrency: {tag: openai-api, limit: 5}
```
框架幂等 create Prefect GCL。多 task 用同 tag 共享配额。

### artifacts
```yaml
- name: report
  script: scripts/report.py
  artifacts:
    - {type: markdown, from: report_md, name: "质量报告"}
    - {type: table, from: preview_csv, name: "前 100 行"}
    - {type: link, from: dashboard_url, name: "Grafana"}
```
`from` 必须 ⊆ `run()` 返回的 TypedDict 字段；preflight 校验。

### variables / secrets
```yaml
- name: env_aware_task
  script: scripts/x.py
  inputs:
    region: ${variables.aws_region}
    api_key: ${secrets.openai_key}
```
对应 Prefect Variable（`prefect variable set X V`）和 Secret block（`prefect block register -m prefect.blocks.system`）。

## 11. preflight 错误（一次性全收）

注册 workflow_package 时，所有错误一次性 raise（不是首错 raise），方便 LLM 一次改完。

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
