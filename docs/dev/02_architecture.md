# 架构全景与边界

目标：明确前端、后端、算法三方的职责边界，并与当前代码路径一致。

## 设计北极星

NEXT 的工程架构服务于一个“小而美”的稳定 Agent：

> 让模型负责智能判断，让系统负责事实边界。

因此工程分层不追求把所有智能行为下沉到框架，而是保证五类事实边界稳定可靠：

- **任务状态**：Plan、current step、confirmed_at、done criteria。
- **物理证据**：文件内容、命令输出、工具结果、审批记录。
- **行动边界**：workspace jail、审批、输入输出目录、写入策略。
- **上下文连续性**：turns/parts、Compact Summary、`atoms/` 外脑。
- **最小行动集**：固定小工具内核，复杂流程进入 Skill/Workflow。

详见 [`../research/next_gen_concept/10-NEXT小而美Agent设计哲学.md`](../research/next_gen_concept/10-NEXT小而美Agent设计哲学.md)。

## 角色边界（以代码为准）

- 前端：交互与状态同步，读取事件流并渲染 UI。对应 `frontend/src/pages/ChatPage.tsx` 与 `frontend/src/hooks/useExecutionLog.ts`。
- 后端：运行时承载、事件系统、持久化与 API 出口。对应 `backend/app/main.py`、`backend/app/events/`、`backend/app/sse.py`、`backend/app/db/`。
- 算法/Agent：Tool 设计与运行策略、Prompt 编排、Skills/Workflow 体系。对应 `backend/app/agentbase/tools/`、`backend/app/context/`、`backend/app/workspace/atoms_template/`。

## 系统交互图

```mermaid
flowchart TD
  userInput["UserInput"] --> frontendUI["FrontendUI"]
  frontendUI --> apiGateway["BackendAPI"]
  apiGateway --> runner["AgentRunner"]
  runner --> toolRuntime["ToolRuntime"]
  runner --> eventBus["EventBus_DBFirst"]
  toolRuntime --> eventBus
  eventBus --> sseStream["SSE_Stream"]
  sseStream --> frontendUI
  runner --> storage["SQLite_DB"]
  apiGateway --> storage
  toolRuntime --> workspaceFS["WorkspaceFS"]
```

## 关键路径说明

### 1) 用户输入路径

`/api/projects/{project_id}/runs/{run_id}/input` 接收用户文本并触发 `run_chat_turn`：
- 记录消息到 DB（`backend/app/db/store.py`）
- 发布事件到 EventBus（`backend/app/events/bus.py`）
- 运行 Agent（`backend/app/agentbase/runner.py`）

### 2) 事件流路径

EventBus 以 DB-first 模式写入 `events` 表，再通过 SSE 推送：
- 事件写入：`backend/app/events/bus.py`
- SSE 输出：`backend/app/sse.py`
- 前端消费：`frontend/src/pages/ChatPage.tsx`

### 3) Tool 设计与运行

Tool 的设计与运行策略由算法侧负责，后端只提供执行容器与安全边界：
- Tool schema/registry：`backend/app/agentbase/tools/registry.py`
- 执行与审批：`backend/app/agentbase/tools/runtime.py`

## 边界原则

- 前端不直接处理业务/工具逻辑，只消费 API 和事件。
- 后端不硬编码业务推断，只提供运行、审计、事件、审批、沙箱与持久化。
- 算法侧定义 Tool 语义、Skill、Prompt 与执行策略，作为系统核心能力。
- 工业业务复杂度优先进入 Markdown、Workflow 和 Products，而不是膨胀 Kernel。
