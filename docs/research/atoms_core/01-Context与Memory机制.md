# ATOMS-Core Context 与 Memory 机制设计

## 1. 同心圆上下文模型 (Concentric Context Model)

ATOMS-Core 放弃了复杂的向量数据库检索（RAG）作为核心上下文机制，而是采用更符合直觉、更可控的**同心圆模型**。上下文由内向外分为五层，每一层具有不同的生命周期和更新频率。

### L0: System Context (系统级)
*   **定义**：Agent 的“出厂设置”与核心人格。
*   **内容**：
    *   身份定义 ("You are ATOMS...")。
    *   基础行为准则 (First Principles, Security, Style)。
    *   核心 Tool 定义。
*   **载体**：`system_prompt` (Hardcoded / Config file)。
*   **生命周期**：永久不变（除非系统升级）。

### L1: Project Memory (项目级)
*   **定义**：当前项目的“宪法”与长期记忆。
*   **内容**：
    *   项目架构与技术栈约束 (Python, React, Entity-Centric)。
    *   核心业务口径 (如 A-F 口径)。
    *   目录结构规范。
    *   开发工作流 (Test-Driven, etc.)。
*   **载体**：`.atoms/atoms.md`。
*   **生命周期**：随项目迭代更新，每次 Session 启动时自动注入。

### L2: Skill Context (任务级 - 按需加载)
*   **定义**：解决特定任务的“程序性知识” (SOP)。
*   **内容**：
    *   特定领域的决策树 (Decision Tree)。
    *   操作步骤 (Step-by-step Instructions)。
    *   代码模板与最佳实践。
*   **载体**：`.atoms/skills/<skill_name>/SKILL.md`。
*   **生命周期**：**按需加载 (Lazy Loading)**。只有当路由 (Router) 匹配到特定意图时，才将对应的 Skill 内容注入上下文。

### L3: Working Memory (瞬时级)
*   **定义**：当前的思维流与执行状态。
*   **内容**：
    *   用户指令与对话历史。
    *   `Plan` (Todo List) 的当前状态。
    *   Tool 执行结果 (Terminal Output, File Content)。
    *   Hook 反馈信息。
*   **载体**：Current Session Context Window。
*   **生命周期**：仅在当前 Session 有效。

### L4: Stream Memory (短期/情景级)
*   **定义**：当前会话的“潜意识流”与历史会话的审计轨迹。
*   **内容**：
    *   `active_insight.md`: 实时沉淀的思考缓冲区（Micro-Insights）。
    *   `sessions/`: 归档的历史会话日志。
*   **载体**：`.atoms/memory/stream/`。
*   **生命周期**：Session 期间活跃更新，结束后归档。

### L5: Knowledge Memory (长期/语义级)
*   **定义**：经过蒸馏和验证的“硬知识”。
*   **内容**：
    *   `domain/`: 领域通用知识（原理、公式）。
    *   `site/`: 工厂特定知识（设备参数、排班表）。
    *   `system/`: 系统自进化知识（最佳实践、反模式）。
*   **载体**：`.atoms/memory/knowledge/` (Markdown Files)。
*   **生命周期**：永久存储，支持 Git 版本控制。

---

## 2. 知识对象 Schema (Frontmatter)

为了实现“知识即文件”并支持精准检索，所有 L5 知识文档必须包含标准化的 Frontmatter。

```markdown
---
id: K-{UUID}                  # 唯一标识符
type: rule | fact | procedure | diagnosis  # 知识类型
scope: domain | site | system # 作用域
tags: [tag1, tag2]            # 语义标签
confidence: 0.8               # 置信度 (0.0-1.0)
source: "SA-Manual" | "Auto-Session-{ID}" # 来源
updated_at: 2025-12-28        # 最后更新日期
---

# 知识标题

## Context
描述该知识适用的场景。

## Content
知识的具体内容...
```

---

## 3. 上下文注入机制

为了保证 Token 效率，我们设计了动态注入机制，并**利用文件系统检索替代复杂的 VectorDB**：

1.  **Session Start**:
    *   加载 L0 (System Prompt)。
    *   读取 L1 (`atoms.md`) 的摘要或全文。
    *   读取所有 Skills 的 Metadata 注入。

2.  **Intent Matching & Knowledge Retrieval**:
    *   Agent 分析用户指令。
    *   **L5 检索**: Agent 使用 `grep` (支持 Regex) 在 `.atoms/memory/knowledge/` 中搜索相关关键词。
    *   **L4 回溯**: 如果需要上下文连贯，Agent 检索 `.atoms/memory/stream/` 中的近期记录。

3.  **Context Injection**:
    *   将检索到的高相关性 Knowledge (Frontmatter + Content Summary) 注入 L3。
    *   如果匹配到 Skill，加载对应的 `SKILL.md`。

4.  **Context Rolling**:
    *   当 L3 爆满时，优先压缩对话历史，保留 L0, L1 和当前激活的 L2/L5 知识片断。

---

## 4. 记忆持久化 (Plan State)

为了在 Session 之间保持连续性，我们使用 `PlanManager` 工具将 L3 中的关键状态（任务进度）持久化到 `.atoms/active_plan.json`。
这样，即使 Session 重置，Agent 也能通过读取 Plan 文件“恢复现场”。
