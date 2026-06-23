# 运行时与事件系统

本节描述后端运行时的职责边界：**承载、审计、事件分发**，不负责 Tool 设计与编排策略。

## 运行入口

- `backend/app/main.py`: FastAPI 入口，绑定 API 与 SSE。
- `backend/app/agentbase/runner.py`: 核心运行器 `run_chat_turn`。

## 事件系统（DB-first）

- 事件发布：`backend/app/events/bus.py`
- SSE 推送：`backend/app/sse.py`
- 事件统一输出格式：`timeline_event`

EventBus 先写入 SQLite 的 `events` 表，再通过内存队列进行实时推送，保证断线可回放与可重放。

## SSE 行为（来自实现）

- 连接建立后立即发送 `: hello` 注释行，确保浏览器触发 `onopen`。
- 心跳保活：`event_bus.subscribe` 每 5s 产出 `None`，SSE 输出 `: keepalive`。
- 事件格式：统一 `event: timeline_event`，并携带 `seq` 与 `kind`。
- `id` 字段使用 `seq`，支持断线续流。

## EventBus 回放与实时

- 发布：`publish` 写入 DB 并生成单调递增 `seq`。
- 回放：`subscribe` 先按 `since_seq` 回放历史，再进入实时队列。
- 实时队列：每个 `(project_id, run_id)` 队列上限为 2000。

## Tool 输出通道

Tool 的执行输出通过 `tool_call_output` 事件发出，支持：

- `log`: 标准输出
- `stderr`: 错误输出
- `progress`: 结构化进度

统一入口：`backend/app/events/streaming.py::emit_tool_stream`
