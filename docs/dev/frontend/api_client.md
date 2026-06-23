# API Client 规范

前端 API 封装在 `frontend/src/api/client.ts`。

## 设计原则

- 所有 API 返回都具备明确类型定义。
- 错误统一抛 `Error("http_<status>:<detail>")`，由 UI 统一展示。
- 缓存策略：`prefetchRuns` 在 10s 内复用缓存。

## 错误与缓存实现细节

- `http()` 失败时抛 `http_<status>:<detail>`。
- `deleteProject` 在非 2xx 时抛 `delete_project_failed:<status>`。
- `prefetchRuns` 使用内存缓存，`maxAgeMs=10_000`。

## 分页与默认参数

- `listMessages` 默认 `limit=500`，支持 `cursor_created_at` 与 `direction`。
- `listEvents` 默认 `limit=5000`，支持 `since_seq` 与 `cursor`。

## 关键接口

- 项目：`createProject` / `listProjects` / `patchProject` / `deleteProject`
- 运行：`createRun` / `listRuns` / `getRun` / `patchRun` / `deleteRun`
- 消息：`listMessages`
- 事件：`listEvents` / `getExecutionLog`
- 输入：`sendInput` / `stopRun` / `retryRun`
- 文件系统：`filesTree` / `filesContent` / `saveFileContent` / `moveFile` / `deleteFile` / `mkdir` / `createFile`
- 审批：`approveToolCall` / `rejectToolCall` / `listApprovals`
