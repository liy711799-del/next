# Atoms Next 内核机制（Agentic Tool / Runner）

本文档描述 **当前代码实现** 中与「智能体工具循环」相关的内核机制：以 `backend/app/agentbase/` 为核心，串联 **持久化 transcript（turns/parts）**、**上下文组装**、**LLM 调用**、**工具运行时**、**事件总线** 与 **运行队列**。  

> 细节级工具参数与审批流可参考 [`tool_execution_flow.md`](./tool_execution_flow.md)；架构愿景与线程树等长期设计见 [`AGENT_ARCHITECTURE_DESIGN.md`](./AGENT_ARCHITECTURE_DESIGN.md)。

## 设计定位

Atoms Next 内核的定位是**小内核、强状态、重证据**：

- Runner 负责单轮内的 LLM↔工具循环与收敛，不承载行业业务推断。
- Context 负责从事实源重建足够上下文，不把完整世界状态塞进 prompt。
- Tool Runtime 负责确定性状态转移、审批、沙箱与审计，不内置客户规则。
- Plan 负责防漂移与可接力，是任务运行态导航系统。
- Workflow 负责承接确定性、长耗时、可复用的批处理复杂度。

这意味着内核越稳定越好，业务能力应通过 `ATOMS.md`、`atoms/skills/`、`atoms/memory/`、`products/` 与 Workflow Package 外化。

---

## 总览：组件关系

```mermaid
flowchart TB
  subgraph entry["入口"]
    HTTP["main.py / API"]
    RQ["RunQueue\n(FIFO per run)"]
  end

  subgraph kernel["内核（agentbase + context）"]
    RC["run_chat_turn_async\n→ await _run_chat_turn"]
    ASM["assemble_context"]
    LLM["LLMClient.chat_stream_async\n(AsyncOpenAI)"]
    TR["ToolRuntime.execute_async\n(→ to_thread execute)"]
    REG["system_tools()\nregistry.py"]
  end

  subgraph persist["持久化 SQLite"]
    T["turns"]
    P["parts"]
    E["events(seq)"]
    TA["tool_approvals"]
  end

  subgraph bus["事件"]
    EB["EventBus\nDB-first publish"]
    SSE["SSE 订阅 / 回放"]
  end

  HTTP --> RC
  RQ --> RC
  RC --> ASM
  ASM --> T
  ASM --> P
  RC --> LLM
  LLM --> REG
  RC --> TR
  TR --> T
  TR --> P
  TR --> TA
  RC --> EB
  TR --> EB
  EB --> E
  EB --> SSE
```

---

## 1. 内核边界

| 层次 | 职责 | 主要代码位置 |
|------|------|----------------|
| **Runner** | 单用户轮次内的 LLM↔工具循环；创建 assistant turn；写入 parts；并发分批执行工具；处理挂起/中断/步数上限 | `backend/app/agentbase/runner.py` |
| **Tool 注册表** | OpenAI 兼容的 `tools` 列表；`x_parallel_safe` 元数据 | `backend/app/agentbase/tools/registry.py` |
| **Tool 运行时** | Path Jail、具体工具实现、审批提案（`ApprovalSuspended`）、审计事件 | `backend/app/agentbase/tools/runtime.py` |
| **上下文组装** | 从 turns/parts 重建发给模型的 messages；注入 system prompt、ATOMS 锚点、计划态、compact 摘要；清洗孤儿 tool 序列 | `backend/app/context/assembler.py` |
| **持久化** | `turns` / `parts` 表为 canonical transcript；`events` 为 DB-first 事件流 | `backend/app/db/schema.sql`，`backend/app/db/store.py` |
| **事件总线** | `publish` 先写库再推实时订阅（SSE 可 `since_seq` 回放） | `backend/app/events/bus.py` |
| **取消** | `threading.Event` + `asyncio.Event`（`wait_cancel`）；子进程注册、`stream` closer；与 DB `request_run_cancel` 配合 | `backend/app/agentbase/cancel_guard.py` |
| **运行队列** | 同一 `(project_id, run_id)` 下用户输入 FIFO；专用线程上的 asyncio loop，`async` worker 串行 drain；`schedule_coroutine` 将其它入口（如审批恢复）投递到**同一 loop** | `backend/app/agentbase/run_queue.py` |

内核 **不** 在前端；前端通过 SSE 与 turns API 与 **同一 DB + 事件流** 对齐。

---

## 2. 核心数据模型：Turn / Part

升级后的最小语义单位是 **用户轮** 与 **助手轮**；助手轮内按 `part_seq` 排列 **parts**。

### 2.1 一条 Thread 上的时间线（示意）

```text
时间 →
┌─────────────┐   ┌──────────────────────────────────────┐   ┌─────────────┐
│  user turn  │   │        assistant turn (一次 run)      │   │  user turn  │
│  (用户输入)  │   │  reasoning → text → tool_call×N → …   │   │  (下一条)    │
└─────────────┘   └──────────────────────────────────────┘   └─────────────┘
       ↑                         ↑
  anchor_turn_id            同一 turn 内共 batch_id
```

### 2.2 表字段要点

| 表 | 关键字段 | 含义 |
|----|----------|------|
| **turns** | `role` | `user` / `assistant` / `system` |
| | `anchor_turn_id` | 助手轮指向其应答的 **用户 turn** |
| | `status` | 如 `streaming`、`done`、`awaiting_approval`、`interrupted`、`error` |
| | `finish_reason` | 如 `done`、`approval_required`、`waiting_for_plan_confirm`、`tool_limit_reached` |
| **parts** | `type` | `reasoning` / `text` / `tool_call` / `control_notice` / … |
| | `step_id` / `batch_id` | 同一 LLM 步、同一批 tool_calls 分组 |
| | `tool_call_id` / `call_index` | 与模型返回的调用顺序对齐 |
| | `state_json` | 工具状态机：`running` → `done` / `error` / `approval_required` 等 |

### 2.3 一次「模型输出工具」在 DB 中的形状

| 步骤 | Runner 行为 |
|------|-------------|
| 1 | 在同一 **assistant turn** 下，为每个 tool call 建一个 `tool_call` part，**共享** `batch_id` 与同一 `step_id` |
| 2 | 执行后更新 `state_json`（含 `result` / 错误 / 审批态） |
| 3 | `assemble_context` 按 `batch_id` 还原为 `assistant + tool_calls` + 多条 `tool` message |

---

## 3. 入口与并发模型

### 3.1 `run_chat_turn` / `run_chat_turn_async` 如何被调度

```mermaid
flowchart TD
  A["run_chat_turn(...)"] --> B{"当前线程里\n已有 asyncio\nrunning loop?"}
  B -->|否| C["asyncio.run(run_chat_turn_async)\n阻塞到结束"]
  B -->|是| D["返回 coroutine\n由调用方 await"]
  C --> E["await _run_chat_turn\n(async 主循环)"]
  D --> E
```

| 场景 | 行为 |
|------|------|
| 同步上下文（无 loop） | `asyncio.run(run_chat_turn_async(...))`，**阻塞**直到本轮助手跑完 |
| 已有 loop（如 `RunQueue` worker） | `run_chat_turn(...)` 返回 **awaitable**，由上层 `await` |
| 审批通过后恢复 | `main.py` 使用 `run_queue.schedule_coroutine(run_chat_turn_async(...))`，在 **与队列相同的** event loop 上执行，避免 `asyncio.run` 新建 loop，并与 `_async_lock_for_run` 一致 |

**实现要点**：`run_chat_turn_async` 内部 **`await _run_chat_turn(...)`**，不再通过 `asyncio.to_thread` 包一层同步内核。

### 3.2 并发与队列（对照表）

| 机制 | 作用 |
|------|------|
| `_async_lock_for_run(project_id, run_id)` | 当前 **event loop** 上 per-run 的 **`asyncio.Lock`**（按 loop 分桶）；同一 run 上 assistant 流式 + 工具写库 **await 路径**互斥 |
| `RunQueue` | 同一 run 上 **多条用户输入** FIFO；**出队**才落库 user turn 并调 `run_chat_turn` → 内部 `await run_chat_turn_async` |
| 专用 asyncio 线程 | `RunQueue` 在独立线程里 `run_forever()`，`_worker` / `_execute_item` 在该 loop 上 `await` |
| `schedule_coroutine(coro)` | `asyncio.run_coroutine_threadsafe(coro, queue_loop)`，返回 `concurrent.futures.Future`（底层对应 asyncio 对 worker 协程的调度） |

**Stop（用户中断）**：`POST .../stop` 除内存取消外，会写入 **control `turn` + `control_notice` part**（可审计），Runner 侧亦可将中断写进助手轮；详见 `main.py` 与 runner 中断路径。

---

## 4. Agentic 主循环（Runner 内）

下列顺序与 `runner._run_chat_turn`（async）一致。

### 4.1 主流程（总图）

```mermaid
flowchart TD
  START([开始: 创建 assistant turn]) --> SR{Smart Resume\n仍有未结审批?}
  SR -->|是| END1([结束: 占位 turn 收尾\n避免重复跑])
  SR -->|否| AC[assemble_context]
  AC --> CT{token 超阈值?}
  CT -->|是| CP[自动 CompactContext]
  CP --> AC
  CT -->|否| LOOP["步进循环\nmax_steps=24"]

  LOOP --> LLM[chat_stream_async + tools]
  LLM --> TC{本轮有 tool_calls?}
  TC -->|否| FIN([收尾: done / limit notice])
  TC -->|是| BAT[按 x_parallel_safe 分批执行]
  BAT --> SUS{ApprovalSuspended\n或计划待确认?}
  SUS -->|挂起| END2([awaiting_approval /\nwaiting_for_plan_confirm])
  SUS -->|继续| CHK{tool-only\n超阈值?}
  CHK -->|是| WRAP[无工具 checkpoint 总结]
  WRAP --> LOOP
  CHK -->|否| LOOP

  FIN --> NAMING[可选 maybe_schedule_naming]
```

### 4.2 创建助手轮与 Smart Resume

| 阶段 | 行为 |
|------|------|
| 创建 | `create_turn(..., status="streaming")`，`turn_started` |
| 重试 | 若带 `retry_supersedes_turn_id`，旧 turn `supersede`，`turn_superseded` |
| Smart Resume | 若 DB 里**最新助手轮**按 `batch_id` 分组后，仍存在**未终态**的 `tool_call` part（如 `running`、`waiting_human`、`approval_required` 且审批行仍为 pending/approved/executing 等）→ **不再开新占位 assistant turn**，本轮立即结束 |

### 4.3 上下文与 Compact

| 项目 | 说明 |
|------|------|
| 锚点 | `user_turn_id`：history 包含从该 **用户 turn** 起直到 **下一用户 turn 前** 的所有助手内容（含审批恢复后的多段） |
| Compact | 估计 token > `compact_trigger_tokens` 时循环执行 `CompactContext`，受 `compact_max_per_turn` 限制 |

### 4.4 单步 LLM 内部（简化）

| 序号 | 动作 |
|------|------|
| 1 | 关闭上一轮 text part → `chat_stream_async(messages, tools)`（`async for` 消费流；`final_response` 汇总最终 `tool_calls`/usage） |
| 2 | 流式写入 `reasoning` / `text` parts，转发 `part_delta`（心跳日志为 asyncio task，首 token 后取消） |
| 3 | `publish_llm_interaction` 审计 |
| 4 | 若有 `tool_calls`：写内存 assistant 行 + 建 `tool_call` parts → **按 `x_parallel_safe` 分批** → `await execute_async` / `asyncio.gather` → 追加 `tool` 行并更新 `state_json` |
| 5 | 无 `tool_calls` → 跳出步进循环 |
| 6 | **Tool-only checkpoint**：连续只有工具、无用户可见正文，且次数或耗时超阈值 → 额外一轮 **禁止工具** 的 `chat_stream_async`，强制中文短总结 |

| 常量（代码内） | 含义 |
|----------------|------|
| `max_steps = 24` | 单轮用户输入下 LLM 步数上限 |
| checkpoint | 仅 tool、无正文时：约 **8 次**调用或 **20s** 触发阶段总结（见 `runner` 内阈值） |

---

## 5. 工具分批与 `x_parallel_safe`

### 5.1 系统工具与并行标记（实现现状）

| 工具 | `x_parallel_safe`（实现） | 典型执行方式 |
|------|---------------------------|--------------|
| ListDir / ReadFile / Grep | ✅ `true` | 连续 safe 段可合并；批内 `asyncio.gather` + `execute_async` |
| CheckPlan | ✅ `true` | 只读计划态，可并行 |
| CompactContext | ❌ | 顺序 |
| WriteFile / SearchReplace / Bash | ❌ | 顺序；常触发审批 |
| AnalyzeImage / CreatePlan / UpdatePlan / FinishPlan / TriggerWorkflow 等 | ❌ | 顺序或副作用工具 |

> 全部系统工具均经 **`_tool_schema(..., parallel_safe=...)`** 注册；`assert_system_tools_have_parallel_metadata()` 保证每条含 `x_parallel_safe`，Runner **只读该字段** 做分批，不在 runtime 按工具名猜并行策略。

### 5.2 分批算法（示意）

假设模型依次请求：`ReadFile` → `ReadFile` → `WriteFile` → `ReadFile`

```text
tool_calls 顺序:  [R1][R2][W][R3]
                    └── batch A ──┘  batch B   batch C
并行性:            并行(≥2 且全 safe)   顺序        顺序
```

| 规则 | 说明 |
|------|------|
| 扫描顺序 | 严格按模型返回的 `tool_calls` 顺序 |
| 合并 | **连续**的 parallel_safe 合并为一批 |
| 切批 | 遇到第一个 non-safe，**新起一批** |
| 并行条件 | 该批 `len>1` 且 **全部为 safe** → `asyncio.gather` 调度多个 `execute_async`（内部 `to_thread` 调同步 `execute`），结果按 `call_index` 排序写回 messages / parts |
| 顺序路径 | `await execute_async`；捕获 `ApprovalSuspended`；并行路径里异常 → 结构化 `ok: false` |

```mermaid
flowchart LR
  subgraph batchA["Batch A (safe×2)"]
    R1[ReadFile]
    R2[ReadFile]
  end
  subgraph batchB["Batch B (unsafe)"]
    W[WriteFile]
  end
  subgraph batchC["Batch C (safe×1)"]
    R3[ReadFile]
  end
  batchA -->|asyncio.gather| batchB -->|顺序 await| batchC
```

**设计意图**：读多场景提吞吐；写、Shell、计划、工作流等默认顺序，降低竞态。

---

## 6. ToolRuntime 与审批

| 能力 | 行为 |
|------|------|
| 同步入口 | `execute(...)`：实际工具逻辑、Path Jail、审计（Runner 批外或 `to_thread` 路径仍走此实现） |
| 异步入口 | `execute_async(...)`：`await asyncio.to_thread(self.execute, ...)`，供 Runner 在 **async** 主循环里 `await` / `gather` |
| 审计事件 | `tool_call_started` → 成功 `tool_call_result` / 失败 `tool_call_failed` |
| Path Jail | `resolve_path`：工作区根为牢笼，禁 `..`、`~` |
| 审批类工具 | 先写 `tool_approvals`，再抛 **`ApprovalSuspended`** → turn `awaiting_approval`，run `awaiting_approval`，并关联 `turn_id` / `part_id` |
| TriggerWorkflow | 打包 workspace workflow → **LaunchPad** 同步执行 |

---

## 7. 上下文组装（`assemble_context`）

```mermaid
flowchart LR
  subgraph inputs["输入"]
    TURNS["turns + parts"]
    ATOMS["ATOMS.md 锚点"]
    PLAN["活跃计划摘要"]
    SUMM["conversation_summary"]
  end

  subgraph build["组装"]
    SYS["system:\nget_system_prompt + 注入"]
    HIST["history:\nbatch_id 分组还原"]
    SAN["_sanitize_tool_sequences"]
  end

  subgraph out["输出"]
    MSG["messages[] → LLM"]
    MAN["context_manifest"]
  end

  TURNS --> HIST
  ATOMS --> SYS
  PLAN --> SYS
  SUMM --> SYS
  SYS --> MSG
  HIST --> SAN --> MSG
```

| 规则 | 说明 |
|------|------|
| tool 结果回灌 | 仅 `status ∈ {done, error, rejected}` 且 `result` 存在时，才把结果拼进发给模型的 history |
| 清洗 | `_sanitize_tool_sequences` 去掉孤儿 `tool`、断裂的 `tool_calls` 链 |

---

## 8. 计划（Plan）工具与 Runner

| 触发 | Runner 行为 |
|------|-------------|
| `CreatePlan` 成功且计划 **未确认** | 可写 `control_notice`，`finish_reason = waiting_for_plan_confirm`，**提前 return** |
| 与审批区别 | 计划确认是产品态；审批是 `tool_approvals` 流 |

---

## 9. 事件与可观测性

### 9.1 EventBus：先落库、再推送

```mermaid
sequenceDiagram
  participant R as Runner / ToolRuntime
  participant EB as EventBus
  participant DB as SQLite events
  participant SSE as 订阅者

  R->>EB: publish(kind, payload)
  EB->>DB: append_event → seq
  EB->>SSE: 实时队列（若满则丢实时，回放仍可查库）
  Note over SSE: 先 since_seq 回放，再订阅
```

### 9.2 常见 `kind`（节选）

| 类别 | kind 示例 |
|------|-----------|
| Run | `run_status_changed` |
| Turn | `turn_started`、`turn_finished`、`turn_superseded` |
| Part | `part_added`、`part_delta`、`part_finished`、`part_state_changed` |
| Tool | `tool_call_started`、`tool_call_result`、`tool_call_failed`（及 LLM 侧转发的流式事件） |
| 队列 | `run_queue_updated` |
| 审计 | `publish_llm_interaction`（独立链路，非 EventBus kind 列表必需项） |

---

## 10. 相关文件索引

| 文件 | 说明 |
|------|------|
| `backend/app/agentbase/runner.py` | 主循环、分批、compact、中断与 limit |
| `backend/app/agentbase/tools/registry.py` | 系统工具列表与 `x_parallel_safe` |
| `backend/app/agentbase/tools/runtime.py` | 工具实现、审批、审计 |
| `backend/app/context/assembler.py` | turns/parts → messages |
| `backend/app/agentbase/run_queue.py` | 每 run 队列、async worker、`schedule_coroutine` |
| `backend/app/agentbase/cancel_guard.py` | 取消事件、子进程与流 closer |
| `backend/app/llm/client.py` | `chat_stream`（同步）/ `chat_stream_async`（`AsyncOpenAI` 流式） |
| `backend/app/main.py` | `/stop` 写入 control turn；审批 API 中 `schedule_coroutine(run_chat_turn_async)` 恢复 |
| `backend/app/db/store.py` | turns/parts 等持久化 API |
| `backend/app/events/bus.py` | DB-first 事件总线 |
| `backend/app/db/schema.sql` | `turns` / `parts` / `events` / `tool_approvals` |

---

## 11. 小结

| 支柱 | 一句话 |
|------|--------|
| Transcript | **turns + parts** 为真相；`batch_id` / `call_index` 对齐模型与回放 |
| 循环 | **`async` Runner**（`await _run_chat_turn`）+ `asyncio.Lock` 单 run 互斥 + 最多 24 步 LLM + tool-only checkpoint |
| LLM | **`chat_stream_async`** 与工具、resume 同属一条 async flow（无「同步流 + 辅助线程拉取」主路径） |
| 并发 | **仅 `x_parallel_safe` 连续段**可批内 `gather`；写回顺序仍按 `call_index` |
| 人机 | **审批**（`ApprovalSuspended`）与 **计划待确认** 可挂起 run；恢复与队列共 **loop** |
| 可观测 | **events 表 seq** + SSE；LLM 调用单独审计 |

扩展新系统工具时：同步改 **`registry.py`**、**runtime 语义** 与 **assembler 对 `state_json` 的假设**，避免并行与写冲突不一致。
