# 状态同步机制

前端以 **DB-first + SSE** 为核心策略，先从 API 拉取，再用事件流增量更新。

## 初始化加载

- `useRunSnapshot`：拉取运行元数据、审批快照与执行日志（轻量）。
- `useExecutionLog`：拉取完整执行日志（用于 CrystalTrace）。

## 初次 Hydration（来自实现）

- `ChatPage` 会先调用 `getRun`，再拉取消息历史与审批快照。
- `useExecutionLog.hydrate` 采用分页循环：
  - `limit=5000`，最多 50 次循环（上限约 25 万事件）。
  - 使用 `has_more` 与 `next_seq` 控制迭代。

## SSE 实时流

- SSE 地址：`/api/projects/{project_id}/runs/{run_id}/stream?since_seq=...`
- 断线重连：优先使用 `Last-Event-ID` 或 `since_seq`。
- 事件处理在 `ChatPage.tsx` 中进行，按 `kind` 分发到不同 UI 状态。

## 断点续流策略（来自实现）

- `ChatPage` 从 `localStorage` 读取 `atoms:last_seq:<projectId>:<runId>` 作为 `since_seq`。
- SSE 收到事件后持续写回 `last_seq`，用于下一次重连。

## 校正策略

当发生连接/聚合状态变化时，触发 `useRunSnapshot.refresh()` 重新校正：
- SSE onopen
- plan/tool 状态关键事件发生时
- 页面 focus 或 visibility 变化

## SSE 事件分发（来自实现）

- `tool_call_output`：按 `channel` 分发到 `applyToolOutput`/`applyToolStderr`/`applyToolProgress`。
- `tool_call_args_delta`：更新 `streamingArgs`（保留最后 32KB）。
- `tool_call_started`：同步 Tool 状态为 `running` 并刷新快照。
