# Tool 执行流程与反馈机制完整文档

## 1. 工具概览

### 1.1 所有系统工具列表

根据 `backend/app/agentbase/tools/registry.py`，系统工具包括：

1. **CompactContext** - 上下文压缩（系统自动触发）
2. **ListDir** - 列出目录
3. **ReadFile** - 读取文件
4. **WriteFile** - 写入文件（需审批）
5. **SearchReplace** - 搜索替换（unified diff，需审批）
6. **Bash** - 执行命令（需审批）
7. **DeleteFile** - 软删除到 `archive/trash/`（需审批）
8. **RestoreFile** - 从回收站还原（需审批）
9. **PermanentDeleteFile** - 回收站物理删除（需审批）
10. **Grep** - 搜索文本
11. **AnalyzeImage** - 分析图像（多模态支持）
12. **CreatePlan** - 创建计划
13. **UpdatePlan** - 更新计划
14. **CheckPlan** - 检查计划
15. **FinishPlan** - 结束计划

**注意**：`ApplyPatch` 工具已不存在，其功能由 `SearchReplace` 工具提供（使用 unified diff 格式）。

### 1.2 需要审批的工具

以下工具采用 **Propose Mode**，执行时会暂停并等待用户审批：
- `WriteFile`
- `SearchReplace`
- `DeleteFile` / `RestoreFile` / `PermanentDeleteFile`（与 `files/delete`、`files/archive/restore`、`files/archive/permanent_delete` API 共用 `workspace/trash.py`）
- `Bash`

## 2. WriteFile 工具详解

### 2.1 输入参数

```python
{
    "path": str,      # 文件路径（相对workspace root）
    "content": str    # 完整文件内容
}
```

**约束：**
- `path` 必须在允许的目录下：`lab/`, `products/`, `archive/`, `atoms/`，以及根目录的 `ATOMS.md`
- `content` 不能为空

### 2.2 执行流程

```954:984:backend/app/agentbase/tools/runtime.py
        if name == "WriteFile":
            # Propose Mode: always stash, never apply directly
            path = str(args.get("path") or "")
            content = str(args.get("content") or "")
            _enforce_write_allowlist(rel_path=path)
            if not content.strip():
                raise ToolError("write_content_missing")

            full_args: dict[str, Any] = {"path": path, "content": content}
            preview = {
                "path": path,
                "tool_name": name,
                "content_preview": _truncate(content, 2000),
                "content_bytes": len(content.encode("utf-8", errors="ignore")),
            }

            # Normalize path format for consistency: always use leading slash to match file tree API format
            normalized_path = path if path.startswith("/") else f"/{path}"
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                large_payload_min_args={"path": path},
                message_template=f"Change to '{normalized_path}' has been proposed and stashed (ID: {{approval_id}}). Please ask the user to approve it.",
            )
            # unreachable: _stash_approval_required raises ApprovalSuspended
```

**关键步骤：**
1. 验证路径和内容
2. 创建审批请求（存入DB）
3. 发布 `tool_approval_required` 事件
4. 抛出 `ApprovalSuspended` 异常（暂停执行）

### 2.3 审批后执行

审批通过后，`execute_approval_decision` 会调用 `_apply_file_change()` 物理写入文件，并**立即发送流式日志**到 Crystal Trace：

```520:541:backend/app/agentbase/tools/runtime.py
        try:
            if tool_name in ("WriteFile", "SearchReplace"):
                self._apply_file_change(project_id=project_id, tool_name=tool_name, args=args)
                p = str(args.get("path") or "")
                normalized_path = p if p.startswith("/") else (f"/{p}" if p else "")

                # Provide immediate feedback log for Crystal Trace
                if tool_name == "WriteFile":
                    content = str(args.get("content") or "")
                    size = len(content.encode("utf-8", errors="ignore"))
                    msg = f"Successfully written {size} bytes to '{normalized_path}'.\n"
                    emit_tool_stream(project_id=project_id, run_id=run_id, tool_call_id=tool_call_id, channel="log", chunk=msg)
                elif tool_name == "SearchReplace":
                    diff = str(args.get("diff") or "")
                    stats = _diff_stats(diff)
                    h = stats.get("hunks") or 0
                    a = stats.get("add") or 0
                    d = stats.get("del") or 0
                    msg = f"Successfully applied {h} hunks to '{normalized_path}' (+{a}, -{d}).\n"
                    emit_tool_stream(project_id=project_id, run_id=run_id, tool_call_id=tool_call_id, channel="log", chunk=msg)

                result_obj = {"ok": True, "tool_name": tool_name, "path": normalized_path, "approval_id": approval_id}
```

**关键改进：**
- 审批执行后会立即通过 `emit_tool_stream()` 发送确认日志
- WriteFile 显示写入的字节数
- SearchReplace 显示应用的 hunk 数量和增删行数
- 确保 Crystal Trace 能实时显示执行结果，避免 "No output" 状态

### 2.4 输出结果

**审批前（暂停状态）：**
```json
{
    "ok": false,
    "error_type": "ApprovalRequired",
    "error_message": "approval_required:appr_xxx",
    "approval_id": "appr_xxx"
}
```

**审批后（执行成功）：**
```json
{
    "ok": true,
    "tool_name": "WriteFile",
    "path": "/lab/example.py",
    "approval_id": "appr_xxx"
}
```

## 3. SearchReplace 工具详解

**注意**：`ApplyPatch` 工具已不存在，其功能由 `SearchReplace` 工具提供。

### 3.1 输入参数

```python
{
    "path": str,   # 目标文件路径（相对workspace root）
    "diff": str    # Unified diff 文本（单文件）
}
```

**约束：**
- `path` 必须在允许的目录下
- `diff` 必须是有效的 unified diff 格式（包含 `@@` hunk header）
- 文件必须存在（否则无法应用补丁）

### 3.2 执行流程

```1330:1364:backend/app/agentbase/tools/runtime.py
        if name == "SearchReplace":
            # Propose Mode: always stash, never apply directly
            path = str(args.get("path") or args.get("file_path") or args.get("filepath") or "")
            diff = str(args.get("diff") or "")
            _enforce_write_allowlist(rel_path=path)
            if not diff.strip():
                raise ToolError("empty_diff")
            
            stats = _diff_stats(diff)
            full_args: dict[str, Any] = {"path": path, "diff": diff}
            preview = {
                "path": path,
                "tool_name": name,
                "diff_preview": _truncate(diff, 4000),
                "diff_bytes": len(diff.encode("utf-8", errors="ignore")),
                "hunks": stats.get("hunks"),
                "add": stats.get("add"),
                "del": stats.get("del"),
            }

            # Normalize path format
            normalized_path = path if path.startswith("/") else f"/{path}"
            self._stash_approval_required(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                assistant_message_id=assistant_message_id,
                call=call,
                tool_name=name,
                full_args=full_args,
                preview=preview,
                large_payload_min_args={"path": path},
                message_template=f"Patch (unified diff) for '{normalized_path}' has been proposed and stashed (ID: {{approval_id}}). Please ask the user to approve it.",
            )
            # unreachable: _stash_approval_required raises ApprovalSuspended
```

**关键步骤：**
1. 验证路径和diff格式
2. 计算diff统计信息（hunks、增删行数）
3. 创建审批请求
4. 抛出 `ApprovalSuspended` 异常

### 3.3 审批后执行

审批通过后，`execute_approval_decision` 会调用 `_apply_file_change()` 应用补丁，并**立即发送流式日志**。

**补丁应用机制** (`runtime.py:400-471`):
1. **预检查**：使用 `apply_unified_diff()` 进行预检查，如果存在 `multiple_matches_found` 错误，立即返回错误详情
2. **优先使用 `git apply`**：
   ```python
   # 如果 diff 没有文件头，自动添加
   if "diff --git " not in diff and "\n--- " not in diff and "\n+++ " not in diff:
       patch_text = (
           f"diff --git a/{rp} b/{rp}\n"
           f"--- a/{rp}\n"
           f"+++ b/{rp}\n"
           f"{diff.lstrip()}"
       )
   
   # 使用 git apply 应用补丁
   proc = subprocess.run(
       ["git", "apply", "--unidiff-zero", "--whitespace=nowarn", "-"],
       input=patch_text.encode("utf-8", errors="ignore"),
       cwd=str(cwd),
       env=env,
       capture_output=True,
   )
   ```
   - 利用 git 的成熟补丁引擎（上下文匹配 + 模糊定位）
   - 使用 `--unidiff-zero` 和 `--whitespace=nowarn` 参数提高容错性
3. **降级到内置匹配**：如果 `git apply` 失败（`returncode != 0`），使用内置的 `apply_unified_diff()` 函数（Unicode NFC + 空白字符归一化）作为兜底
4. **安全性检查**：如果 diff 包含文件头，确保只针对声明的路径，拒绝多文件补丁

**审批执行流程**与 WriteFile 相同（见 2.3 节），会通过 `emit_tool_stream()` 发送类似 `"Successfully applied search and replace to '{path}'."` 的确认消息。

### 3.4 输出结果

**审批前：**
```json
{
    "ok": false,
    "error_type": "ApprovalRequired",
    "approval_id": "appr_xxx"
}
```

**审批后（执行成功）：**
```json
{
    "ok": true,
    "tool_name": "SearchReplace",
    "path": "/lab/example.py",
    "approval_id": "appr_xxx"
}
```

## 4. Agent 中的调用流程

### 4.1 Tool Loop 执行（runner.py 核心逻辑）

**完整流程** (`runner.py:136-419`):

#### 4.1.1 初始化阶段

```python
# 1. 组装上下文（包含历史消息 + system prompt）
assembled = assemble_context(project_id=project_id, run_id=run_id, user_text=user_text, thread_id=thread_id)

# 2. 检查是否需要自动 Compact
compacted = 0
trigger_tokens = _compact_trigger_tokens()
while _assembled_tokens(list(assembled.messages)) > int(trigger_tokens) and compacted < int(settings.compact_max_per_turn):
    compacted += 1
    tool_runtime.execute(
        project_id=project_id,
        run_id=run_id,
        call=ToolCall(
            tool_call_id=f"tc_{uuid.uuid4().hex[:10]}",
            name="CompactContext",
            arguments={"reason": f"assembled_tokens>{int(trigger_tokens)}"},
        ),
        assistant_message_id=assistant_message_id,
    )
    assembled = assemble_context(project_id=project_id, run_id=run_id, user_text=user_text, thread_id=thread_id)

# 3. 初始化消息列表和工具列表
messages: list[dict[str, Any]] = list(assembled.messages)
tools = system_tools()
```

#### 4.1.2 工具循环（最多 max_steps = 16 步）

**核心循环逻辑** (`runner.py:147-419`):

1. **LLM 调用（流式）**：
   - 调用 `llm.chat_stream()` 获取响应
   - 通过 `on_event` 回调处理 `thinking_delta`, `tool_call_started`, `tool_call_finished` 事件
   - 收集流式内容到 `step_content_chunks` 和 `full_content_chunks`

2. **处理工具调用** (`runner.py:218-408`):
   - **持久化 tool_calls 消息**：将 LLM 返回的 `tool_calls` 转换为 API 格式并持久化到 DB
   - **执行每个工具**：
     - 持久化 `tool_trace` (status: "running")
     - 调用 `tool_runtime.execute()`
     - 捕获 `ApprovalSuspended` 异常，写入 `tool_trace` (status: "approval_required")，结束本轮执行
     - 持久化 `tool_result` 消息
     - 更新 `tool_trace` (status: "done"/"error")
     - 追加到 `messages` 数组（用于下一轮 LLM 调用）
   - **软确认门**：`CreatePlan` 创建计划后，如果 `confirmed_at == None`，暂停执行等待用户确认

3. **继续循环或结束**：
   - 如果有 `tool_calls`，继续下一轮循环
   - 如果没有 `tool_calls`，生成最终回复并结束

**关键点**：
1. **消息动态增长**：`messages` 数组在工具循环中只增不减，保持完整的工具调用序列
2. **双重持久化**：
   - `tool_calls` 消息：用于历史回放
   - `tool_trace` 消息：用于 UI hydration（包含 status: running/approval_required/done/error）
   - `tool_result` 消息：用于历史回放
3. **审批暂停机制**：捕获 `ApprovalSuspended` 异常，写入 `approval_required` 状态，结束本轮执行
4. **软确认门**：`CreatePlan` 创建计划后，如果未确认，暂停执行等待用户确认
5. **步数限制**：最多 16 步，达到限制后强制生成最终总结

## 5. SSE 流式反馈机制

### 5.1 事件类型

工具执行过程中会发布以下事件：

1. **tool_call_started** - 工具开始执行
   ```python
   {
       "tool_call_id": str,
       "tool_name": str,
       "arguments": dict,
       "message_id": str
   }
   ```

2. **tool_call_output** - 工具输出（流式）
   ```python
   {
       "tool_call_id": str,
       "channel": "log" | "stderr" | "progress",
       "chunk": str,  # log/stderr 必需
       "progress": dict  # progress 必需
   }
   ```

3. **tool_call_result** - 工具执行结果
   ```python
   {
       "tool_call_id": str,
       "tool_name": str,
       "result": dict,
       "message_id": str
   }
   ```

4. **tool_call_failed** - 工具执行失败
   ```python
   {
       "tool_call_id": str,
       "tool_name": str,
       "error_type": str,
       "error_message": str
   }
   ```

5. **tool_approval_required** - 需要审批
   ```python
   {
       "approval_id": str,
       "tool_call_id": str,
       "tool_name": str,
       "preview": dict,
       "message_id": str
   }
   ```

### 5.2 SSE 流式传输

```18:31:backend/app/sse.py
def stream_run_events(*, project_id: str, run_id: str, since_seq: int = 0) -> Iterator[bytes]:
    # Immediately flush a first chunk so browsers fire EventSource.onopen without waiting for keepalive timeout.
    # (SSE spec allows comment lines starting with ':')
    yield b": hello\n\n"
    for rec in event_bus.subscribe(project_id=project_id, run_id=run_id, since_seq=since_seq):
        if rec is None:
            yield b": keepalive\n\n"
            continue
        # One SSE channel; UI can route by kind
        yield _sse(
            "timeline_event",
            {"project_id": project_id, "run_id": run_id, "seq": rec.seq, "kind": rec.kind, "payload": rec.payload},
            sse_id=str(rec.seq),
        )
```

### 5.3 工具输出流式发送

```8:57:backend/app/events/streaming.py
def emit_tool_stream(
    *,
    project_id: str,
    run_id: str,
    tool_call_id: str,
    channel: str = "log",
    chunk: str | None = None,
    progress: dict[str, Any] | None = None,
) -> None:
    """
    Unified tool stream emission function.
    
    Emits a tool_call_output event with channel-based routing:
    - channel="log": standard output (chunk required)
    - channel="stderr": error output (chunk required)
    - channel="progress": progress information (progress dict required, chunk optional for display)
    
    This is the single entry point for all tool streaming output, ensuring
    consistent payload structure for future long-running tasks, parsers, batch processors, etc.
    """
    if channel not in ("log", "stderr", "progress"):
        raise ValueError(f"invalid_channel:{channel}")
    
    if channel == "progress":
        if progress is None:
            raise ValueError("progress_required_for_progress_channel")
        payload: dict[str, Any] = {
            "tool_call_id": tool_call_id,
            "channel": channel,
            "progress": progress,
        }
        # Optional chunk for backward compatibility / debug display
        if chunk is not None:
            payload["chunk"] = chunk
    else:
        # log or stderr: chunk is required
        if chunk is None:
            raise ValueError(f"chunk_required_for_channel:{channel}")
        payload = {
            "tool_call_id": tool_call_id,
            "channel": channel,
            "chunk": chunk,
        }
    
    event_bus.publish(
        project_id=project_id,
        run_id=run_id,
        kind="tool_call_output",
        payload=payload,
    )
```

**使用示例：**
- `ListDir` 会发送 log 输出预览
- `ReadFile` 会发送 log 输出文件内容预览
- `Grep` 会发送 log 输出搜索结果
- `CompactContext` 会发送 progress 和 log 输出

## 6. Evidence 中的反馈逻辑

### 6.1 Execution Log API

```654:794:backend/app/main.py
@app.get("/api/projects/{project_id}/runs/{run_id}/execution_log", response_model=ExecutionLogResponse)
def api_get_execution_log(
    project_id: str,
    run_id: str,
    since_seq: int = Query(default=0, ge=0),
    limit: int = Query(default=5000, ge=1, le=20000),
    include_output: bool = Query(default=True),
):
    """
    DB-first execution log: derived from events table.
    Groups events by tool_call_id and computes status/output.
    """
    try:
        events = db_store.list_events(project_id=project_id, run_id=run_id, since_seq=since_seq, limit=limit)
        
        by_tc: dict[str, dict[str, Any]] = {}
        order: list[str] = []
        
        for ev in events:
            kind = str(ev.get("kind") or "")
            payload = ev.get("payload") or {}
            seq = int(ev.get("seq") or 0)
            tc_id = str(payload.get("tool_call_id") or "")
            
            if not tc_id or kind not in ("tool_call_started", "tool_call_output", "tool_call_result", "tool_call_failed"):
                continue
            
            if tc_id not in by_tc:
                item = {
                    "tool_call_id": tc_id,
                    "tool_name": "",
                    "status": "running",
                    "arguments": None,
                    "output": None,
                    "log": None,
                    "stderr": None,
                    "progress": None,
                    "start_seq": None,
                    "end_seq": None,
                }
                by_tc[tc_id] = item
                order.append(tc_id)

            if kind == "tool_call_started":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                if "arguments" in payload:
                    item["arguments"] = payload.get("arguments")
                item["status"] = "running"
                item["start_seq"] = item["start_seq"] or seq

            elif kind == "tool_call_output":
                # Support unified streaming protocol with channels
                channel = payload.get("channel")
                # Backward compatibility: if no channel, treat as "log" (old "type": "stdout" events)
                if channel is None:
                    # Legacy: check for "type" field
                    old_type = payload.get("type")
                    if old_type == "stdout":
                        channel = "log"
                    else:
                        channel = "log"  # default
                
                if include_output:
                    if channel == "log":
                        chunk = payload.get("chunk")
                        if isinstance(chunk, str) and chunk:
                            item["log"] = (item.get("log") or "") + chunk
                    elif channel == "stderr":
                        chunk = payload.get("chunk")
                        if isinstance(chunk, str) and chunk:
                            item["stderr"] = (item.get("stderr") or "") + chunk
                    elif channel == "progress":
                        # Save latest progress snapshot
                        progress_data = payload.get("progress")
                        if isinstance(progress_data, dict):
                            item["progress"] = progress_data
                
                # Backward compatibility: compute output as log + stderr
                log_text = item.get("log") or ""
                stderr_text = item.get("stderr") or ""
                if log_text or stderr_text:
                    if stderr_text:
                        item["output"] = log_text + ("\n" + stderr_text if log_text else stderr_text)
                    else:
                        item["output"] = log_text

            elif kind == "tool_call_result":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                if "arguments" in payload and item.get("arguments") is None:
                    item["arguments"] = payload.get("arguments")
                res = payload.get("result")
                status = "finished"
                if isinstance(res, dict):
                    if res.get("ok") is False:
                        # ApprovalRequired is treated as a special in-progress UI state.
                        if str(res.get("error_type") or "") == "ApprovalRequired":
                            status = "approval_required"
                        else:
                            status = "error"
                item["status"] = status
                item["end_seq"] = seq

            elif kind == "tool_call_failed":
                item["tool_name"] = str(payload.get("tool_name") or item.get("tool_name") or "")
                item["status"] = "error"
                item["end_seq"] = seq

        # Finalize: ensure output compatibility field is set for all items
        for item in by_tc.values():
            if include_output:
                log_text = item.get("log") or ""
                stderr_text = item.get("stderr") or ""
                if item.get("output") is None:
                    if stderr_text:
                        item["output"] = log_text + ("\n" + stderr_text if log_text else stderr_text)
                    else:
                        item["output"] = log_text
                # Convert progress dict to ProgressInfo if present
                if item.get("progress") is not None and isinstance(item["progress"], dict):
                    # Keep as dict for now; Pydantic will validate
                    pass
        
        items = [by_tc[tc_id] for tc_id in order]
        return ExecutionLogResponse(
            project_id=project_id,
            run_id=run_id,
            since_seq=since_seq,
            limit=limit,
            include_output=include_output,
            items=items,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"internal_error: {str(e)}")
```

### 6.2 前端 Evidence Hook

```41:287:frontend/src/hooks/useExecutionLog.ts
export function useExecutionLog(projectId: string | null, runId: string | null) {
  const [toolEvidences, setToolEvidences] = useState<Map<string, ToolCallEvidence>>(new Map())
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Keep last hydrated seq for optional incremental refresh usage later.
  const lastHydratedSeqRef = useRef<number>(0)

  const hydrate = useCallback(async () => {
    if (!projectId || !runId) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.getExecutionLog(projectId, runId, { since_seq: 0, limit: 5000, include_output: true })
      const next = new Map<string, ToolCallEvidence>()
      for (const it of res.items || []) {
        const ev = toEvidence(it)
        if (!ev) continue
        next.set(ev.tool_call_id, ev)
      }
      lastHydratedSeqRef.current = Number(res.since_seq || 0)
      setToolEvidences(next)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'hydrate_failed')
    } finally {
      setLoading(false)
    }
  }, [projectId, runId])

  useEffect(() => {
    void hydrate()
  }, [hydrate])

  const applyToolStarted = useCallback((tcId: string, toolName: string, args: any) => {
    if (!tcId || !toolName) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      const baseStart = existing?.startTime ?? Date.now()
      next.set(tcId, {
        tool_call_id: tcId,
        tool_name: toolName,
        status: 'running',
        output: existing?.output || '',
        log: existing?.log || '',
        stderr: existing?.stderr || '',
        progress: existing?.progress,
        startTime: baseStart,
        arguments: args ?? existing?.arguments,
      })
      return next
    })
  }, [])

  const applyToolOutput = useCallback((tcId: string, chunk: string) => {
    if (!tcId || !chunk) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        const logText = (existing.log || '') + chunk
        next.set(tcId, {
          ...existing,
          log: logText,
          output: logText + (existing.stderr ? '\n' + existing.stderr : ''),
        })
      } else {
        // Create if not exists - objective display
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: chunk,
          log: chunk,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolStderr = useCallback((tcId: string, chunk: string) => {
    if (!tcId || !chunk) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        const stderrText = (existing.stderr || '') + chunk
        next.set(tcId, {
          ...existing,
          stderr: stderrText,
          output: (existing.log || '') + (stderrText ? '\n' + stderrText : ''),
        })
      } else {
        // Create if not exists
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: chunk,
          stderr: chunk,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolProgress = useCallback((tcId: string, progress: ProgressInfo) => {
    if (!tcId || !progress) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      if (existing) {
        next.set(tcId, { ...existing, progress })
      } else {
        // Create if not exists
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'running',
          output: '',
          progress,
          startTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const applyToolResult = useCallback((tcId: string, result: any, toolName?: string) => {
    if (!tcId) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)

      // Align with backend semantics: ApprovalRequired is still pending.
      let status: ToolCallEvidence['status'] = 'finished'
      let rejectMessage = ''
      if (result && typeof result === 'object' && result.ok === false) {
        const et = String(result.error_type || '')
        if (et === 'ApprovalRequired') status = 'approval'
        // UserRejected is an intentional human action; do not treat as an error glow.
        else if (et === 'UserRejected') {
          status = 'finished'
          // Generate friendly rejection message
          const tool = toolName || existing?.tool_name || 'Tool'
          const args = existing?.arguments || result?.arguments || {}
          const command = args.command || args.path || args.pattern || ''
          const preview = command ? `\n\n被拒绝的操作：\n${command}` : ''
          rejectMessage = `❌ 已拒绝\n\n此操作已被用户手动拒绝。如需继续，请在对话框中补充修正信息。${preview}`
        }
        else status = 'error'
      }

      if (existing) {
        next.set(tcId, {
          ...existing,
          tool_name: toolName || existing.tool_name,
          status,
          log: rejectMessage || existing.log || '',
          output: rejectMessage || existing.output || '',
          endTime: Date.now(),
        })
      } else {
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: toolName || 'Tool',
          status,
          output: rejectMessage,
          log: rejectMessage,
          stderr: '',
          startTime: Date.now(),
          endTime: Date.now(),
          arguments: result?.arguments,
        })
      }
      return next
    })
  }, [])

  const applyToolFailed = useCallback((tcId: string, errorType: string, errorMessage: string) => {
    if (!tcId) return
    setToolEvidences((prev) => {
      const next = new Map(prev)
      const existing = next.get(tcId)
      const errText = `\n[ERROR] ${errorType}${errorMessage ? `: ${errorMessage}` : ''}`
      if (existing) {
        const stderrText = (existing.stderr || '') + errText
        next.set(tcId, {
          ...existing,
          status: 'error',
          stderr: stderrText,
          output: (existing.log || '') + (stderrText ? '\n' + stderrText : ''),
          endTime: Date.now(),
        })
      } else {
        next.set(tcId, {
          tool_call_id: tcId,
          tool_name: 'Tool',
          status: 'error',
          output: errText,
          stderr: errText,
          startTime: Date.now(),
          endTime: Date.now(),
        })
      }
      return next
    })
  }, [])

  const stats = useMemo(() => {
    const values = Array.from(toolEvidences.values()).sort((a, b) => a.startTime - b.startTime)
    const hasRunning = values.some((e) => e.status === 'running')
    const hasApproval = values.some((e) => e.status === 'approval')
    const lastEvidence = values[values.length - 1]
    
    let heartbeatStatus: 'idle' | 'thinking' | 'executing' | 'approval' | 'success' | 'error' = 'idle'
    
    if (hasRunning) {
      heartbeatStatus = 'executing'
    } else if (hasApproval) {
      heartbeatStatus = 'approval'
    } else if (lastEvidence) {
      heartbeatStatus = lastEvidence.status === 'error' ? 'error' : 'success'
    }

    return { hasRunning, hasApproval, count: values.length, heartbeatStatus, lastEvidence }
  }, [toolEvidences])

  return {
    toolEvidences,
    setToolEvidences,
    hydrate,
    loading,
    error,
    stats,
    // SSE incremental appliers:
    applyToolStarted,
    applyToolOutput,
    applyToolStderr,
    applyToolProgress,
    applyToolResult,
    applyToolFailed,
    lastHydratedSeqRef,
  }
}
```

### 6.3 前端 SSE 事件处理

```882:999:frontend/src/pages/ChatPage.tsx
        if (kind === 'tool_call_started') {
          const tcId = typeof data?.tool_call_id === 'string' ? data.tool_call_id : ''
          const toolName = typeof data?.tool_name === 'string' ? data.tool_name : ''
          if (!tcId || !toolName) return
          
          execLog.applyToolStarted(tcId, toolName, data?.arguments)
          
          setMessages((prev) => {
            const next = [...prev]
            let i = -1
            const targetMsgId = typeof data?.message_id === 'string' && data.message_id ? String(data.message_id) : null
            if (targetMsgId) i = next.findIndex((m) => m.role === 'assistant' && m.id === targetMsgId)
            if (i === -1) {
              for (let k = next.length - 1; k >= 0; k--) {
                if (next[k].role === 'assistant') {
                  i = k
                  break
                }
              }
            }
            if (i === -1) {
              const placeholderId = targetMsgId || `asst_${String(seq ?? Math.random())}`
              next.push({ id: placeholderId, role: 'assistant', content: '', status: 'streaming', thinking: '', thinkingOpen: false, toolCalls: [] })
              i = next.length - 1
            }
            const toolCalls = next[i].toolCalls || []
            const existingIdx = toolCalls.findIndex((tc) => tc.tool_call_id === tcId)
            const nextItem = { tool_call_id: tcId, tool_name: toolName, arguments: data?.arguments, status: 'running' as const }
            if (existingIdx >= 0) toolCalls[existingIdx] = { ...toolCalls[existingIdx], ...nextItem }
            else toolCalls.push(nextItem)
            next[i] = { ...next[i], toolCalls }
            return next
          })

          toolArgsByIdRef.current[tcId] = { tool_name: toolName, arguments: data?.arguments }
          return
        }

        if (kind === 'tool_call_output') {
          const tcId = typeof data?.tool_call_id === 'string' ? data.tool_call_id : ''
          if (!tcId) return
          
          // Support unified streaming protocol with channels
          const channel = typeof data?.channel === 'string' ? data.channel : 'log'
          // Backward compatibility: if no channel, check for old "type" field
          const legacyType = typeof data?.type === 'string' ? data.type : null
          const effectiveChannel = channel !== 'log' && channel !== 'stderr' && channel !== 'progress'
            ? (legacyType === 'stdout' ? 'log' : 'log')
            : channel
          
          if (effectiveChannel === 'log') {
            const chunk = typeof data?.chunk === 'string' ? data.chunk : ''
            if (chunk) execLog.applyToolOutput(tcId, chunk)
          } else if (effectiveChannel === 'stderr') {
            const chunk = typeof data?.chunk === 'string' ? data.chunk : ''
            if (chunk) execLog.applyToolStderr(tcId, chunk)
          } else if (effectiveChannel === 'progress') {
            const progress = data?.progress && typeof data.progress === 'object' ? data.progress : null
            if (progress) execLog.applyToolProgress(tcId, progress)
          }
          return
        }

        if (kind === 'tool_call_result') {
          const tcId = typeof data?.tool_call_id === 'string' ? data.tool_call_id : ''
          const meta = tcId ? toolArgsByIdRef.current[tcId] : undefined
          const toolName = meta?.tool_name || (typeof data?.tool_name === 'string' ? data.tool_name : '')
          const args = meta?.arguments
          const result = data?.result
          const targetMsgId = typeof data?.message_id === 'string' && data.message_id ? String(data.message_id) : null

          execLog.applyToolResult(tcId, result, toolName)
          // DB-first correction point: tool finished implies state may transition to Complete
          void runSnapshot.refresh()

          setMessages((prev) => {
            const next = [...prev]
            let i = -1
            if (targetMsgId) i = next.findIndex((m) => m.role === 'assistant' && m.id === targetMsgId)
            if (i === -1) {
              for (let k = next.length - 1; k >= 0; k--) {
                if (next[k].role === 'assistant') {
                  i = k
                  break
                }
              }
            }
            if (i === -1) {
              const placeholderId = targetMsgId || `asst_${String(seq ?? Math.random())}`
              next.push({ id: placeholderId, role: 'assistant', content: '', status: 'streaming', thinking: '', thinkingOpen: false, toolCalls: [] })
              i = next.length - 1
            }
            const toolCalls = next[i].toolCalls || []
            const idx = toolCalls.findIndex((tc) => tc.tool_call_id === tcId)
            const appr = tcId ? approvalByToolCallIdRef.current[tcId] : undefined
            const resultApprovalId = typeof (result as any)?.approval_id === 'string' && (result as any).approval_id.startsWith('appr_') ? (result as any).approval_id : undefined
            const approvalId = resultApprovalId || appr?.approval_id
            if (resultApprovalId && tcId && !approvalByToolCallIdRef.current[tcId]) {
              approvalByToolCallIdRef.current[tcId] = { approval_id: resultApprovalId, tool_name: toolName, arguments: args, preview: (result as any)?.preview }
            }
            const isApprovalRequired =
              (typeof result?.error_type === 'string' && result.error_type === 'ApprovalRequired') ||
              (typeof (result as any)?.status === 'string' && (result as any).status === 'proposed') ||
              (typeof (result as any)?.approval_id === 'string' && (result as any).approval_id.startsWith('appr_'))
            const status = (isApprovalRequired ? ('approval_required' as const) : ('done' as const))
            const nextItem = { tool_call_id: tcId, tool_name: toolName, arguments: args, result, status, approval_id: approvalId }
            if (idx >= 0) toolCalls[idx] = { ...toolCalls[idx], ...nextItem }
            else if (tcId && toolName) toolCalls.push(nextItem)
            next[i] = { ...next[i], toolCalls }
            return next
          })
        }
```

## 7. 完整执行流程图

```
┌─────────────────┐
│  LLM 生成工具调用 │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ runner.py        │
│ - 写入 tool_trace│
│   (running)      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ tool_runtime.    │
│ execute()        │
│ - 发布           │
│   tool_call_     │
│   started        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ _execute_inner() │
│                 │
│ WriteFile/      │
│ SearchReplace:  │
│ - 验证参数      │
│ - _stash_       │
│   approval_     │
│   required()    │
│ - 抛出           │
│   Approval      │
│   Suspended     │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
    ▼         ▼
┌────────┐ ┌──────────────┐
│ 正常执行 │ │ ApprovalSuspended│
│        │ │                │
│ 发布    │ │ - 写入 tool_trace │
│ tool_   │ │   (approval_     │
│ call_   │ │    required)     │
│ output  │ │ - 发布           │
│        │ │   tool_approval_  │
│ 发布    │ │   required       │
│ tool_   │ │ - 结束本轮       │
│ call_   │ │   执行           │
│ result  │ └──────────────────┘
└────────┘
```

**审批流程：**
```
┌─────────────────┐
│ 用户点击审批按钮 │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ API: approve_    │
│ tool_call        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ execute_approval│
│ _decision()      │
│ - 标记 approved  │
│ - _apply_file_  │
│   change()      │
│ - 标记 executed  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ 发布             │
│ tool_call_result │
│ (ok: true)       │
└─────────────────┘
```

## 8. 关键设计点总结

### 8.1 DB-First 架构
- 所有事件先写入 DB，再通过 EventBus 发布到 SSE
- 前端可以从 execution_log API 完整恢复历史状态

### 8.2 审批机制
- WriteFile/SearchReplace/DeleteFile/RestoreFile/PermanentDeleteFile/Bash 采用 Propose Mode
- 通过 `ApprovalSuspended` 异常实现控制流暂停
- 审批信息存储在 `tool_approvals` 表

### 8.3 流式输出
- 统一的 `emit_tool_stream()` 接口
- 支持 log/stderr/progress 三种通道
- 前端通过 SSE 实时接收并更新 Evidence

### 8.4 状态管理
- `tool_trace` 消息记录工具执行状态（running/approval_required/done/error）
- `tool_result` 消息记录最终结果
- Evidence 通过 execution_log API 聚合所有事件

### 8.5 错误处理
- 工具错误不会中断整个对话轮次
- 错误信息包含 `hint` 字段，帮助 LLM 自我修复
- 前端区分 `ApprovalRequired`、`UserRejected`、普通错误

### 8.6 实时反馈优化
- **审批执行反馈**：WriteFile/SearchReplace 审批通过后立即发送流式日志，确保 Crystal Trace 实时显示执行结果
- **灵动点实时更新**：前端 `islandDerived` 使用 `execLog.stats` 作为实时状态源，结合数据库快照，解决更新延迟问题
- **兜底逻辑**：前端 `applyToolResult` 在缺少流式输出时自动生成状态描述，避免显示 "No output"
