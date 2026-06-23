# Atoms-next 架构升级方案：Thread & Tool 的工业级落地

本方案不再把目标定义为“做一个抽象上最简的 Agent runtime”，而是定义为：

**在 Claude Code 级别的体验成熟度之上，结合 Atoms-next 已有的 DB-first、审批流、Execution Log、RunQueue 等优势，构建一个真正长期主义的 Agent OS。**

它承接最新的 `AGENT_ARCHITECTURE_DESIGN.md`，但不是重复该文档，而是把设计哲学翻译成 **可落地的系统升级方案**。

---

## 1. 先定义全场景：这套系统必须统一覆盖什么？

升级方案必须先面向完整场景集合，而不是围绕某一个 demo 流程做局部最优。最终运行时必须统一覆盖：

1. **极速单轮问答**
   - 用户发一句话，模型直接回复，零工具或极少工具，延迟优先。
2. **广度并发探索**
   - 在多个目录/文件上并行 Grep、Glob、Read，尽快收集上下文。
3. **深度长任务**
   - 一个任务会持续数十秒到数分钟，用户希望它在后台继续跑，自己还能继续和主线程交互。
4. **树状任务委派**
   - 主线程把一部分工作交给子线程，例如 research、review、test、bash 执行。
5. **人类介入**
   - 包括两类完全不同但底层统一的暂停：
   - 审批高风险动作
   - 回答业务问题 / 做选择
6. **重试 / 覆盖式回答**
   - retry 不是新对话，而是“以同一个 user anchor 重新生成 assistant 版本”。
7. **Stop / Interrupt**
   - 可以在 LLM streaming、中间工具执行、审批挂起、后台运行、orphan 恢复后等任意阶段安全停止。
8. **断线重连 / 多端观察**
   - UI 刷新、多端同时观看、展开子线程卡片，都能靠 DB replay 恢复完整状态。
9. **崩溃恢复 / orphan 修复**
   - 服务重启、容器被杀、长任务丢失内存态后，系统仍能根据 DB 真相恢复或补齐闭环。
10. **未来扩展**
   - 支持更多 agent_type、remote execution、fork speculation、长期后台任务，而无需推翻主循环。

---

## 2. 核心设计哲学：极简内核 + 工业级约束

- **极简内核 (The Core)**：系统底层只保留三个一等概念：
  - `Thread`
  - `Tool`
  - `Runner Loop`
- **工业级约束 (The Constraints)**：所有产品能力都必须服从以下约束：
  - **DB-first 真相源**：UI、恢复、重放一律以 DB 为准，而不是以内存态为准。
  - **单 Thread 严格互斥**：同一 thread 任意时刻只能有一个 active turn 在推进。
  - **安全并行而非无脑并行**：让模型决定“要不要并发调用多个工具”，让 runtime 决定“这批工具能否安全并发落地”。
  - **挂起是正式状态，不是异常分支**：approval、ask_user、partial batch blocked、child waiting 都必须能落库、恢复、重放。
  - **子任务只是 Tool，不是特殊 runtime 分支**：主线程和子线程共享同一套 loop，只是 prompt、tools、visibility 不同。
  - **可观测性是协议，不是调试附加物**：chat stream、tool trace、execution log、child timeline 都必须天然可重放。

这一点和最新设计文档完全一致，但这里更进一步吸收 Claude Code 的成熟实践：**要追求好的体验，不能只讲概念优雅，还必须把 async 生命周期、后台任务、状态隔离、缓存友好、通知与 resume 语义一起设计完整。**

---

## 3. 核心实体升级：从单线 Run 到 Thread 树

当前 Atoms-next 的 `Run` 仍然是最重要的用户主线程实体，但升级后它要被提升为更通用的 **Thread Runtime**。

### 3.1 保留 `Run` 名称，提升其运行时语义

为了兼容现有代码与产品语言，可以继续沿用 `Run` 命名，但在架构上明确：

- 一个 `Run` 就是一个 `Thread`
- `Run` 可以有 `parent_run_id`
- `Run` 可以被某个 `parent_tool_call_id` 产生
- 未来 UI 可以继续把主线程叫 run，把子线程叫 child run / thread，不强制一次性全量重命名

这样既保留现有系统心智，也为树状结构建立统一抽象。

### 3.2 主 Thread 与 RunQueue 的保留
- **现状保留**：用户的输入依然通过 `RunQueue` 进入主 Thread。`RunQueue` 提供的 `queued` 状态、`retry` 覆盖（`supersedes`）机制极其优秀，完美解决了用户连续输入和重新生成的并发冲突。
- **升级点**：主 Thread 的 Worker 从 `threading.Thread` 迁移为 **`asyncio` 协程**，大幅降低系统开销。
- **关键原则**：`RunQueue` 不是“兼容历史的遗留件”，而是长期保留的正式组件。因为在真实 IDE 体验中，用户一定会在 agent 忙时继续输入、retry、stop、resume。

### 3.3 子 Agent 降维为 `delegate_task` Tool
- **新增机制**：引入系统级工具 `delegate_task(prompt: str, agent_type: str, background: bool = false, summary_mode: str = "final")`。
- **执行逻辑**：
  1. 主 Thread 的 LLM 决定调用 `delegate_task`。
  2. 框架拦截调用，在 DB 中创建一个新的 `Run`（即子 Thread），记录 `parent_run_id` 和 `parent_tool_call_id`。
  3. 框架为新 Thread 绑定对应的 `agent_type`：
     - system prompt
     - tool allowlist
     - 是否只读
     - 是否允许继续委派
  4. 若 `background=false`，主 Thread `await` 该 child 结束，并把 child 最终总结作为 `tool_result` 返回。
  5. 若 `background=true`，则 child 提交到后台执行，主 Thread 立即收到 `async_launched` 型结果，不被阻塞。
- **UI 呈现**：
  - `tool_call_started(delegate_task)` 渲染一个“子任务卡片”
  - 卡片展开即订阅 child run 的 SSE / execution log
  - 对用户来说，子线程是透明可观察的，不是黑箱

### 3.4 子线程不应是“新的调度体系”

这里要明确吸收 Claude Code 的一个核心优点：

- 不要为了 subagent 再造一套 headless runtime
- 不要引入专门的 `SubagentScheduler`
- 不要把 parent / child 合并成复杂消息树

最终设计应坚持：

- **child thread 与 main thread 跑的是同一套 Runner.loop**
- 差异只体现在：
  - `system_prompt`
  - `tool set`
  - `visibility / UI attach`
  - `resume / notification` 策略

---

## 4. 执行引擎升级：异步化、安全分批与后台生命周期

当前 `runner.py` 使用同步 `for tc in tool_calls` 顺序执行工具。升级后，将全面拥抱异步并发，但不是“全量 gather”，而是 **Claude Code 风格的安全分批执行**。

### 4.1 协程化 Runner Loop
将 `run_chat_turn` 重写为 `async def run_chat_turn_async`。
- **并发锁**：使用 `asyncio.Lock` 替代 `threading.Lock`，确保同一个 Thread 绝对单线程步进。
- **全局背压**：引入 `asyncio.Semaphore` 限制全局并发的 LLM 请求数，防止 API 速率超限。
- **无状态恢复点**：每次从 DB 组装上下文再继续，而不是依赖某个长寿命 Python 对象里残存的临时字段。

### 4.2 原生 `parallel_tool_calls` + `parallel_safe` 安全分批
当 LLM 在一个 Turn 中输出多个 Tool Calls 时：
```python
# 升级前：顺序执行
for tc in tool_calls:
    execute_tool(tc)

# 升级后：按批次并发
batches = partition_tool_calls(tool_calls, by="parallel_safe")
for batch in batches:
    if batch.parallel_safe:
        results.extend(await asyncio.gather(*[
            tool_runtime.execute_async(tc) for tc in batch.calls
        ]))
    else:
        for tc in batch.calls:
            results.append(await tool_runtime.execute_async(tc))
```

### 4.3 为什么必须是“安全分批”

如果无脑 `gather(*tool_calls)`，会立刻撞上真实系统中的问题：

- `WriteFile` / `SearchReplace` / `Bash` 可能触发 approval
- 同一批次中一部分工具完成，一部分挂起
- 某些工具天然有顺序依赖
- plan / state mutation 类工具不适合并发

因此最终原则是：

- **让模型决定是否提出多个 tool_call**
- **让 runtime 依据工具元数据决定怎么执行**

建议工具 schema 新增：

- `parallel_safe: bool`
- `suspendable: bool`
- `interrupt_behavior: cancel | block`
- `side_effect_level: read | write | external`

### 4.4 后台生命周期：不是只把 loop 扔进 `create_task`

要获得接近 Claude Code 的体验，后台任务必须是正式生命周期，而不是“偷偷起个协程”：

1. child / background run 创建时立即落库，生成稳定 `run_id`
2. 输出文件、execution log、event stream、status 都必须立刻可见
3. 前台返回 `async_launched`
4. 后台完成时写最终状态，并通过 event / notification 推送
5. 后台失败、取消、orphan 恢复都必须写成可 replay 的历史事实

换句话说，**后台任务是产品对象，不只是实现细节。**

---

## 5. 人机交互 (HITL) 的统一抽象

Atoms-next 目前拥有非常优秀的 `ApprovalSuspended` 审批流。升级时不应破坏它，而是把它提升为更通用的“挂起工具协议”，并补齐“对话式询问”的短板。

### 5.1 保留并强化：安全审批流 (Security Approval)
- **机制**：当调用 `Bash`, `WriteFile`, `SearchReplace` 时，`ToolRuntime` 抛出 `ApprovalSuspended` 异常。
- **流程**：Runner 捕获异常 $\rightarrow$ 记录 `tool_trace(status=approval_required)` $\rightarrow$ 状态机切入 `awaiting_approval` $\rightarrow$ 挂起协程。
- **恢复**：用户在 UI 点击“批准”，API 写入 `tool_result`，触发 `RunQueue` 或直接唤醒 Runner 的 Smart Resume 继续执行。

### 5.2 新增：人类作为工具 (Human as a Tool)
- **机制**：新增工具 `ask_user(prompt: str, options: list[str] = None)`。
- **场景**：当 LLM 对需求有疑问，或需要用户做选择时调用。
- **流程**：同样抛出类似 `HumanInputRequired` 的信号 $\rightarrow$ 状态机切入 `waiting_human` $\rightarrow$ 前端弹出输入框/选择框 $\rightarrow$ 用户提交后作为 `tool_result` 唤醒协程。
- **优雅之处**：无论是“审批高危操作”还是“回答业务问题”，在底层都是**“Tool 执行被挂起 $\rightarrow$ 等待外部输入 $\rightarrow$ 作为 Tool Result 恢复”**的标准范式。

### 5.3 统一底层，不统一产品语义

这里要坚持一个关键设计边界：

- approval 和 ask_user 在 runtime 底层应该统一
- 但在产品语义上绝不能混为一谈

因此必须明确保留两类等待：

- `awaiting_approval`
- `waiting_human`

前端也必须分成两类卡片，而不是都抽象成一个通用 modal。

---

## 6. 状态机与可靠性保障

结合 Atoms-next 的 DB-first 设计，状态机将更加健壮。

### 6.1 极简状态机
- `idle`：空闲，队列为空。
- `queued`：队列中有任务等待。
- `running`：正在执行（Thinking 或 Acting）。
- `awaiting_approval` / `waiting_human`：工具执行挂起，等待人类介入。
- `error` / `interrupted`：异常或被用户手动 Cancel。

### 6.2 Smart Resume (智能断点续传)
- **现状保留**：当前的 `_smart_resume_dangling` 逻辑极其优秀。
- **升级适配**：在异步并发场景下，如果 3 个并发 Tool 中有 1 个抛出了 `ApprovalSuspended`，另外 2 个正常完成。DB 中会记录 2 个 `tool_result` 和 1 个 `approval_required`。
- **恢复逻辑**：当审批通过后，Smart Resume 扫描 DB，发现该批次的所有 Tool 都有了 Result，直接将完整的 `tool_calls` 和对应的 `tool_result` 组装进 Context，发起下一次 LLM 请求。**完美解决了并发工具的部分挂起问题。**

### 6.3 Prompt Cache 与上下文稳定性

Claude Code 给我们的一个重要启发是：**好的架构不只追求正确，也追求 token 与延迟效率。**

Atoms-next 升级时应补上以下原则：

- 子线程尽量复用父线程已经稳定的上下文前缀
- 恢复时优先复用 DB 中已存在的 tool plan / tool result，而不是让 LLM 重新生成
- 对于同源分叉任务，应尽量让 system prompt / tools / history prefix 保持稳定，避免无意义 cache miss

这并不意味着第一阶段就要完整实现 Claude Code 的 fork 占位符策略，但架构必须为此预留空间：

- step / tool_batch 必须有稳定边界
- tool_result replacement 必须可重建
- child thread 的上下文组装应支持未来做 prefix reuse

### 6.4 状态隔离与副作用收敛

当多个 run / child run 并发运行时，必须明确区分：

- **会话私有状态**
  - 当前上下文组装缓存
  - file read cache
  - in-memory progress tracker
- **根级共享状态**
  - subprocess registry
  - cancellation registry
  - notification / event publishing
  - task visibility

最终原则：

- 子线程默认不能直接修改父线程 UI 态
- 但子线程产生的底层副作用必须能被根系统统一清理和观测

### 6.5 优雅中断 (Graceful Cancel)
- 当用户触发 Stop 时，除了当前的 `cancel_guard` 机制，在退出 Loop 前，向 DB 强行插入一条 `[System: User interrupted the execution]` 的隐式消息。
- 这样下次用户输入时，LLM 能从 Context 中感知到上一次是被打断的，避免上下文逻辑断层。

---

## 7. 完整工作流伪代码 (The Async Loop)

```python
async def run_thread_loop(project_id: str, run_id: str):
    async with get_run_lock(run_id):
        # 1. Smart Resume 检查
        if await check_dangling_tools_and_wait(run_id):
            return # 存在未完成的审批/询问，直接挂起

        while True:
            # 2. 组装上下文 (保留现有的 assemble_context)
            context = await assemble_context(project_id, run_id)
            
            # 3. 调用 LLM (流式输出，发布 SSE 事件)
            response = await llm.chat_stream_async(context)
            
            # 4. 解析结果
            if not response.tool_calls:
                break # 纯文本回复，本轮结束
                
            # 5. 并发执行 Tools
            tasks = []
            for tc in response.tool_calls:
                # delegate_task, read_file, bash 等都在这里执行
                tasks.append(tool_runtime.execute_async(tc))
                
            try:
                # 真正的并行执行
                results = await asyncio.gather(*tasks)
                
                # 6. 写入结果并继续循环
                await db_store.save_tool_results(results)
                
            except ApprovalSuspended as e:
                # 7a. 触发审批流，挂起当前 Thread
                await db_store.set_status(run_id, "awaiting_approval")
                return 
            except HumanInputRequired as e:
                # 7b. 触发询问用户，挂起当前 Thread
                await db_store.set_status(run_id, "waiting_human")
                return
```

---

## 8. 演进路线图 (Migration Path)

为了平滑升级，同时不丢失现有系统的可靠性资产，建议分四个阶段推进：

- **Phase 1: Async Foundation**
  - 将 `runner.py` 和 `ToolRuntime` 改造为 `asyncio` 驱动。
  - 用 `asyncio.Lock` / `asyncio.Semaphore` 替换核心执行锁与全局背压控制。
  - 为工具 schema 增加 `parallel_safe`，把“全量 gather”升级为“安全分批执行”。
  - 引入 `batch_id`，将 Smart Resume 从单 tool_call 闭合升级为批次级闭合判定。
  - `cancel_guard` 同时支持 asyncio 语义。
  - Stop 时向 DB 注入 system interrupt message，保证上下文连续性。

- **Phase 2: Thread Tree & `delegate_task`**
  - schema 增加 `parent_run_id` / `parent_tool_call_id`。
  - 实现 `delegate_task` 工具，创建 child run，并先支持同步 await 模式。
  - 补齐 child cancel propagation、orphan tree recovery、child result 回灌。
  - 前端支持通过子任务卡片展开 child timeline / SSE。

- **Phase 3: HITL Completion**
  - 实现 `ask_user` 工具。
  - 增加 `/human_answer` 之类的正式回答接口，区分“回答挂起问题”和“新增普通输入”。
  - 增加 `tool_call_waiting_human` 等事件。
  - 前端统一底层协议，但保留审批卡片与提问卡片的独立交互。

- **Phase 4: Observability & Product Polish**
  - `execution_log` 支持聚合 child threads。
  - 标准化 progress 事件结构，支持 delegate_task 卡片展开。
  - 增加后台任务通知、子线程时间线、完成态总结等产品层体验。
  - 为未来 prompt cache / fork-friendly prefix 组装预留实现位点。

---

## 9. 关键 Corner Case 推演与最终设计约束

升级方案不能只在“理想 happy path”上成立，必须覆盖 Atoms-next 当前真实后端已经暴露出来的全部关键状态组合。下面基于 `backend` 的现有实现细节，给出最终必须满足的约束。

### 9.1 用户连续输入：运行中再次发消息

**现状优点**
- 当前 `RunQueue` 已很好地解决了该问题：新的用户输入不会打断当前执行，而是进入同一 `(project_id, run_id)` 的 FIFO 队列。
- 用户消息只在真正出队执行时才进入聊天流，避免“排队消息提前跳进聊天窗口”的错觉。

**升级要求**
- 必须保留 **RunQueue 语义**，即使底层执行引擎变成 `asyncio`。
- 队列中的每一项都必须有稳定 `message_id`，并支持：
  - 查询排队列表
  - 删除尚未执行的排队项
  - retry 项与普通 input 项共存

**最终规则**
- `queued` 不是一个临时 UI 幻象，而是正式状态。
- 单个 Thread 同时只允许一个 active turn；后续输入只能排队，不能抢占。

### 9.2 Stop：在不同阶段点击停止

当前实现已经证明，Stop 不只是“中断 LLM 输出”这么简单，而要覆盖多个物理阶段。

必须覆盖以下子场景：
- 正在等待首个 token 时 Stop
- 正在流式输出 text delta 时 Stop
- 正在执行 Bash 子进程时 Stop
- 处于 `awaiting_approval` 的 run 点击 Stop
- run 实际已经是 orphan，但前端还显示 running 时点击 Stop
- Stop 后用户立即再次发送新输入

**现状优点**
- `cancel_guard` 同时保存：
  - cancel flag
  - 活跃 subprocess 集合
  - provider stream closer
- `/stop` 不仅打 cancel flag，还会直接把 run 状态落成 `interrupted`，这对 orphan run 非常关键。

**升级要求**
- 保留“双层取消”：
  1. **持久层 cancel**：DB 里有 cancel/intended interrupt 事实；
  2. **低延迟 cancel**：内存态 signal/abort controller 立即打断正在运行的流或 subprocess。
- Stop 后必须允许新输入立即进入队列，而不是卡死在不可恢复状态。

**最终规则**
- Stop 是一个**状态写入 + 执行打断**的复合操作，不是单纯发信号。
- 任意 Stop 完成后，run 最终必须收敛到 `interrupted` 或可重新接收输入的状态，不能停留在幽灵 `running`。

### 9.3 Retry：不是新输入，而是“替换上一版 assistant”

当前 Atoms-next 的 retry 语义非常宝贵，必须完整保留。

**现状优点**
- retry 不新增 user message，而是重用 anchor user message。
- 旧 assistant 通过 `superseded_by / supersedes` 被替换，默认视图只显示最新版本。

**升级要求**
- 即使未来引入子 Thread / `delegate_task`，retry 依然要保持：
  - 语义上是“重做上一次回答”
  - 视觉上只呈现最新 assistant 文本
  - 审计上保留旧消息，不物理删除

**最终规则**
- retry 必须继续作为 `RunQueue` 的一种特殊 item，而不是简单重新调用 LLM。
- `supersede` 关系保留为消息层的一等机制。

### 9.4 Approval：批准、拒绝、重复提交、并发提交

审批流是 Atoms-next 最独特的资产之一，升级方案必须把它上升为正式的运行时协议。

必须覆盖以下子场景：
- 同一审批被双击批准
- 一个审批先 approve 后再次 approve
- 一个审批先 reject 后再次 reject
- 同一审批被两个客户端同时操作
- 审批通过后自动恢复
- 审批拒绝后不自动恢复，而是回到用户可介入态

**现状优点**
- approve 已经是幂等的；
- reject 会写入 `tool_result` 供 LLM replay；
- approve 会自动后台 resume；
- reject 不自动 resume，而是切回 `idle` 等待用户下一步指令。

**升级要求**
- 审批记录必须具有明确状态机：`pending -> approved/executed/rejected`。
- 对同一个 `approval_id` 的重复提交必须幂等。
- 审批 API 必须是**事实提交 API**，不是单纯“UI 回调”。

**最终规则**
- `approval` 是一类特殊的外部输入，其结果必须落成真正的 `tool_result`，而不是内存短路。
- **批准后自动恢复，拒绝后默认不恢复**，这一产品语义要保留。

### 9.5 悬空 tool_calls：恢复时绝不能重复执行

当前 `_smart_resume_dangling` 体现了一个很深刻的原则：**DB 事实优先于 LLM 重算**。

必须覆盖：
- assistant 已写入 `tool_calls`，但 tool 尚未执行
- tool 已执行一半，只有 trace，没有 result
- tool approval 已创建，但还未决策
- 用户又发了一条“继续”

**现状优点**
- 系统会先看 DB 中最近的 `tool_calls` 块是否已闭合，未闭合则优先等待或补齐，而不是再次请求 LLM。
- 这避免了重复创建 approval、重复执行写文件或 Bash。

**升级要求**
- 在并发 `parallel_tool_calls` 场景下，这个原则必须更严格：
  - 一批 tool call 中，任何一个尚未终结，都不能让该批次整体再次被 LLM 生成。
- 必须把 `tool batch` 当作一个逻辑原子块。

**最终规则**
- **LLM 只负责“提出工具计划”，DB 负责记录“哪些工具已经物理发生”。**
- 恢复时优先扫描 DB，而不是再次问模型“刚才你想做什么”。

### 9.6 并发工具中的部分挂起

升级到 `parallel_tool_calls` 后，最危险的不是并行本身，而是**一批并行工具有的完成、有的挂起**。

例如：
- `ReadFile(A)` 完成
- `ReadFile(B)` 完成
- `WriteFile(C)` 触发 approval

如果处理不好，会出现：
- 已完成结果丢失
- approval 恢复后重复跑 A/B
- 前端显示某些工具永远在 running

**最终设计**
- 一个 LLM step 中的 tool_calls 要引入 **批次号 `batch_id`**。
- 每个 tool_call 必须有明确终态：
  - `finished`
  - `error`
  - `approval_required`
  - `waiting_human`
  - `cancelled`
  - `planned`（尚未实际开始）
- 批次恢复条件：
  - 只有当该批次中的每个 tool_call 都进入终态，主 Loop 才能继续下一次 LLM 推理。

**最终规则**
- “部分完成 + 部分挂起”不是异常，而是正式支持的标准状态。
- Smart Resume 的输入单位应从“单个 tool_call”升级为“一个 step 的 tool batch”。

### 9.7 Orphan Run：进程重启 / 容器被杀

**现状优点**
- 启动时会自动把遗留 `running` 状态翻转为 `interrupted`。
- 也提供显式的恢复接口。

**升级要求**
- 子 Thread 引入后，orphan recovery 不能只恢复主 run，还必须恢复整个 Thread 树。
- 若 parent 正在等待 child 结果，而 child 变 orphan：
  - child 标记 `interrupted`
  - parent 对应的 `delegate_task` tool_call 应被补成一个 `tool_result(error=child_interrupted)`
  - parent 切回 `idle` 或 `error_waiting_user`

**最终规则**
- orphan recovery 不只是修正状态字段，还必须补足**可 replay 的历史闭环**。

### 9.8 执行日志与可观测性：必须是正式的系统接口

当前 `/execution_log` 与 `tool_stream` 已经非常接近理想中的 “Action Island / CrystalTrace”。

**现状优点**
- execution log 从 DB `events` 表聚合，而不是依赖内存态；
- 支持：
  - `tool_call_args_delta`
  - `tool_call_output`
  - `stdout/log`
  - `stderr`
  - `progress`
- 这说明你们已经有了“工具过程可追踪”的基础协议。

**升级要求**
- 未来任何长时任务，包括：
  - `delegate_task`
  - 数据导入
  - 索引构建
  - 代码扫描
  - ask_user 等待
  都必须能投影到统一 execution log。

**最终规则**
- `execution_log` 不是调试接口，而是正式产品面能力。
- 每一个 tool_call 必须天然支持：
  - 参数预览
  - 输出流
  - stderr
  - progress
  - 终态原因

### 9.9 SSE 断线重连与多端订阅

当前 `EventBus.subscribe(since_seq)` 已支持 replay，这个能力必须原封不动保留。

必须覆盖：
- 浏览器刷新
- 页面重新挂载
- 同一个 run 被多个客户端同时观看
- 用户先看主 run，再展开一个子 run 卡片

**最终规则**
- 任何 UI 都必须可以只靠 `run_id + since_seq` 进行完全恢复。
- 前端不得依赖“内存中的上一次事件对象”来还原执行状态。

### 9.10 Queue 删除与等待态冲突

必须定义清楚：
- 正在 `awaiting_approval` 时能否继续 enqueue 新输入
- 能否删除队列里尚未执行的输入
- `waiting_human` 时用户新输入是回答问题，还是新任务

**最终设计**
- `awaiting_approval` / `waiting_human` 状态下，允许继续 enqueue 普通输入，但默认不自动抢占当前挂起 turn。
- 对于 `ask_user` 这种明确等待回答的情况：
  - 前端应优先把回答写入该挂起 tool_result；
  - 普通输入则进入队列，作为后续 turn。

**最终规则**
- “回答挂起问题”和“新增一个独立意图”必须在协议层区分，而不能都复用 `/input` 混过去。

### 9.11 取消传播：父子 Thread 树

子 Agent 引入后，取消语义会变复杂。

必须定义：
- Stop parent 是否自动 stop children
- Stop child 是否影响 parent
- parent retry 时如何处理仍在运行的旧 child

**最终设计**
- parent stop 默认向所有 descendant child 传播 cancel。
- 单独 stop child 会让对应 `delegate_task` 返回 `cancelled` 型 `tool_result`，由 parent 自己决定是否重试或改走别路。
- parent retry 必须取消该父 turn 产生的所有未完成 child，再重新开始。

**最终规则**
- 取消传播按 **Thread 树** 走，而不是靠“谁当前在前端可见”来猜。

---

## 10. 最终状态机：从“简单状态”升级为“双层状态”

为了兼顾产品简洁和系统严谨，最终采用 **Run 状态 + Step/Tool 状态** 的双层模型。

### 10.1 Run 状态（用户可感知）

- `idle`
- `queued`
- `running`
- `awaiting_approval`
- `waiting_human`
- `interrupted`
- `error`
- `done`

### 10.2 Step 状态（内部执行态）

每个 assistant turn 对应一个 step：
- `llm_streaming`
- `tool_batch_running`
- `tool_batch_blocked`
- `resuming_from_tool_results`
- `finished`

### 10.3 ToolCall 状态（execution log 真相）

- `planned`
- `running`
- `finished`
- `error`
- `approval_required`
- `waiting_human`
- `cancelled`

这样可以避免把所有细节都塞进 run.status，导致状态爆炸。

---

## 11. 最终事件协议：保留 DB-first，但补齐正式语义

当前事件流已经很好，升级方案应在此基础上标准化，而不是推倒重来。

### 11.1 保留的事件

- `run_status_changed`
- `run_queue_updated`
- `chat_message_user`
- `chat_message_delta`
- `chat_message_end`
- `tool_call_started`
- `tool_call_args_delta`
- `tool_call_output`
- `tool_call_result`
- `tool_call_failed`
- `tool_approval_decided`

### 11.2 新增建议事件

- `tool_call_waiting_human`
- `thread_child_created`
- `thread_child_finished`
- `thread_child_attached`
- `thread_cancel_propagated`
- `run_resumed_from_pending_tools`

### 11.3 关键约束

- 所有事件必须可从 DB replay 得到相同视图。
- 事件是 UI 投影，不是唯一事实源；真正事实源仍是：
  - runs
  - messages
  - tool_approvals
  - events

---

## 12. 对升级方案的修正：不是“全量并行”，而是“安全并行”

上一版方案中把 `asyncio.gather(*tool_calls)` 作为默认并行策略，这还不够严谨。结合现有实现与 corner case 推演，最终应修正为：

### 12.1 工具分层

- **纯读工具**：`ReadFile` / `ListDir` / `Grep` / 纯查询类工具
  - 可自由并行
- **子任务工具**：`delegate_task`
  - 可并行
  - 但其 `background=false` / `true` 会影响 parent 是否阻塞
- **可能挂起的写/执行工具**：`WriteFile` / `SearchReplace` / `Bash`
  - 可以进入同一批次
  - 但需要批次级 Smart Resume 和终态判定
- **强顺序工具**：`UpdatePlan` / `CreatePlan` / 某些状态迁移工具
  - 默认串行，避免逻辑写冲突

### 12.2 最终并行原则

- **让模型决定是否并行**
- **让内核决定是否允许该类工具并行落地**

即：
- 模型提出多个 tool_call
- runtime 根据 tool metadata 判断：
  - `parallel_safe = true` → 可 gather
  - `parallel_safe = false` → 保持顺序

这比“系统完全不做判断”更符合长期主义，因为它保留了简单性，同时避免把审批、状态写入这类天然顺序敏感操作交给运气。

---

## 13. 最终补充：新增 `ask_user` 不应破坏当前审批流

`ask_user` 必须设计成与审批平级，而不是覆盖审批。

### 13.1 两类人机等待

- **Approval Waiting**
  - 问题是“系统是否允许执行这个动作”
  - 输入来自 approve/reject
- **Human Answer Waiting**
  - 问题是“模型需要业务信息/选择”
  - 输入来自文本或选项回答

### 13.2 统一底层，不统一产品语义

底层都走“挂起 tool → 等待 tool_result → resume”。

但前端体验必须区分：
- 审批卡片：批准 / 拒绝
- 提问卡片：输入回答 / 选择答案

---

## 14. 经过 Claude Code 启发后的最终升级结论

最终的 Atoms-next 升级方案不应该是一个“彻底推翻现有实现、追求纯理论最简”的新系统，而应该是：

1. **保留当前最有价值的工业级能力**
   - DB-first EventBus
   - RunQueue
   - ApprovalSuspended
   - Smart Resume
   - execution_log / tool_stream
   - retry supersede
   - orphan recovery

2. **把当前单线 run 提升为可树化的 Thread 运行时**
   - 主 run 仍然是用户主线程
   - 子任务降维为 `delegate_task`
   - 子线程和主线程共享同一套 loop / event / persistence 协议

3. **用异步化替代线程化，但不牺牲状态确定性**
   - `asyncio` 提供性能
   - DB-first 提供恢复性
   - Smart Resume 提供幂等与断点续传

4. **用 Claude Code 风格的成熟经验修正“纸面最简”**
   - 子任务是 Tool，不是特殊 runtime 分支
   - 并行是安全分批，不是无脑 gather
   - 后台任务是正式产品对象，不是偷偷起协程
   - 上下文组装要为 prompt cache 与 resume 稳定性预留空间

5. **把所有暂停态正式化**
   - approval
   - ask_user
   - partial tool batch blocked
   - child interrupted

6. **把“可观测性”提升为一等公民**
   - 聊天流
   - tool trace
   - execution log
   - child thread timeline
   都必须统一进入可重放、可恢复、可审计的协议之中

换句话说，Atoms-next 的最终方向不是做一个“更像 OpenCode”或“更像 Qwen Code”的系统，而是做一个：

**以 Thread & Tool 为极简内核，以 DB-first / Approval / RunQueue / Execution Log 为工业护城河，并具备 Claude Code 级别 async / background / subagent 体验完成度的 Agent OS。**