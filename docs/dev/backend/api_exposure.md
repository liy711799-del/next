# API 暴露规则

后端以 FastAPI 统一对外暴露接口，模型定义见 `backend/app/models.py`。

## 设计原则

- 接口稳定优先：字段变更需同步更新 `docs/dev/03_protocol.md`。
- 错误码统一：使用 `HTTPException(detail=...)`。
- DB-first：状态以数据库为准，API 只读/写，不做复杂业务状态推导。

## 主要入口

- `backend/app/main.py`
- `/health`: 健康检查
- `/api/*`: 项目、运行、消息、事件、文件、审批

## 关键行为（来自实现）

- `GET /api/projects`：扫描 `<ATOMS_DATA_ROOT>/projects/*/project.db` 读取项目列表。
- `GET /api/projects/{project_id}/runs/{run_id}/stream`：
  - 优先使用 `Last-Event-ID` 作为 `since_seq`。
  - SSE 响应头包含 `Cache-Control: no-cache` 与 `Connection: keep-alive`。
- `POST /api/projects/{project_id}/runs/{run_id}/input`：
  - 从 `text` / `goal` / `message` 中取用户输入。
  - 写入用户消息并发布 `chat_message_user` 事件。
- `POST /api/projects/{project_id}/runs/{run_id}/stop`：
  - 置 `cancel_req` 并发布 `agent_stop_requested`。
- `POST /api/projects/{project_id}/runs/{run_id}/retry`：
  - 不创建新用户消息，基于锚点用户消息重跑一轮。
- `GET /api/projects/{project_id}/runs/{run_id}/messages`：
  - 支持 `cursor_created_at` 与 `direction` 的分页。

## 模型定义

所有 API 的 request/response 必须在 `backend/app/models.py` 中显式定义与约束。
