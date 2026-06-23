# 调研报告：文件系统记忆与 Skill-Plan-Tool 融合

## 项目概览

本次调研深入分析了两个项目：
1. **planning-with-files** - Manus 风格的文件系统记忆模式
2. **opencode** - 开源 AI 编程代理，展示了 agent/skill/tool 的融合

---

## 一、planning-with-files 项目深度分析

### 1.1 核心设计理念

#### 文件系统作为外部记忆（Filesystem as External Memory）

**核心公式：**
```
Context Window = RAM (volatile, limited)
Filesystem = Disk (persistent, unlimited)

→ Anything important gets written to disk.
```

**关键洞察：**
- Markdown 文件是"磁盘上的工作记忆"（working memory on disk）
- 上下文窗口有限且易失，文件系统持久且无限
- 重要信息必须写入磁盘，而不是塞进上下文

#### 三文件模式（3-File Pattern）

每个复杂任务创建三个文件：

1. **`task_plan.md`** - 阶段跟踪和进度
   - 目标（Goal）
   - 阶段（Phases）及状态（pending/in_progress/complete）
   - 关键问题（Key Questions）
   - 决策记录（Decisions Made）
   - 错误记录（Errors Encountered）

2. **`findings.md`** - 研究和发现
   - 需求（Requirements）
   - 研究发现（Research Findings）
   - 技术决策（Technical Decisions）
   - 遇到的问题（Issues Encountered）
   - 资源（Resources）
   - 视觉/浏览器发现（Visual/Browser Findings）

3. **`progress.md`** - 会话日志和测试结果
   - 会话日期
   - 每个阶段的详细日志
   - 测试结果表
   - 错误日志（带时间戳）
   - 5-问题重启检查

### 1.2 Prompt 设计精髓

#### 关键规则（Critical Rules）

**1. 先创建计划（Create Plan First）**
```
Never start a complex task without task_plan.md. Non-negotiable.
```
- 在开始任何工作之前，必须先创建 `task_plan.md`
- 这是不可协商的规则

**2. 2-Action 规则（The 2-Action Rule）**
```
After every 2 view/browser/search operations, IMMEDIATELY save key findings to text files.
```
- 防止视觉/多模态信息丢失
- 浏览器结果、截图等不会持久化，必须立即转换为文本

**3. 决策前重读（Read Before Decide）**
```
Before major decisions, read the plan file. This keeps goals in your attention window.
```
- 通过重读计划文件，将目标重新带入注意力窗口
- 解决"迷失在中间"（lost in the middle）问题

**4. 行动后更新（Update After Act）**
```
After completing any phase:
- Mark phase status: in_progress → complete
- Log any errors encountered
- Note files created/modified
```

**5. 记录所有错误（Log ALL Errors）**
```
Every error goes in the plan file. This builds knowledge and prevents repetition.
```
- 错误是学习信号，必须记录
- 防止重复相同的错误

**6. 永不重复失败（Never Repeat Failures）**
```
if action_failed:
    next_action != same_action
```
- 跟踪尝试过的操作
- 改变方法，而不是重复失败的操作

#### 3-Strike 错误协议

```
ATTEMPT 1: Diagnose & Fix
  → Read error carefully
  → Identify root cause
  → Apply targeted fix

ATTEMPT 2: Alternative Approach
  → Same error? Try different method
  → Different tool? Different library?
  → NEVER repeat exact same failing action

ATTEMPT 3: Broader Rethink
  → Question assumptions
  → Search for solutions
  → Consider updating the plan

AFTER 3 FAILURES: Escalate to User
  → Explain what you tried
  → Share the specific error
  → Ask for guidance
```

#### 读/写决策矩阵

| 情况 | 行动 | 原因 |
|------|------|------|
| 刚写完文件 | 不要读 | 内容仍在上下文中 |
| 查看图片/PDF | 立即写发现 | 多模态→文本，否则丢失 |
| 浏览器返回数据 | 写入文件 | 截图不会持久化 |
| 开始新阶段 | 读计划/发现 | 如果上下文陈旧，重新定位 |
| 发生错误 | 读相关文件 | 需要当前状态来修复 |
| 中断后恢复 | 读所有规划文件 | 恢复状态 |

#### 5-问题重启测试（5-Question Reboot Test）

如果模型能回答这5个问题，说明上下文管理是可靠的：

| 问题 | 答案来源 |
|------|----------|
| Where am I? | task_plan.md 中的当前阶段 |
| Where am I going? | 剩余阶段 |
| What's the goal? | 计划中的目标声明 |
| What have I learned? | findings.md |
| What have I done? | progress.md |

### 1.3 Hooks 机制（自动化引导）

#### SessionStart Hook
```yaml
SessionStart:
  - hooks:
      - type: command
        command: "echo '[planning-with-files] Ready. Auto-activates for complex tasks, or invoke manually with /planning-with-files'"
```

#### PreToolUse Hook（注意力操作）
```yaml
PreToolUse:
  - matcher: "Write|Edit|Bash"
    hooks:
      - type: command
        command: "cat task_plan.md 2>/dev/null | head -30 || true"
```
- **目的**：在执行 Write/Edit/Bash 操作前，自动读取 `task_plan.md` 的前30行
- **效果**：将目标重新带入注意力窗口，防止目标漂移

#### PostToolUse Hook（提醒更新）
```yaml
PostToolUse:
  - matcher: "Write|Edit"
    hooks:
      - type: command
        command: "echo '[planning-with-files] File updated. If this completes a phase, update task_plan.md status.'"
```
- **目的**：在文件更新后提醒更新阶段状态

#### Stop Hook（完成验证）
```yaml
Stop:
  - hooks:
      - type: command
        command: "${CLAUDE_PLUGIN_ROOT}/scripts/check-complete.sh"
```
- **目的**：在停止前验证所有阶段是否完成
- **脚本逻辑**：检查所有阶段的 status，确保都是 `complete`

### 1.4 Manus 六大原则

#### Principle 1: Design Around KV-Cache
- KV-cache 命中率是生产 AI 代理最重要的指标
- 100:1 的输入输出 token 比例
- 缓存 token: $0.30/MTok vs 未缓存: $3/MTok（10倍成本差异）
- **实现**：保持 prompt 前缀稳定，不在系统 prompt 中使用时间戳，使上下文 APPEND-ONLY

#### Principle 2: Mask, Don't Remove
- 不要动态移除工具（会破坏 KV-cache）
- 使用 logit masking 代替

#### Principle 3: Filesystem as External Memory
- Markdown 是"磁盘上的工作记忆"
- **压缩必须可恢复**：保留 URL（即使丢弃网页内容），保留文件路径（即使丢弃文档内容）

#### Principle 4: Manipulate Attention Through Recitation
- 问题：约50个工具调用后，模型会忘记原始目标（"迷失在中间"效应）
- 解决方案：在每次决策前重读 `task_plan.md`，目标出现在注意力窗口
```
Start of context: [Original goal - far away, forgotten]
...many tool calls...
End of context: [Recently read task_plan.md - gets ATTENTION!]
```

#### Principle 5: Keep the Wrong Stuff In
- "保留错误的转向在上下文中"
- 失败的操作和堆栈跟踪让模型隐式更新信念
- 减少错误重复
- **错误恢复是"真正代理行为的最清晰信号之一"**

#### Principle 6: Don't Get Few-Shotted
- "统一性滋生脆弱性"
- 问题：重复的动作-观察对导致漂移和幻觉
- 解决方案：引入受控变化，稍微改变措辞，不要盲目复制粘贴模式

### 1.5 Skill-Plan-Tool 融合机制

#### Skill 定义（SKILL.md）
- **描述**：实现 Manus 风格的文件规划模式
- **触发条件**：复杂任务（>5 个工具调用）
- **允许的工具**：Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch
- **用户可调用**：`/planning-with-files`

#### Plan（task_plan.md）
- **作用**：任务路线图，阶段跟踪
- **更新时机**：每个阶段完成后
- **被读取时机**：PreToolUse hook 自动读取（每次 Write/Edit/Bash 前）

#### Tool 使用模式
- **Write**：创建和更新三个规划文件
- **Read**：在决策前读取计划文件（注意力操作）
- **Edit**：更新阶段状态、记录错误
- **Bash**：运行检查脚本（check-complete.sh）

#### 融合流程
```
1. Skill 激活 → 创建 task_plan.md（Plan）
2. PreToolUse Hook → 自动读取 task_plan.md（注意力操作）
3. Tool 执行 → Write/Edit 操作
4. PostToolUse Hook → 提醒更新状态
5. Stop Hook → 验证完成（使用 Bash 工具运行脚本）
```

---

## 二、opencode 项目深度分析

### 2.1 Agent-Skill-Tool 架构

#### Agent（代理）
opencode 定义了多个专用代理：

1. **build** - 默认代理，完整访问权限，用于开发工作
2. **plan** - 只读代理，用于分析和代码探索
   - 默认拒绝文件编辑
   - 运行 bash 命令前请求权限
   - 适合探索不熟悉的代码库或规划更改
3. **general** - 子代理，用于复杂搜索和多步骤任务
   - 可通过 `@general` 在消息中调用

#### Skill（技能）
技能是特定领域的专业知识，通过 `.md` 文件定义：

**示例：docs.md**
```markdown
---
description: ALWAYS use this when writing docs
color: "#38A3EE"
---

You are an expert technical documentation writer
...
```

**特点：**
- 通过 `description` 描述何时使用
- 通过 `color` 进行视觉区分
- 包含领域特定的 prompt 指令

#### Tool（工具）
工具是具体的功能实现：

**示例：github-triage**
```markdown
---
description: Use this tool to assign and/or label a Github issue.
---

Use this tool to assign and/or label a Github issue.
You can assign the following users: ...
You can use the following labels: ...
```

**特点：**
- 工具描述清晰说明用途
- 列出可用选项（用户、标签等）
- 包含使用规则和决策逻辑

### 2.2 Agent-Skill-Tool 融合模式

#### 模式 1：Agent 选择 Skill
```
用户请求 → Agent 判断 → 选择合适的 Skill → 应用 Skill 的 prompt
```

**示例：**
- 用户请求写文档 → `docs` agent 激活 → 应用 `docs.md` skill

#### 模式 2：Agent 使用 Tool
```
Agent 需要执行操作 → 选择合适的 Tool → 使用 Tool 的描述作为 prompt 的一部分
```

**示例：**
- `triage` agent → 使用 `github-triage` tool → 根据 tool 描述进行标记和分配

#### 模式 3：Tool 限制 Agent
```yaml
tools:
  "*": false
  "github-pr-search": true
```
- Agent 只能使用指定的工具
- 其他工具被禁用

#### 模式 4：Subtask 模式
```yaml
---
description: git commit and push
model: opencode/glm-4.6
subtask: true
---
```
- `subtask: true` 表示这是一个子任务
- 可以独立执行，也可以被其他 agent 调用

### 2.3 Prompt 设计特点

#### 简洁性
- 避免冗长
- 使用简洁的指令
- 重点突出关键规则

#### 具体性
- 提供具体的示例
- 列出可用的选项（用户、标签等）
- 明确决策规则

#### 上下文感知
- 根据输入动态调整行为
- 考虑当前状态（如 `CURRENT_PR_NUMBER`）

#### 错误处理
- 明确说明何时说"没有找到"
- 提供回退策略（如"如果不确定，分配给 rekram1-node"）

---

## 三、两个项目的对比与融合

### 3.1 共同点

1. **文件系统作为记忆**
   - planning-with-files：显式的三文件模式
   - opencode：通过 agent/skill 隐式使用文件系统

2. **结构化 Prompt**
   - 都使用 Markdown 文件定义行为
   - 都包含元数据（description, mode, tools 等）

3. **自动化机制**
   - planning-with-files：使用 Hooks 自动触发
   - opencode：通过 agent 选择自动应用 skill

### 3.2 差异点

| 维度 | planning-with-files | opencode |
|------|---------------------|----------|
| **焦点** | 文件系统记忆模式 | Agent-Skill-Tool 架构 |
| **Plan** | 显式的 task_plan.md | 隐式在 agent 行为中 |
| **自动化** | Hooks（PreToolUse, PostToolUse） | Agent 选择机制 |
| **记忆管理** | 三文件模式（显式） | 通过 agent 状态（隐式） |
| **适用场景** | 复杂任务规划 | 代码库操作和 GitHub 管理 |

### 3.3 融合建议

#### 建议 1：在 opencode 中引入 planning-with-files 模式
- 为复杂任务自动创建 `task_plan.md`
- 使用 PreToolUse hook 在决策前读取计划
- 使用 PostToolUse hook 提醒更新状态

#### 建议 2：在 planning-with-files 中引入 agent 概念
- 为不同类型的任务定义专用 agent
- 每个 agent 有自己的 skill 集合
- 通过 agent 选择自动应用合适的规划模式

#### 建议 3：统一的 Skill-Plan-Tool 框架
```
Skill（技能定义）
  ↓
Plan（任务规划，文件系统记忆）
  ↓
Tool（具体操作）
```

**融合架构：**
```
Agent（代理选择）
  ↓
Skill（领域知识 + 规划模式）
  ↓
Plan（task_plan.md, findings.md, progress.md）
  ↓
Tool（具体工具调用）
  ↓
Hooks（自动化引导）
```

---

## 四、核心设计原则总结

### 4.1 文件系统记忆原则

1. **持久化优先**
   - 重要信息写入文件，不依赖上下文
   - 文件系统 = 磁盘（持久、无限）
   - 上下文窗口 = RAM（易失、有限）

2. **结构化存储**
   - 使用 Markdown 文件（人类可读）
   - 分离关注点（plan/findings/progress）
   - 使用表格和列表结构化数据

3. **可恢复性**
   - 保留指针（URL、文件路径）
   - 即使压缩内容，也要保留引用
   - 支持"重启测试"（5-问题检查）

### 4.2 注意力操作原则

1. **决策前重读**
   - PreToolUse hook 自动读取计划
   - 将目标重新带入注意力窗口
   - 解决"迷失在中间"问题

2. **阶段更新**
   - 每个阶段完成后更新状态
   - PostToolUse hook 提醒更新
   - 保持进度可见

3. **错误记录**
   - 所有错误记录在计划文件中
   - 防止重复相同的错误
   - 错误是学习信号

### 4.3 Skill-Plan-Tool 融合原则

1. **Skill 定义领域知识**
   - 何时使用（description）
   - 如何使用（prompt 指令）
   - 视觉标识（color）

2. **Plan 管理任务状态**
   - 目标（Goal）
   - 阶段（Phases）
   - 决策（Decisions）
   - 错误（Errors）

3. **Tool 执行具体操作**
   - 工具描述清晰
   - 列出可用选项
   - 包含决策规则

4. **自动化连接**
   - Hooks 自动触发
   - Agent 自动选择
   - 状态自动更新

---

## 五、实践建议

### 5.1 实现文件系统记忆

1. **创建三文件模板**
   - `task_plan.md` - 任务规划
   - `findings.md` - 研究发现
   - `progress.md` - 进度日志

2. **实现 Hooks**
   - PreToolUse：决策前读取计划
   - PostToolUse：操作后提醒更新
   - Stop：完成前验证

3. **实现检查脚本**
   - `check-complete.sh` - 验证所有阶段完成
   - `init-session.sh` - 初始化规划文件

### 5.2 实现 Skill-Plan-Tool 融合

1. **定义 Skill**
   - 创建 `.md` 文件定义技能
   - 包含 description、prompt 指令
   - 指定可用的工具

2. **创建 Plan 机制**
   - 自动创建规划文件
   - 提供模板
   - 实现更新逻辑

3. **集成 Tool**
   - 工具描述清晰
   - 列出选项和规则
   - 支持自动化调用

### 5.3 Prompt 设计最佳实践

1. **简洁明确**
   - 避免冗长
   - 重点突出
   - 使用示例

2. **结构化**
   - 使用表格
   - 使用列表
   - 使用分隔符

3. **自动化友好**
   - 支持 Hooks
   - 支持脚本检查
   - 支持状态查询

---

## 六、关键洞察

### 6.1 文件系统记忆的核心价值

1. **持久性**
   - 上下文会重置，文件不会
   - 支持跨会话工作
   - 支持中断和恢复

2. **可扩展性**
   - 上下文有限，文件系统无限
   - 可以存储大量信息
   - 可以组织复杂结构

3. **可读性**
   - Markdown 人类可读
   - 便于调试和审查
   - 便于协作

### 6.2 注意力操作的核心价值

1. **防止目标漂移**
   - 约50个工具调用后，模型会忘记原始目标
   - 重读计划将目标重新带入注意力窗口
   - 保持任务聚焦

2. **提升决策质量**
   - 决策前有完整上下文
   - 了解当前阶段和目标
   - 避免重复错误

### 6.3 Skill-Plan-Tool 融合的核心价值

1. **模块化**
   - Skill 定义领域知识
   - Plan 管理任务状态
   - Tool 执行具体操作

2. **自动化**
   - Agent 自动选择 Skill
   - Hooks 自动触发操作
   - 状态自动更新

3. **可扩展性**
   - 易于添加新的 Skill
   - 易于添加新的 Tool
   - 易于创建新的 Plan 模式

---

## 七、Manus 上下文工程策略详解

### 7.1 策略一：上下文压缩（Context Reduction）

#### 压缩（Compaction）
```
工具调用有两种表示：
├── FULL: 原始工具内容（存储在文件系统中）
└── COMPACT: 仅引用/文件路径

规则：
- 对 STALE（较旧的）工具结果应用压缩
- 保持 RECENT（最近的）结果完整（以指导下一个决策）
```

**实现要点：**
- 旧的结果只保留文件路径或引用
- 新的结果保留完整内容
- 平衡上下文大小和信息完整性

#### 摘要化（Summarization）
- 当压缩达到收益递减时应用
- 使用完整的工具结果生成摘要
- 创建标准化的摘要对象

### 7.2 策略二：上下文隔离（Context Isolation - 多代理）

#### 架构
```
┌─────────────────────────────────┐
│         PLANNER AGENT           │
│  └─ 分配任务给子代理             │
├─────────────────────────────────┤
│       KNOWLEDGE MANAGER         │
│  └─ 审查对话                     │
│  └─ 确定文件系统存储             │
├─────────────────────────────────┤
│      EXECUTOR SUB-AGENTS        │
│  └─ 执行分配的任务               │
│  └─ 拥有自己的上下文窗口         │
└─────────────────────────────────┘
```

**关键洞察：**
- Manus 最初使用 `todo.md` 进行任务规划
- 发现约33%的操作时间花在更新 todo.md 上
- 转向专用规划代理调用执行子代理

**优势：**
- 每个子代理有独立的上下文窗口
- 规划代理专注于任务分配
- 知识管理器专注于信息存储

### 7.3 策略三：上下文卸载（Context Offloading）

#### 工具设计原则
- 使用 <20 个原子函数
- 将完整结果存储在文件系统中，而不是上下文中
- 使用 `glob` 和 `grep` 进行搜索
- **渐进式披露**：仅在需要时加载信息

**实现模式：**
```
1. 工具返回文件路径或引用
2. 需要详细信息时，读取文件
3. 使用 glob/grep 搜索，而不是在上下文中搜索
```

### 7.4 代理循环（Agent Loop）

Manus 在连续的7步循环中运行：

```
┌─────────────────────────────────────────┐
│  1. ANALYZE CONTEXT                      │
│     - 理解用户意图                        │
│     - 评估当前状态                        │
│     - 审查最近的观察                      │
├─────────────────────────────────────────┤
│  2. THINK                                │
│     - 我应该更新计划吗？                  │
│     - 下一个逻辑行动是什么？              │
│     - 有阻塞吗？                          │
├─────────────────────────────────────────┤
│  3. SELECT TOOL                          │
│     - 选择一个工具                        │
│     - 确保参数可用                        │
├─────────────────────────────────────────┤
│  4. EXECUTE ACTION                       │
│     - 工具在沙箱中运行                    │
├─────────────────────────────────────────┤
│  5. RECEIVE OBSERVATION                  │
│     - 结果追加到上下文                    │
├─────────────────────────────────────────┤
│  6. ITERATE                              │
│     - 返回步骤1                           │
│     - 继续直到完成                        │
├─────────────────────────────────────────┤
│  7. DELIVER OUTCOME                      │
│     - 向用户发送结果                      │
│     - 附加所有相关文件                    │
└─────────────────────────────────────────┘
```

### 7.5 关键约束

- **单动作执行**：每轮一个工具调用，无并行执行
- **计划是必需的**：代理必须始终知道：目标、当前阶段、剩余阶段
- **文件是记忆**：上下文 = 易失，文件系统 = 持久
- **永不重复失败**：如果操作失败，下一个操作必须不同
- **通信是工具**：消息类型：`info`（进度）、`ask`（阻塞）、`result`（终端）

### 7.6 Manus 统计数据

| 指标 | 值 |
|------|-----|
| 每个任务的平均工具调用 | ~50 |
| 输入输出 token 比例 | 100:1 |
| 收购价格 | 20亿美元 |
| 达到1亿美元收入的时间 | 8个月 |
| 自发布以来的框架重构次数 | 5次 |

---

## 八、参考资料

### planning-with-files
- [GitHub Repository](https://github.com/OthmanAdi/planning-with-files)
- [Manus Context Engineering Blog](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)
- [Claude Code Plugin Documentation](https://code.claude.com/docs/en/plugins)

### opencode
- [GitHub Repository](https://github.com/anomalyco/opencode)
- [OpenCode Documentation](https://opencode.ai/docs)
- [OpenCode Agents Documentation](https://opencode.ai/docs/agents)

---

## 八、总结

本次调研深入分析了两个项目在文件系统记忆和 Skill-Plan-Tool 融合方面的设计：

1. **planning-with-files** 展示了如何通过三文件模式和 Hooks 机制实现文件系统记忆
2. **opencode** 展示了如何通过 Agent-Skill-Tool 架构实现模块化和自动化

两者的核心思想可以融合：
- 使用文件系统作为持久化记忆
- 通过 Hooks 实现注意力操作
- 通过 Skill-Plan-Tool 实现模块化和自动化

这些设计原则和实践建议可以应用于 Atoms-next 项目，提升 AI 代理的长期记忆能力和任务规划能力。
