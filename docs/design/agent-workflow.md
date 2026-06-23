# Agent Workflow 设计规范

**版本**: 2.0
**状态**: Design
**日期**: 2026-03-18
**取代版本**: V1.0（2026-03-17）
**配套文档**: [LaunchPad/design/8.workflow_script_spec.md](../../../LaunchPad/design/8.workflow_script_spec.md)

---

## 0. 概述

本文档描述 atoms-next 侧的 workflow 管理规范，覆盖：

| 章节 | 内容 |
|------|------|
| §1 | 职责边界：atoms-next vs LaunchPad |
| §2 | Workflow Package 本地目录结构 |
| §3 | TriggerWorkflow 工具规范（探索 + 生产统一入口） |
| §4 | Job 状态轮询规范 |
| §5 | 完整生命周期示例 |
| §6 | 与旧架构的对比 |

### 核心设计原则

- **atoms-next 管理一切**：脚本文件、workflow 定义、版本（git）全部由 atoms-next 负责
- **LaunchPad 纯执行**：接收 package（zip）执行，不存储脚本，不管理版本
- **单一 package 格式**：探索（单 task）和生产（多 task workflow）使用同一 zip 格式，同一 API，同一工具
- **workflow.yaml 即状态**：yaml 中有几个 task，代表几个 task 已验证通过；无需额外状态文件
- **多 package 并行**：workspace 下可以有多个 workflow package，用户选择运行或固化哪个

### V2 相对 V1 的主要变化

| 变更 | V1 | V2 |
|------|----|----|
| 探索工具 | `Bash`（直接运行脚本） | `TriggerWorkflow`（LLM 显式维护 yaml） |
| 生产工具 | `TriggerWorkflow` | 同上（同一工具） |
| 工具数量 | 2（Bash + TriggerWorkflow） | 1（TriggerWorkflow） |
| scripts/ 子目录 | Bash 无法自动打包 | 随 workflow_dir 完整打包 |
| 状态追踪 | `.workflow_state.json`（框架维护） | `workflow.yaml` 内容即状态（LLM 维护） |

---

## 1. 职责边界

```
atoms-next（管理层）                    LaunchPad（执行层）
─────────────────────────────────      ─────────────────────────────
• 生成脚本代码（LLM）                   • 接收 zip package 并解压
• 管理本地 workflow 目录结构            • 按 DAG 顺序调度执行
• 维护 workflow.yaml（逐步演进）        • 注入 I/O 上下文（output_dir 等）
• 构建 zip package                      • 返回 job_id 和执行状态
• 调用 POST /api/v1/jobs               • 不存储脚本代码
• 轮询 GET /api/v1/jobs/{id}           • 不管理 workflow 版本
• 读取执行结果（output_base_dir）
```

**LaunchPad 不知道 LLM 的存在；atoms-next 不知道 Prefect 的存在。**

---

## 2. Workflow Package 本地目录结构

atoms-next 在 workspace 内可以维护多个 workflow package，每个独立：

```
{workspace_root}/
└── lab/
    └── workflows/
        ├── mes_casting/                  ← Package A（当前探索或已固化）
        │   ├── workflow.yaml             ← DAG 定义，逐步演进，内容即状态
        │   └── scripts/
        │       ├── extract_entities.py
        │       ├── tool_extraction.py
        │       ├── tool_matching.py
        │       └── tool_matching_deps/   ← tool_matching 的依赖脚本（随包一起打入 zip）
        │           ├── C1L1_tool0_match.py
        │           └── ...
        ├── mes_casting_v2/               ← Package B（改进方案，并行实验）
        │   ├── workflow.yaml
        │   └── scripts/
        └── quality_check/               ← Package C（另一个问题的 workflow）
            ├── workflow.yaml
            └── scripts/
                └── check_quality.py
```

**规则：**
- 每个 `workflow_dir/` 是独立的 Package，彼此完全隔离
- `workflow.yaml` 和 `scripts/` 必须在 Package 根目录同级
- 依赖文件（被 task 脚本动态加载的文件）放 `scripts/` 子目录，随 Package 一起打包
- workspace 内 `inputs/`（数据文件）不属于 Package，不打进 zip
- **workflow.yaml 中有哪些 task = 哪些 task 已验证通过**（约定，LLM 须遵守）

---

### 2.1 workflow.yaml 格式

遵循 [LaunchPad/design/8.workflow_script_spec.md §1](../../../LaunchPad/design/8.workflow_script_spec.md) 规范：

```yaml
name: mes_casting_modeling       # 必填，仅字母/数字/下划线
version: v1                      # 必填，格式 v{N}
description: 熔铸车间建模         # 可选

tasks:
  - name: extract_entities
    script: extract_entities.py  # scripts/ 下的文件名
    inputs:
      heat_plan_csv:             # 动态路径，由 runtime_inputs 传入
      equipment_csv:

  - name: tool_extraction
    script: tool_extraction.py
    depends_on: [extract_entities]
    # reference_tools.json 打进 package/reference/，通过 _package_dir 访问

  - name: tool_matching
    script: tool_matching.py
    depends_on: [tool_extraction]
    # tool_matching_deps/ 打进 package，通过 _package_dir 访问

  - name: assemble_dag
    script: assemble_dag.py
    depends_on: [tool_matching]
```

**探索阶段 workflow.yaml 演进路径：**

```yaml
# 阶段 1：只验证 extract_entities
tasks:
  - name: extract_entities
    script: extract_entities.py
    inputs:
      heat_plan_csv:

# 阶段 2：extract 通过，追加 tool_extraction
tasks:
  - name: extract_entities
    ...
  - name: tool_extraction
    script: tool_extraction.py
    depends_on: [extract_entities]

# 阶段 N：全部验证完，workflow.yaml 即生产版本
tasks:
  - ... （4 个 task）
```

每次 `TriggerWorkflow` 执行 **当前 yaml 中的所有 task**。LLM 通过控制 yaml 内容来控制执行粒度。

---

### 2.2 脚本契约

所有 task 脚本必须遵循契约（详见 [8.workflow_script_spec.md §2](../../../LaunchPad/design/8.workflow_script_spec.md)）：

```python
def run(inputs: dict, outputs: dict) -> dict:
    """
    inputs:  上游产出 + YAML 静态声明 + runtime 覆盖
    outputs: {"output_dir": "/app/outputs/workspace/.../task_name/outputs/"}
    返回:    语义化 key-value dict，供下游 task 自动接收
    """
    output_dir = outputs["output_dir"]
    # ... 业务逻辑
    return {"result_key": str(output_path)}
```

**依赖 package 内文件时：**

```python
def run(inputs: dict, outputs: dict) -> dict:
    # 通过 _package_dir 访问依赖，不硬编码路径
    deps_dir = Path(inputs["_package_dir"]) / "scripts" / "tool_matching_deps"
    ...
```

---

## 3. TriggerWorkflow 工具规范

### 3.1 用途

**探索阶段**：LLM 编写脚本 + workflow.yaml（初始只有 1 个 task），提交执行验证。验证通过后追加下一个 task，再次提交。逐步扩展直到全部 task 验证完毕。

**生产阶段**：workflow.yaml 包含全部 task，直接提交执行。

两个阶段使用**完全相同的工具和参数**，区别仅在 workflow.yaml 内容。

### 3.2 工具调用格式

```json
{
  "name": "TriggerWorkflow",
  "arguments": {
    "workflow_dir": "lab/workflows/mes_casting",
    "inputs": {
      "heat_plan_csv": "/app/external/C1L1/2-MES-熔铸车间炉次生产计划.csv"
    }
  }
}
```

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `workflow_dir` | string | ✅ | Package 根目录（workspace 相对路径） |
| `inputs` | object | 可选 | runtime 覆盖参数，透传给 workflow task |

### 3.3 执行流程

```
TriggerWorkflow(workflow_dir, inputs)
  ↓
1. 读取 workflow_dir/workflow.yaml，校验语法
2. 检查每个 task 的 script 文件在 workflow_dir/scripts/ 下存在
3. build_workflow_zip(workflow_dir)           ← 含所有子目录，排除 inputs/
4. POST /api/v1/jobs
     multipart: package=<zip>, inputs=<json>
   → 返回 job_id
5. 轮询 GET /api/v1/jobs/{job_id}（见 §4）
6. 返回执行结果给 LLM
```

### 3.4 前置条件（LLM 调用前须确认）

1. `workflow_dir/workflow.yaml` 存在且语法正确
2. yaml 中每个 task 的 `script` 文件存在于 `workflow_dir/scripts/`
3. 当 workflow 包含 N 个 task 时，前 N-1 个 task 已在上一次调用中验证通过

### 3.5 返回给 LLM 的结果格式

```json
{
  "status": "COMPLETED",
  "job_id": "9ab3cd12-...",
  "workflow_name": "mes_casting_modeling",
  "version": "v1",
  "tasks": [
    {"name": "extract_entities", "status": "COMPLETED",
     "outputs": {"entities_json": "...", "entity_count": 42}},
    {"name": "tool_extraction",  "status": "COMPLETED", "outputs": {...}}
  ],
  "output_base_dir": "/app/outputs/workspace/9ab3cd12-mes_casting_modeling-v1/",
  "error": null
}
```

### 3.6 多 Package 管理

```
ListDir("lab/workflows")
→ ["mes_casting/", "mes_casting_v2/", "quality_check/"]

ReadFile("lab/workflows/mes_casting/workflow.yaml")
→ 知道当前 DAG 结构（包含几个 task = 已验证几个）
```

- workspace 下可同时存在多个 workflow package
- 每个 package 独立提交执行（`workflow_dir` 参数决定使用哪个）
- "固化"不需要特殊工具操作——用户确认某个 package 满足生产要求即可
- 多个 package 之间不共享脚本（Package 即原子单元）

---

## 4. Job 状态轮询规范

### 4.1 轮询策略

```python
def poll_job(job_id: str, timeout_seconds: int = 1800) -> dict:
    """
    轮询 GET /api/v1/jobs/{job_id} 直到终态或超时。
    终态：COMPLETED / FAILED / CANCELLED
    """
    interval = 3     # 初始轮询间隔（秒）
    max_interval = 30
    elapsed = 0

    while elapsed < timeout_seconds:
        resp = GET(f"/api/v1/jobs/{job_id}")
        status = resp["status"]

        if status in ("COMPLETED", "FAILED", "CANCELLED"):
            return resp

        # 推送增量日志给 LLM（可选）
        _push_task_progress(resp["tasks"])

        time.sleep(interval)
        elapsed += interval
        interval = min(interval * 1.5, max_interval)

    raise TimeoutError(f"Job {job_id} timed out after {timeout_seconds}s")
```

### 4.2 进度推送给 LLM

轮询过程中，task 状态变化应通过 event_bus 推送，让 LLM 感知进度：

```
[10:39:20] task extract_entities: RUNNING
[10:40:15] task extract_entities: COMPLETED (entity_count=42)
[10:40:16] task tool_extraction: RUNNING
...
```

### 4.3 错误处理

| 情况 | 处理 |
|------|------|
| `status = "FAILED"` | 读取 `tasks` 中 status=FAILED 的 task 的 `error` 字段，返回给 LLM |
| HTTP 404 | job_id 无效，抛出异常，不重试 |
| 网络超时 | 重试 3 次后抛出异常 |
| 轮询超时 | 抛出 TimeoutError，LLM 可选择取消或继续等待 |

---

## 5. 完整生命周期示例

### 5.1 探索阶段（TriggerWorkflow 逐步迭代）

```
# 第 1 步：建立 Package 骨架（第一个 task）
WriteFile("lab/workflows/mes_casting/workflow.yaml", """
name: mes_casting
version: v1
tasks:
  - name: extract_entities
    script: extract_entities.py
    inputs:
      heat_plan_csv:
""")
WriteFile("lab/workflows/mes_casting/scripts/extract_entities.py", code)

# 第 2 步：提交执行
TriggerWorkflow(
  workflow_dir="lab/workflows/mes_casting",
  inputs={"heat_plan_csv": "/app/external/C1L1/data.csv"}
)
→ status=FAILED, tasks[0].error="KeyError: 'HEAT_NO'"

# 第 3 步：LLM 修改脚本
SearchReplace("lab/workflows/mes_casting/scripts/extract_entities.py", ...)

# 第 4 步：重新执行（yaml 不变，只跑已有的 task）
TriggerWorkflow(...)
→ status=COMPLETED, tasks[0].outputs={"entities_json": "...", "entity_count": 42}

# 第 5 步：extract 通过 → 往 yaml 追加下一个 task
SearchReplace("lab/workflows/mes_casting/workflow.yaml", """
追加 tool_extraction task 到 tasks 列表
""")
WriteFile("lab/workflows/mes_casting/scripts/tool_extraction.py", code)

# 第 6 步：提交（运行 extract + tool_extraction 两个 task）
TriggerWorkflow(...)
→ status=COMPLETED, tasks[1].outputs={...}

# 重复，直到所有 task 验证完毕
```

### 5.2 多 Package 并行实验

```
# 实验 A
TriggerWorkflow(workflow_dir="lab/workflows/mes_casting", ...)
→ entity_count=42（效果一般）

# 实验 B（改进算法）
WriteFile("lab/workflows/mes_casting_v2/workflow.yaml", ...)
TriggerWorkflow(workflow_dir="lab/workflows/mes_casting_v2", ...)
→ entity_count=67（效果更好）

# 用户确认：v2 效果好，用这个
# "固化" = 用户决策，无需特殊工具操作
TriggerWorkflow(
  workflow_dir="lab/workflows/mes_casting_v2",
  inputs={"heat_plan_csv": "/app/external/C1L1/production_data.csv"}
)
→ 生产运行
```

### 5.3 结果读取

atoms-next 通过 `output_base_dir` 访问各 task 的产出文件：

```
/app/outputs/workspace/9ab3cd12-mes_casting_modeling-v1/
├── extract_entities/outputs/entities.json
├── tool_extraction/outputs/tools.json
├── tool_matching/outputs/matching_results.json
└── assemble_dag/outputs/business_dag.json
```

LLM 可直接读取这些文件做后续分析或展示给用户。

---

## 6. 与旧架构的对比

| | 旧架构（V7） | 新架构（V2，本文档）|
|--|------------|------------|
| 探索执行 | `Bash`（直接运行脚本） | `TriggerWorkflow`（LLM 维护 yaml，1 个 task） |
| 生产执行 | `TriggerWorkflow` | `TriggerWorkflow`（同一工具，yaml 有 N 个 task） |
| 执行工具数 | 2 | 1 |
| scripts/ 子目录打包 | Bash 不支持 | 随 workflow_dir 完整打包 |
| 状态追踪 | `.workflow_state.json` | `workflow.yaml` 内容即状态 |
| 脚本存储 | LaunchPad `scripts` 表 | atoms-next 本地文件系统 |
| LaunchPad API 调用数 | `register_script` + `deploy_workflow` + `trigger` = 3次 | `POST /api/v1/jobs` = 1次 |
| 版本管理 | LaunchPad script_id + version | atoms-next 本地（git） |

---

## 7. TDD 测试用例

**测试文件**：`backend/tests/test_register_workflow_v3.py`、`backend/tests/test_package_builder.py`、`backend/tests/test_jobs_client.py`

**测试分层**：

| 层次 | 覆盖内容 | 测试方式 |
|------|---------|---------|
| Unit | zip 构建逻辑（build_workflow_zip） | 本地文件系统，无网络 |
| Integration | TriggerWorkflow 端到端（含 HTTP） | mock LaunchPad HTTP，真实 zip 构建 |
| Unit | poll_job 轮询逻辑 | mock GET 响应序列 |

---

### 7.1 TriggerWorkflow：zip 构建与校验

#### TC-AN-RW-001：单 task 探索 package 含正确 workflow.yaml 和脚本

**前置条件**：
- `lab/workflows/mes_casting/workflow.yaml` 只含 1 个 task（name=extract_entities，script=extract_entities.py）
- `scripts/extract_entities.py` 存在

**操作**：调用 TriggerWorkflow，拦截 zip

**断言**：
- zip 内存在 `workflow.yaml`
- zip 内存在 `scripts/extract_entities.py`
- 解析 `workflow.yaml`：tasks 长度 = 1，tasks[0].name = "extract_entities"
- zip 不含 `inputs/` 路径

---

#### TC-AN-RW-002：整包含所有 task 脚本及子目录依赖文件

**前置条件**：
- `workflow.yaml` 含 4 个 task（extract/tool_extraction/tool_matching/assemble_dag）
- `scripts/` 下有 4 个对应 `.py` 文件及 `tool_matching_deps/` 子目录（3 个 `_match.py`）

**操作**：调用 TriggerWorkflow，拦截 zip

**断言**：
- zip 内有 `workflow.yaml`、4 个 `scripts/*.py`、3 个 `scripts/tool_matching_deps/*.py`
- zip 内无 `inputs/` 路径，无 `.DS_Store` 等隐藏文件

---

#### TC-AN-RW-003：task script 文件缺失时本地报错，不发 HTTP 请求

**前置条件**：
- `workflow.yaml` 声明 `script: extract_entities.py`，但 `scripts/extract_entities.py` 不存在

**操作**：调用 TriggerWorkflow

**断言**：
- 抛出 `ToolError` 或等价异常
- 异常信息包含 "extract_entities.py"
- HTTP 请求未被发出（mock 的 POST 未被调用）

---

#### TC-AN-RW-004：workflow.yaml 语法错误时本地报错

**前置条件**：
- `workflow.yaml` 内容为无效 YAML

**操作**：调用 TriggerWorkflow

**断言**：
- 抛出异常，HTTP 请求未被发出

---

#### TC-AN-RW-005：runtime inputs 作为 multipart inputs 字段正确传递

**前置条件**：
- TriggerWorkflow 调用时 `inputs={"heat_plan_csv": "/app/external/C1L1/data.csv"}`

**操作**：拦截 HTTP multipart 请求，读取 `inputs` 字段

**断言**：
- `inputs` 字段可被 `json.loads` 解析
- 解析后 `["heat_plan_csv"]` = "/app/external/C1L1/data.csv"

---

### 7.2 poll_job：轮询逻辑

#### TC-AN-POLL-001：首次返回 COMPLETED 立即返回，不再轮询

**前置条件**：mock GET `/api/v1/jobs/{id}` 第一次返回 `{"status": "COMPLETED", "tasks": [...], "outputs": {...}}`

**操作**：调用 `poll_job(job_id, timeout_seconds=30)`

**断言**：
- 返回值 `status` = "COMPLETED"
- GET 接口只被调用 1 次

---

#### TC-AN-POLL-002：多次轮询后 COMPLETED

**前置条件**：mock GET 返回序列：`[RUNNING, RUNNING, COMPLETED]`

**操作**：调用 `poll_job(job_id, timeout_seconds=60)`（mock `time.sleep` 避免实际等待）

**断言**：
- 返回值 `status` = "COMPLETED"
- GET 接口被调用 3 次

---

#### TC-AN-POLL-003：FAILED 状态立即返回，error 字段有值

**前置条件**：mock GET 返回 `{"status": "FAILED", "tasks": [{"name": "extract", "status": "FAILED", "error": "KeyError: 'HEAT_NO'"}]}`

**操作**：调用 `poll_job(job_id)`

**断言**：
- 返回值 `status` = "FAILED"
- `tasks[0]["error"]` = "KeyError: 'HEAT_NO'"
- GET 接口只被调用 1 次

---

#### TC-AN-POLL-004：超过 timeout_seconds 抛出 TimeoutError

**前置条件**：mock GET 始终返回 `{"status": "RUNNING"}`，mock `time.sleep`，mock `time.time` 模拟时间流逝

**操作**：调用 `poll_job(job_id, timeout_seconds=10)`

**断言**：
- 抛出 `TimeoutError`
- 异常信息包含 job_id

---

#### TC-AN-POLL-005：HTTP 404 时抛出明确异常

**前置条件**：mock GET 返回 HTTP 404

**操作**：调用 `poll_job(job_id)`

**断言**：
- 抛出异常
- 不进行重试（404 是确定性错误）

---

### 7.3 TriggerWorkflow 端到端（integration）

#### TC-AN-E2E-001：单 task 探索成功，返回 task outputs

**前置条件**：
- workspace 下存在 `lab/workflows/mes_casting/workflow.yaml`（1 个 task：extract_entities）和 `scripts/extract_entities.py`
- mock POST `/api/v1/jobs` 返回 `{"job_id": "e2e-001", "status": "PENDING"}`
- mock GET `/api/v1/jobs/e2e-001` 返回 `{"status": "COMPLETED", "tasks": [{"name": "extract_entities", "status": "COMPLETED", "outputs": {"entities_json": "...", "entity_count": 42}}]}`

**操作**：调用 `TriggerWorkflow(workflow_dir="lab/workflows/mes_casting", inputs={...})`

**断言**：
- 返回 dict `status` = "COMPLETED"
- 返回 dict `tasks[0]["outputs"]["entity_count"]` = 42
- POST 被调用 1 次，GET 被调用 1 次

---

#### TC-AN-E2E-002：TriggerWorkflow LaunchPad 返回 FAILED，error 字段透传给 LLM

**前置条件**：
- mock POST 返回 `{"job_id": "e2e-002", "status": "PENDING"}`
- mock GET 返回 `{"status": "FAILED", "tasks": [{"name": "extract_entities", "status": "FAILED", "error": "KeyError: 'HEAT_NO'"}]}`

**操作**：调用 `TriggerWorkflow(...)`

**断言**：
- 返回 dict `status` = "FAILED"
- 返回 dict 中 task error 包含 "KeyError: 'HEAT_NO'"
