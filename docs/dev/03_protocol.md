# 接口与协议（API + 事件流）

目标：形成前后端稳定契约，避免跨端“口头对齐”。

## REST API 概览

以下接口由 `backend/app/main.py` 提供，前端调用见 `frontend/src/api/client.ts`。

### 项目与运行

- `POST /api/projects` -> `ProjectCreateResponse`
- `GET /api/projects?limit=...` -> `ProjectListItem[]`
- `PATCH /api/projects/{project_id}` -> `ProjectListItem`
- `DELETE /api/projects/{project_id}` -> `{ ok: true }`

- `POST /api/projects/{project_id}/runs` -> `RunCreateResponse`
- `GET /api/projects/{project_id}/runs?limit=...` -> `RunListItem[]`
- `GET /api/projects/{project_id}/runs/{run_id}` -> `RunGetResponse`
- `PATCH /api/projects/{project_id}/runs/{run_id}` -> `RunGetResponse`
- `DELETE /api/projects/{project_id}/runs/{run_id}` -> `{ ok: true }`

### 消息与事件

- `GET /api/projects/{project_id}/runs/{run_id}/messages`
  - `limit`、`cursor_created_at`、`direction=before|after`
  - 返回 `MessagePublic[]`

- `GET /api/projects/{project_id}/runs/{run_id}/events`
  - `since_seq`、`limit`、`cursor`、`direction=before|after`、`kind`
  - 返回 DB-first 事件列表

### SSE 实时流

- `GET /api/projects/{project_id}/runs/{run_id}/stream`
  - `since_seq` 用于断点续流
  - `Last-Event-ID` 优先

### Tool 执行日志

- `GET /api/projects/{project_id}/runs/{run_id}/execution_log`
  - `since_seq`、`limit`、`include_output`
  - `ExecutionLogResponse`

### HITL 审批

- `POST /api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/approve`
- `POST /api/projects/{project_id}/runs/{run_id}/approvals/{approval_id}/reject`
- `GET /api/projects/{project_id}/runs/{run_id}/approvals`

### 文件系统 API

- `POST /api/projects/{project_id}/files/upload`
- `GET /api/projects/{project_id}/files/tree`
- `GET /api/projects/{project_id}/files/content`
- `PUT /api/projects/{project_id}/files/content`
- `POST /api/projects/{project_id}/files/move`
- `POST /api/projects/{project_id}/files/delete`（软删除；Agent 工具 `DeleteFile` 共用 `soft_delete_item`）
- `POST /api/projects/{project_id}/files/archive/restore`（Agent：`RestoreFile`）
- `POST /api/projects/{project_id}/files/archive/permanent_delete`（Agent：`PermanentDeleteFile`）
- `POST /api/projects/{project_id}/files/mkdir`
- `POST /api/projects/{project_id}/files/create`

### 模型配置

- `GET /api/llm/profiles`

## SSE 事件规范

SSE 只使用一个 channel：`event: timeline_event`，payload 结构如下：

```json
{
  "project_id": "...",
  "run_id": "...",
  "seq": 123,
  "kind": "chat_message_delta",
  "payload": { "..." : "..." },
  "created_at": "...",
  "created_at_ms": 1700000000000
}
```

### 关键事件类型（非完整列表）

- `chat_message_user` / `chat_message_begin` / `chat_message_delta` / `chat_message_end`
- `tool_call_started` / `tool_call_args_delta` / `tool_call_output` / `tool_call_result` / `tool_call_failed`
- `tool_approval_required` / `tool_approval_decided` / `tool_approval_rejected`
- `plan_created` / `plan_updated` / `plan_finished`
- `agent_resume_started` / `agent_resume_finished`
- `llm_interaction`

### tool_call_output channel 约定

`payload.channel` 取值：
- `log`：标准输出
- `stderr`：错误输出
- `progress`：进度信息（`progress` 为结构化对象）

## 错误码与约定

后端使用 `HTTPException(detail=...)` 返回错误详情。前端应显示可读错误并可选重试。

常见错误示例：

- `project_not_found`
- `run_not_found`
- `invalid_llm_profile_id`
- `delete_failed`
- `path_not_found`
- `write_to_input_raw_not_allowed`
- `approval_not_found`

## 客户端同步策略

1. 初始加载：`listMessages` + `getExecutionLog`。
2. SSE 连接后以 `since_seq` 断点续流。
3. 断线后应使用 `Last-Event-ID` 或 `since_seq` 重新订阅。
