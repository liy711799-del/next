# 08 - HITL (Human-in-the-Loop) 与隐式执行协议 (Occam's Razor HITL)

> **核心原则**：将复杂性交给 LLM，将确定性留在系统。系统不维持复杂的“审批状态机”，而是通过“提议 (Propose) -> 授权 (Approve) -> 落地 (Apply)”的自然流实现安全控制。

## 1. 设计哲学：奥卡姆剃刀

在 AI 原生系统中，我们追求交互的自然化与数据的资产化。

### 1.1 摒弃复杂性（Anti-Patterns）
- **Token 协议**：传递复杂的 approval_token 或 request_id 签名。
  - *问题*：增加了 LLM 的认知负担，且难以在多轮对话中优雅追踪。
- **重试逻辑**：要求 LLM 收到“审批通过”后再次发起相同的 Tool Call。
  - *问题*：产生大量冗余的“Fail-then-Retry”日志，降低训练数据质量，增加推理延迟。
- **隐式状态变迁**：系统在后台偷偷修改文件而不留痕迹。
  - *问题*：LLM 无法感知环境变化的因果关系。

### 1.2 隐式执行协议 (Implicit Execution Protocol)
1. **Proposal Only**: LLM 永远不直接写文件，只提交 Proposal（通过 `WriteFile` / `ApplyPatch`）。
2. **Action IS Execution**: 用户在 UI 点击“批准”的动作，直接触发系统层面的物理执行，无需 LLM 二次介入。
3. **Clean Trace**: 执行成功后，系统向对话历史注入一条简洁的、高语义的确认消息（如 `Approved and applied change appr_xxx.`）。
4. **Natural Continuity**: LLM 看到确认消息后，从上下文中得知变更已生效，直接进行下一步任务。

---

## 2. 协议详述

### 2.1 工具提议模式 (Propose Mode)

`WriteFile` 和 `ApplyPatch` 在 Runtime 中被配置为**纯提议模式**：
- **逻辑**：校验路径安全后，将内容/补丁 Stash 到数据库（`tool_approvals` 表），分配 `approval_id`。
- **返回**：
  ```json
  {
    "status": "proposed",
    "approval_id": "appr_123",
    "message": "Change to 'path/to/file' has been proposed. Please ask user to approve."
  }
  ```

### 2.2 原子化审批与执行 (Atomic Approve & Apply)

当用户在 UI 操作时，API 层执行原子操作：
1. **Load**: 从 DB 加载被暂存的参数。
2. **Apply**: 调用 Runtime 内部函数物理更新磁盘文件。
3. **Inject**: 向当前 Thread 插入一条 User 角色消息。
4. **Resume**: 唤醒 Agent 继续运行。

### 2.3 语义化溯源 (Semantic Traceability)

注入的消息不仅是给 LLM 的指令，更是高质量的训练数据：
> **User**: Approved and applied change appr_abc123.

这行消息在对话流中清晰地建立了“修改提议”与“环境生效”之间的因果链条，消除了“幻觉”产生的可能性。

---

## 3. 安全底线：路径白名单 (Path Allowlist)

尽管有 HITL 机制，系统仍保留路径白名单作为最后一道防线：
- **允许写入**：`lab/`（包含 `lab/extracted/`, `lab/scripts/`, `lab/data/`, `lab/knowledge/`, `lab/simulations/`）、`products/`、`archive/`、`atoms/`
- **默认禁止**：`backend/`, `frontend/`, `docs/`（非生成区）, `input/`（原始输入）
- **注意**：不能直接写 `extracted/`、`simulations/` 等，必须加 `lab/` 前缀

---

## 4. 实现细节

### 4.1 前端状态识别

前端必须正确识别 `WriteFile` / `ApplyPatch` 返回的 `{status: "proposed"}` 结构，并将其视为 `approval_required` 状态，避免误判为 `done` 导致审批卡片消失。

### 4.2 文件写入位置

所有通过 HITL 批准的文件写入操作，实际落地到**项目 workspace**（`${ATOMS_DATA_ROOT}/projects/{project_id}/workspace/`），而非仓库根目录。用户可通过 UI 右上角 Files 面板查看。

---

## 5. 预期效果

1. **LLM 体验**：极简，无感。调用工具 -> 看到结果 -> 任务完成。
2. **系统复杂度**：从 O(N) 降为 O(1)。不需要维护复杂的 Token 签名或 Retry 逻辑。
3. **数据质量**：对话流即资产，无冗余噪音，完美契合自进化闭环。
