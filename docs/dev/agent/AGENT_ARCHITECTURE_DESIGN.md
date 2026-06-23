# Agent 运行时框架：基于第一性原理与奥卡姆剃刀的推演

> 本文档融合了对 OpenCode、Qwen Code 以及 **Claude Code** 源码的深度调研，提炼出最优雅、面向未来的 Agent 架构设计。

## 1. 全场景定义：系统需要满足什么？

在设计架构前，我们先穷举一个成熟的 AI IDE / CLI 需要支持的所有核心场景：

1. **极速单次问答 (Interactive Chat)**：用户提问，Agent 快速回答，不涉及复杂工具调用。
2. **广度并发探索 (Parallel Exploration)**：Agent 需要同时在多个目录中搜索（Grep/Glob），或同时读取多个文件，以最快速度收集上下文。
3. **深度长时任务 (Long-running Background Task)**：用户要求重构一个大模块，Agent 需要在后台运行 10 分钟。期间用户可以继续在主会话聊天或做其他事。
4. **树状任务委派 (Tree Delegation)**：Agent 意识到任务复杂，主动分裂出一个“只读 Researcher”子 Agent 去调研，或分裂出一个“Bash Executor”去跑测试。
5. **随时打断与审批 (Human-in-the-loop)**：Agent 尝试执行危险命令（如 `rm -rf`）时被拦截，等待用户审批；或 Agent 遇到歧义，主动向用户提问。
6. **跨端/重启无缝恢复 (Resumability)**：IDE 崩溃或用户切换设备，后台任务不丢失，重新打开后能无缝接管进度。

---

## 2. 第一性原理与奥卡姆剃刀：剔除“伪复杂性”

剥离掉所有花哨的概念（AgentManager、SubagentScheduler、PlanMode），一个基于 LLM 的自主运行系统，其最核心的物理实体只有四个：

1. **State（状态/记忆）**：即 Context/Message History。模型是无状态的，所有的“记忆”都必须物化为消息列表。
2. **Compute（计算/大脑）**：LLM 本身。输入 State，输出 Action（Tool Calls）或 Text。
3. **Action（动作/躯干）**：Tools。与外部环境交互的接口（读写文件、执行命令）。
4. **Loop（循环/心脏）**：驱动 `State -> Compute -> Action -> State` 不断运转的引擎。

对比业界现有实现，我们用奥卡姆剃刀（“如无必要，勿增实体”）砍掉过度设计，并吸收 Claude Code 的成熟经验：

*   **砍掉“复杂的 DAG 调度器”，引入 `parallel_safe`**：
    *   *反面*：在框架层写死“A工具并行，B工具串行”的复杂逻辑。
    *   *正面*：充分相信 LLM 原生的 `parallel_tool_calls` 能力。框架只做底线保护：工具声明自己是否 `isConcurrencySafe`（只读工具为 true，写工具为 false）。Runner 自动将连续的 Safe 工具打包并发（`asyncio.gather`），遇到 Unsafe 工具则降级为串行。
*   **砍掉“Headless Agent”这种特殊实体，一切皆 Thread**：
    *   *反面*：为主 Agent 和子 Agent 维护两套完全不同的生命周期和运行代码。
    *   *正面*：子 Agent 并不特殊，它本质上只是一个**带有特定 System Prompt 和受限 Tool 列表的独立对话（Thread）**。
*   **砍掉“复杂的消息树归并”，一切皆 Tool Return**：
    *   *反面*：尝试将子 Agent 的几十条对话历史强行 Merge 到主会话中，导致主会话 Context 爆炸。
    *   *正面*：子 Agent 的归并，本质上就是**一个 Tool Call 的 Return**。子 Agent 跑完后，把最终结论作为 String 返回给主会话的 Tool Response 即可。

---

## 3. 长期主义的优雅设计：The "Thread & Tool" Model

基于上述推演，最简洁、优雅且能支撑未来所有复杂场景的架构，建立在 **Thread（线程/会话）** 和 **Tool（工具）** 的极简正交关系上。

### 3.1 核心抽象：单一主循环 (The Single Loop)

系统中只有一个核心数据结构：`Thread`（对应数据库中的 Run/Session）。
一个 `Thread` 包含：`messages`, `system_prompt`, `tools`, `status` (Idle/Running/Suspended/Error)。

**单线程互斥锁**：每个 Thread 必须有一个严格的 Runner 锁。同一个 Thread 在同一时刻只能有一个 Loop 在推进，杜绝一切状态竞态。主 Agent 和子 Agent 运行的是**完全相同的一套 `Runner.loop()` 代码**。

### 3.2 工具级并发：安全分批 (Safe Batching)

借鉴 Claude Code 的 `partitionToolCalls` 机制，优雅处理 LLM 的并发输出：

1. LLM 在一个 Turn 中输出了 5 个 Tool Calls：`[ReadA, ReadB, WriteC, ReadD, ReadE]`。
2. 框架读取每个工具的 `parallel_safe` 元数据。
3. 自动切分为 3 个 Batch：
   - Batch 1: `[ReadA, ReadB]` (并发执行)
   - Batch 2: `[WriteC]` (串行执行，等待 Batch 1 完成)
   - Batch 3: `[ReadD, ReadE]` (并发执行，等待 Batch 2 完成)
4. 这种设计既保证了执行安全（防止读写竞态），又最大化了探索效率。

### 3.3 子 Agent 的本质：`delegate_task` 与异步分离

如何触发子 Agent？**不需要在框架层做任何特殊的分支，子 Agent 只是一个普通的 Tool。**

定义一个工具 `delegate_task(prompt: str, agent_type: str, background: bool)`：

*   **同步模式 (`background=false`)**：
    1. 框架拦截 Tool Call，创建新 Thread（记录 `parent_thread_id`）。
    2. 赋予新 Thread 对应的 `agent_type` 权限（如 Reviewer 只能 Read）。
    3. `await` 新 Thread 的 Loop 运行结束。
    4. 提取子 Thread 的最终结论，作为 `delegate_task` 的结果返回，主 Thread 唤醒继续。
*   **异步模式 (`background=true`)**：
    1. 框架创建新 Thread，将其提交到后台任务队列（RunQueue）。
    2. **立即向主 Thread 返回**：`{"status": "async_launched", "task_id": "xxx"}`。
    3. 主 Thread 不被阻塞，可以继续和用户聊天。
    4. 子 Thread 在后台独立运行，完成后通过系统的 Notification/Event 机制通知用户或主 Thread。

### 3.4 Fork 与 Prompt Cache 极致优化

当我们需要并行探索多种可能性时（例如让 3 个子 Agent 分别去 3 个不同的目录寻找 Bug），**Context 的组装必须对 Prompt Cache 极其友好**。

借鉴 Claude Code 的 Fork 实验路径：
1. **前缀对齐**：子 Agent 不重新生成自己的 System Prompt，而是**完全克隆父 Agent 的 System Prompt 和 Tools 列表**。
2. **占位符归并**：父 Agent 决定 Fork 时，会输出多个 Tool Calls。框架在为子 Agent 组装历史消息时，将这些尚未执行的 Tool Calls 全部用统一的占位符（如 `"Fork started — processing in background"`）填补为 `tool_result`。
3. **末端差异**：只在发给 LLM 的最后一条 User Message 中，附上该子 Agent 专属的 Directive（指令）。
4. **效果**：这使得 3 个并发的子 Agent 发往 LLM 的请求中，前 99% 的 Token（历史记录+占位符）是**字节级完全一致的**，完美命中 Prompt Cache，极大降低延迟和成本。

### 3.5 状态隔离与副作用收敛 (Context Isolation)

当主会话和多个后台子 Agent 在同一个进程/系统中并发运行时，状态隔离至关重要：
- **读缓存克隆**：子 Agent 创建时，克隆父 Agent 的文件读取缓存（FileStateCache），避免子 Agent 的大量读取把父 Agent 的高频缓存挤出。
- **写状态隔离**：子 Agent 的 `setAppState`（UI 状态更新）默认被静默（No-op），防止后台任务污染前台用户的 UI 视口。
- **生命周期冒泡**：子 Agent 产生的底层副作用（如启动了一个持续运行的 Bash 进程），其 PID 和清理函数必须注册到**根 Store (Root State)**。这样即使子 Agent 结束，主会话退出时也能正确清理所有孤儿进程。

### 3.6 人类作为一种特殊的 Tool (Human as a Tool)

如何实现 Human-in-the-loop（人类在环）？**不需要在框架层写复杂的“中断-恢复”逻辑，把人类也抽象成一个 Tool 即可。**

定义工具 `ask_user(prompt: str)`：
1. LLM 遇到不确定的问题，调用 `ask_user`。
2. 框架执行该 Tool，抛出特定的异常（如 `ApprovalSuspended`），使当前 Thread 的状态机切入 `Suspended (WaitingHuman)`，并**将状态落库**。
3. 释放内存和计算资源（协程结束）。
4. 前端渲染输入框，用户提交回答。
5. 后端接收回答，将其作为 `ask_user` 的 Tool Response 写入数据库，将状态切回 `Running`。
6. 重新唤醒 `Runner.loop()`。

*优雅之处*：人类的介入与读取一个文件的逻辑在底层完全一致，且天然支持了跨端/重启的无缝恢复（因为状态已经落库）。

---

## 4. 架构工作流图示 (The Unified Loop)

```text
[Thread Runner Loop] (Stateless, DB-Driven)
  │
  ▼
1. 检查 DB Thread 状态，加锁 (Running)。
  │
  ▼
2. 组装 Context (System Prompt + Messages + Tools)。
  │
  ▼
3. 调用 LLM (Compute)。
  │
  ▼
4. 解析 LLM 输出：
   ├─ A. 纯文本 -> 结束本轮，解锁 (Idle)。
   │
   └─ B. 包含 Tool Calls:
        │
        ▼
5. 依据 `parallel_safe` 自动分批 (Batching):
   ├─ Batch 1 (Safe): asyncio.gather(read_file, read_file)
   ├─ Batch 2 (Unsafe): run_shell
   └─ Batch 3 (Safe): delegate_task(background=True) -> 立即返回 async_launched
        │
        ▼
6. 捕获中断 (Suspension):
   └─ 如果某个 Tool 抛出 `ApprovalSuspended` (如 ask_user) -> 保存当前所有结果，状态置为 Suspended，退出 Loop。
        │
        ▼
7. 将所有 Tool Responses 追加到 DB Thread Messages。
  │
  ▼
8. 回到步骤 2 (Continue Loop)，让 LLM 观察 Tool 结果。
```

## 5. 总结

这种设计将系统退化为一个纯粹的 **“LLM 操作系统 (LLM OS)”**：
- **Thread** 就是进程（隔离上下文）。
- **Tool** 就是系统调用 Syscall（与外界交互）。
- **LLM** 就是 CPU。
- **DB** 就是硬盘（持久化挂起与恢复）。

**没有多余的调度器，没有复杂的事件总线。将并发控制交给 `parallel_safe` 元数据，将任务编排交给 LLM 本身，将状态恢复交给数据库。** 这就是符合第一性原理与奥卡姆剃刀的最优雅、最长期的架构。