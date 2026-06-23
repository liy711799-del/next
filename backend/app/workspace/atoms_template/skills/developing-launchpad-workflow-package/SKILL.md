---
name: developing-launchpad-workflow-package
description: 当需要在 atoms-next workspace 内为 LaunchPad 编写一个可被 TriggerWorkflow 执行的 workflow package 时使用本 Skill。覆盖编写规约（writing.md）、失败诊断（debugging.md）、提交前预检 + 成功后产物分析（verifying.md），全部经 LaunchPad 真实运行验证。
version: 2.0
---

# LaunchPad Workflow Package 开发 Skill

把数据处理需求转化为 `workflow.yaml` + `scripts/*.py`，使 LaunchPad 拿到包后能按 DAG 调度、注入 inputs、收集 outputs 传给下游。

> **所有规则均经 LaunchPad 真实运行验证**。

---

## 1. 决策树（按你现在要做的事查指针）

```
你要做什么？
├── 写 / 改 workflow.yaml 或 scripts/*.py
│     → Read ./writing.md（schema / 契约 / 12 偏差 / 打包白名单）
│
├── task 需要自定义 Docker 镜像（训练、特殊依赖）
│     → Read ./docker-adapter.md（adapter:docker 写法 / 镜像构建 / 路径约定 / 常见问题）
│
├── 调 TriggerWorkflow 之前（提交前必走）
│     → Read ./verifying.md §1 提交前预检 3 步
│
├── job 报 FAILED 或长时间不进终态
│     → Read ./debugging.md（Prefect logs API + 失败配方表）
│
└── job 报 COMPLETED 准备交付
      → Read ./verifying.md §2 成功后产物分析 4 步
```

---

## 2. 硬底线（写代码前必须刻进脑子的 16 条）

这是 writing.md 完整规约的浓缩。写之前看一遍，违反任何一条 = package 不能跑。

**workflow.yaml（7 条）**：

1. 顶层只有 `name` / `version` / `tasks`，**禁止**  `inputs` / `outputs` / `nodes` / `steps`
2. `tasks` 是 **list**（`- name: xxx`），**不是 dict**
3. `version`: 接受 SemVer（`'1.0.0'`，必须加引号防 YAML 把 `1.0` 解析成 float）或 `v{N}`（`v1`/`v2`）
4. task 块支持三段：`inputs:`（仅文件）/ `params:`（仅非文件值）/ `outputs:`（文件 slot 名 list）
5. `script: scripts/xxx.py`（必带 `scripts/` 前缀）
6. 上游引用只能 `${tasks.X.outputs.Y}`，**不是** `${nodes...}` / `${steps...}` / `${inputs...}`
7. 用 `${tasks.X...}` 就必须在 `depends_on` 里列 X（或 framework 自动推断）

**scripts/*.py（D⁺ 3-dict 契约，6 条）**：

8. 入口固定 `def run(inputs, params, outputs) -> dict`（三个参数：`inputs` / `params` 是 dict，`outputs` 是 `TaskOutputs` 对象）
9. `inputs` 仅文件（4 种来源：static value / `${tasks.X.outputs.Y}` / `package://` / `workspace://`）
10. `params` 仅非文件值（4 种来源：static / `${tasks.X.outputs.Y}` 中标量产出 / `${variables.X}` / `${secrets.X}` / shard 值）
11. `outputs` 仅属性访问：`outputs.write_json/write_text/write_parquet(name, obj)` + `outputs.get_output_path(name)`（第三方库自写）。日志用 `import logging; log = logging.getLogger(__name__)`（user.run 内自动转 Prefect UI）。**dict 访问 `outputs["write_json"]` / `outputs["logger"]` 已删（2026-05-26 §4.5）→ 触发 `TypeError`**
12. return 扁平 dict：`{slot_name: file_path}`，key 名匹配 yaml `outputs:` 声明
13. **禁止**在 package 内创建 `test_data/` / sample 文件——input 数据已在 workspace，直接用 `workspace://` 引用真实文件

**preflight + 修饰字段（自 2026-05-24）**：

14. **preflight 全 DAG 静态校验**（注册时一次性全收报错）：
    - YAML schema（pydantic v2，extra=forbid）
    - DAG 无环、depends_on 引用存在
    - `${tasks.X.outputs.Y}` 中 Y 必须 ⊆ X 的 yaml outputs slot 列表
    - `artifacts.from` ⊆ task 的 outputs slot 列表
    - script 文件在 package zip 内
    - 脚本顶层无副作用（AST 校验）
    - script 签名为 `run(inputs, params, outputs)`（旧 2-arg / typed-kwargs 契约一律拒绝）
15. **表达式引用**：
    - `${tasks.X.outputs.Y}` —— 自动推断 depends_on
    - `${variables.X}` / `${secrets.X}` —— Prefect Variable / Secret block（用在 `params:` 内）
    - 任何 `${<unknown>.X}` 或 `${task.X}`（漏 s）preflight 拒绝
16. **行为修饰字段**（D⁺ 全部真生效；task 级别，全部可选；Plan A v2 后两路径一致）：
    - `retries: int` / `retry_delay_seconds: int | list` —— local + dispatched 都支持（Prefect `@task.with_options`）
    - `timeout_seconds: int` —— local + dispatched 都支持（UI 显示 TimedOut；sync `user.run` 不会被中断）
    - `concurrency: {tag: str, limit: int}` —— 框架在注册时幂等 create/update Prefect GCL（local + dispatched 都支持）
    - `artifacts: [{type: markdown|table|link, from: <outputs slot>, name: str}]` —— local + dispatched 都支持

    ⚠️ `cache` 字段已整删（Plan A v2, commit `3d96421`）；preflight `extra=forbid` 拒绝。如需缓存：上游 task 把结果落 workspace、下游 `${tasks.X.outputs.Y}` 引用。

详细规则 + 偏差表 + 完整模板 → `./writing.md`。

---

## 3. MCP 工具集（agent-tools）

| 工具 | 用途 |
|---|---|
| `TriggerWorkflow(workflow_dir, inputs, wait=False)` | 提交 package，立即返回 `job_id` + `prefect_url` |
| `GetJobStatus(job_id)` | 查单个 job 终态 + tasks 概览（含 `prefect_url`） |
| `ListRecentJobs(project_id?, workflow_name?, limit?)` | 列最近 jobs，找回丢失的 job_id |
| `CancelJob(job_id)` | 取消跑飞的 job |

---

## 4. 提交-诊断-交付 闭环

```
┌──────────────────────────────────────────────────────────────┐
│  pre-flight (must-do)                                        │
│    Read verifying.md §1 → 3 步预检全过才能提交               │
│                                                              │
│  loop:                                                       │
│    1. TriggerWorkflow(workflow_dir, inputs, wait=False)      │
│       → 返回带 job_id + prefect_url                          │
│    2. GetJobStatus(job_id) 反复轮询直到 status ∈ 终态        │
│    3. 分支：                                                 │
│         COMPLETED  → Read verifying.md §2 产物分析 4 步      │
│         FAILED     → Read debugging.md → 修代码 → goto 1     │
│         CANCELLED  → 用户中止，停手                          │
│    4. 同类错误连续 ≥ 3 次 → debugging.md §4 升级             │
└──────────────────────────────────────────────────────────────┘
```

`TriggerWorkflow` 返回的 `prefect_url` 必**原样**呈现给用户（agent-tools 已内建短 retry 等 LaunchPad 异步写回 `prefect_flow_run_id`）。

**host 提示**：当 `prefect_url` 以 `http://localhost:` 开头时，必须在链接后**追加一句提示**：
> 💡 如果你不是在 atoms-next 服务所在机器上访问，请把 `localhost` 替换为该机器的 IP / 域名。

`prefect_url` 由后端按部署配置拼好（缺省 `http://localhost:4200`）。运维侧通过 `PREFECT_UI_BASE_URL` env 显式配置远程入口后，链接会自带正确 host，此时 hint 仍然附上以防万一（用户自己判断需不需要替换）。

---

## 5. 配套 example（机制演示，非业务范式）

`./example/`：2-task 串行（extract → process），第一次写 package 时 Read，看 D⁺ 三块 yaml + script 签名最小形态。

> **🚨 关键警告：example 演示的是机制，不是业务结构**
>
> 任务命名只是让演示可读，**不代表所有 package 都要按 extract/process 分层**。
> 实际 package 的任务名、DAG 层数、脚本数量完全由业务需求决定——
> 可以是单 task、纯串行 3 步、或与 extract/merge 毫无关系的任意结构。
>
> **正确的使用方式**：把 example 当作语法参考，而非复制粘贴的模板。
> 看 example 学的是：`workspace://` / `${tasks.X.outputs.Y}` / `run(inputs, params, outputs)` 怎么写——
> 然后根据你自己的业务设计 DAG。

example 演示的**纯机制**点：
1. `workspace://` 引用用户上传数据
2. `${tasks.X.outputs.Y}` 上游单 key 引用
3. `run(inputs, params, outputs)` 契约 + `outputs.write_json(...)` 属性访问 + `import logging; log = logging.getLogger(__name__)` 自动转 Prefect UI

> 修饰字段（retries / concurrency / artifacts）和 list-of-refs 多上游聚合不在 example 内演示，写法见 [writing.md](./writing.md)。

---

## 6. 子文档清单

| 文件 | 何时 Read | 内容 |
|---|---|---|
| `./writing.md` | 写 / 改 yaml 或 script 前 | schema 7 条 + inputs 4 写法 + script 契约 5 条 + 12 偏差表 + 打包白名单 |
| `./docker-adapter.md` | task 用自定义镜像时 | adapter:docker 写法 + container_config 字段 + 镜像构建 + 路径约定 + 5 类常见问题修复 |
| `./verifying.md` | 调 TriggerWorkflow 前 + COMPLETED 后 | §1 提交前预检 3 步 / §2 成功后产物分析 4 步 |
| `./debugging.md` | FAILED 时 + job 卡住时 | Prefect logs API curl 配方 + 产物目录布局 + 失败配方表 + 升级条件 |
| `./example/` | 第一次写 package | 2-task 最小 D⁺ 三块结构（无修饰字段） |

> **本 Skill 不负责**：workflow 提交执行的 UX 流程（那部分由 agent 直接调 MCP 工具完成，本 Skill 只教你怎么把 package 写对 + 怎么读懂结果）。
