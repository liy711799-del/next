# Claude Code Hooks 深度指南：自动化、规范与动态上下文

## 1. 核心理念 (Philosophy)

Claude Code Hooks 是为了消除开发过程中的“摩擦力”而设计的触发机制。其核心理念在于：

*   **自动化 (Automation)**：消除重复性的手动步骤（如格式化、运行测试）。
*   **规范化 (Enforcement)**：自动实施项目特定的规则和安全守卫（Guardrails），而非依赖人工记忆。
*   **动态化 (Dynamic Context)**：在会话中按需注入实时上下文（如 Git 状态、Todo 列表、Sprint 优先级），保持 AI 的高度感知。

## 2. 八大 Hook 类型及应用场景

| Hook 类型 | 触发时机 | 典型用途 |
| :--- | :--- | :--- |
| **PreToolUse** | 工具执行前 | 拦截危险命令、校验路径、自动批准安全操作 |
| **PermissionRequest** | 权限确认对话框出现前 | 自动批准测试命令、屏蔽敏感文件访问 |
| **PostToolUse** | 工具成功完成后 | 运行格式化工具（Prettier）、触发 Linter、记录审计日志 |
| **SessionStart** | 会话开始或恢复时 | 注入 Git 状态、加载 Todo 列表、设置环境变量 |
| **UserPromptSubmit** | 提交 Prompt 后，处理前 | 注入当前 Sprint 背景、验证请求合法性、添加动态日志 |
| **Stop** | Claude 完成响应，等待输入前 | 验证任务是否真正完成、检查代码是否编译通过 |
| **SubagentStop** | 子智能体（Task 工具）完成时 | 验证子智能体输出质量、触发后续动作 |
| **PreCompact** | 上下文压缩前 | 备份完整对话副本、提取并保存关键决策 |

## 3. 配置与优先级

Hooks 可以在三个层面进行配置，JSON 格式如下：

*   **项目级**: `.claude/settings.json` (团队共享)
*   **本地级**: `.claude/settings.local.json` (个人私有配置)
*   **用户级**: `~/.claude/settings.json` (全局适用)

**优先级顺序**: 项目级 > 本地级 > 用户级。

## 4. 关键语法与代码实现

### 4.1 匹配器语法 (Matcher Syntax)
用于过滤触发 Hook 的工具。
*   `"Write"`: 仅匹配 Write 工具。
*   `"Write|Edit"`: 匹配 Write 或 Edit 工具。
*   `"Bash(npm test*)"`: 匹配带有特定参数的 Bash 命令。
*   `"*"`: 匹配所有工具。

### 4.2 结构化响应 (Structured Response)
Hook 通过 `stdout` 返回 JSON 控制行为：
*   `decision`: `approve`, `block`, `allow`, `deny`。
*   `reason`: 显示给 Claude 的原因。
*   `continue`: (仅用于 Stop) 是否强制 Claude 继续工作。
*   `updatedInput`: 在执行前修改工具参数。

### 4.3 核心配置示例

#### 自动格式化 (PostToolUse)
```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "prettier --write \"$CLAUDE_TOOL_INPUT_FILE_PATH\""
          }
        ]
      }
    ]
  }
}
```

#### 注入动态上下文 (SessionStart)
```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "git status --short && echo '---' && cat TODO.md"
          }
        ]
      }
    ]
  }
}
```

#### 拦截危险操作 (PreToolUse)
```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "if [[ \"$CLAUDE_TOOL_INPUT_COMMAND\" == *\"rm -rf\"* ]]; then exit 2; fi"
          }
        ]
      }
    ]
  }
}
```

## 5. 调试与安全

*   **调试**: 每一个 Hook 都会收到一个 `transcript_path` 指向 session 的 JSONL 历史文件。可以使用 `tail -f` 实时监控。
*   **安全**: 修改 Hook 配置文件后，必须在 Claude Code 中通过 `/hooks` 菜单手动审核通过后才会生效，防止恶意代码静默注入。
*   **环境变量**: Hooks 可以访问 `CLAUDE_PROJECT_DIR`, `CLAUDE_CODE_REMOTE` 等环境变量。

## 6. 最佳实践

1.  **从小处着手**: 先从一个简单的格式化 Hook (PostToolUse) 开始。
2.  **防御性脚本**: 在脚本中对来自 `stdin` 的输入进行校验和清理。
3.  **使用绝对路径**: 在配置脚本命令时尽量使用绝对路径，避免环境差异。
4.  **幂等性**: 确保 Hook 操作是幂等的，多次运行不会产生副作用。
