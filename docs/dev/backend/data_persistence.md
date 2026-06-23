# 数据持久化

后端使用 SQLite 作为 DB-first 的事实来源，位于每个项目的工作目录中。

## 位置约定

- 项目根：`<ATOMS_DATA_ROOT>/projects/<project_id>/`
- 数据库：`project.db`

## 核心表（见 `backend/app/db/schema.sql`）

- `projects`: 项目信息
- `runs`: 运行实例
- `threads`: 对话线程（当前 1:1）
- `messages`: 对话与 tool 结果
- `events`: 事件流（回放骨干）
- `tool_approvals`: 审批单

## 关键字段说明（来自 schema）

- `runs.current_step`: 运行中的计划/步骤（JSON 字符串）。
- `runs.last_event_seq`: SSE 断点续流的序列号。
- `runs.cancel_req`: 停止请求标记（配合 `/stop`）。
- `events.seq`: 单调递增序列（run 维度唯一）。
- `events.payload_json`: 事件负载（序列化 JSON）。
- `tool_approvals.payload_ref` / `payload_sha256`: 大参数落盘引用与校验。
- `tool_approvals.status`: `pending` / `approved` / `rejected` / `executed`。

## 读取与写入

核心访问通过 `backend/app/db/store.py` 封装。
后端逻辑应保持 DB-first：事件、执行日志与状态以 DB 为单一事实源。
