# Tool 设计与运行规范（算法侧核心职责）

Tool 的 **设计与运行策略** 归算法侧负责；后端仅提供执行容器与审计通道。

## Tool 生命周期

1. **定义**：算法侧设计 tool schema（输入输出、约束、可解释性）。
2. **选择**：模型根据上下文选择调用。
3. **执行**：后端 `ToolRuntime` 执行并发布事件。
4. **审计**：事件落库 + SSE 推送，前端可回放与可视化。

## 现有 Tool 列表

见 `backend/app/agentbase/tools/registry.py`，当前包括：

- `CompactContext`
- `ListDir`
- `ReadFile`
- `WriteFile`
- `SearchReplace`
- `Bash`
- `Grep`
- `AnalyzeImage`
- `CreatePlan`
- `UpdatePlan`
- `CheckPlan`
- `FinishPlan`

## 审批与安全边界

在 `backend/app/agentbase/tools/runtime.py` 中：

- `WriteFile` / `SearchReplace` / `Bash` 默认进入审批流程。
- 通过审批后才会物理执行（`execute_approval_decision`）。
- Path Jail 限制访问范围；写入路径白名单见 `_WRITE_ALLOWED_PREFIXES`。

## 运行时协议（来自实现）

- **事件序列**：执行前发布 `tool_call_started`，成功发布 `tool_call_result`，异常发布 `tool_call_failed`。
- **输出通道**：通过 `tool_call_output` 事件输出 `log` / `stderr` / `progress`。
- **参数规整**：`coerce_tool_args` 统一将 `arguments` 规整为 dict，JSON 解析失败时返回结构化诊断。

## 审批流细节（来自实现）

- **提案**：`WriteFile` / `SearchReplace` / `Bash` 会生成审批单并抛出 `ApprovalSuspended`。
- **执行**：`execute_approval_decision` 仅处理审批后的执行，保证幂等。
- **一致性校验**：审批执行时对参数进行严格匹配，避免“先审批后改参数”。

## 执行侧实现约束

- **Path Jail**：`resolve_path` 将 `/` 视为 workspace 根，拒绝 `..` 与 `~`。
- **写入白名单**：仅允许 `lab/`、`products/`、`archive/`、`atoms/`，以及根 `ATOMS.md`。
- **Bash 执行**：使用 PTY 确保实时输出；通过 `tool_call_output` 输出日志与心跳进度。
- **视觉理解**：`AnalyzeImage` 读取 workspace 内图片并调用视觉模型；支持超限图片自动压缩/缩放，输出以 tool_result 回写并可回放。

## 设计原则

- **可解释**：Tool 输出必须可追溯（日志、事件、进度）。
- **可回放**：依赖 DB-first 事件流重放。
- **最小副作用**：任何不可逆操作必须走审批。
- **一致性**：输出结构稳定，避免前端适配成本。
- **最小负担**：视觉模型调用保持工具局部输入，避免重复注入完整历史上下文。
