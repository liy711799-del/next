# 测试策略（先 API，后 E2E）

本项目要求 **先定义测试用例与预期结果**，再进行实现。禁止“边写边补”。

## API 测试清单（示例）

以下为最小可行的 API 验证脚本（无 mock）：

### 1) 创建项目

```bash
curl -sS -X POST http://localhost:8000/api/projects \
  -H 'Content-Type: application/json' \
  -d '{"name":"demo"}'
```

**预期输出**：包含 `project_id`，非空字符串。

### 2) 创建运行

```bash
curl -sS -X POST http://localhost:8000/api/projects/<project_id>/runs \
  -H 'Content-Type: application/json' \
  -d '{"name":"run-1","dataset_dir":null}'
```

**预期输出**：包含 `run_id`，`llm_profile_id` 可为空。

### 3) 获取运行信息

```bash
curl -sS http://localhost:8000/api/projects/<project_id>/runs/<run_id>
```

**预期输出**：`project_id` 与 `run_id` 匹配，`last_event_seq` 为数字或 0。

### 4) 发送输入并检查事件

```bash
curl -sS -X POST http://localhost:8000/api/projects/<project_id>/runs/<run_id>/input \
  -H 'Content-Type: application/json' \
  -d '{"text":"hello"}'

curl -sS "http://localhost:8000/api/projects/<project_id>/runs/<run_id>/events?since_seq=0&limit=50"
```

**预期输出**：`events` 列表中出现 `chat_message_user` 或 `chat_message_*` 相关事件。

### 5) SSE 连接

```bash
curl -N "http://localhost:8000/api/projects/<project_id>/runs/<run_id>/stream?since_seq=0"
```

**预期输出**：持续输出 `event: timeline_event`，包含 `seq` 与 `kind`。

## E2E 测试清单（示例）

- 创建项目与运行 -> 进入 `ChatPage`。
- 输入文本 -> 收到流式消息 + tool 状态变化。
- 打开文件树 -> 能查看 `atoms/skills/.../SKILL.md`。
- 审批流：触发工具 -> `approval_required` -> 手动批准 -> 看到结果事件。
