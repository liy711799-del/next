# Claude Skills 核心指南：构建与实施深度详解

## 1. 核心理念 (Philosophy)

Skills 是 Claude 生态系统中的“专业手册”。它不仅是指令，更是**持久化的、可复用的专业技能包**。

*   **程序化知识 (Procedural Knowledge)**：解决“如何做”的问题。
*   **按需加载 (Dynamic Loading)**：通过“渐进式披露”机制（见下文），在不显著消耗上下文的情况下赋予 Claude 复杂能力。
*   **领域专家 (Domain Expertise)**：封装 SOP、品牌指南、技术架构规范。

## 2. 实施架构：渐进式披露 (Progressive Disclosure)

这是 Skills 能够支持大规模、复杂能力的底层逻辑：
1.  **Metadata (约 100 tokens)**：Claude 扫描所有已加载 Skill 的 `name` 和 `description`。
2.  **Full Instructions (< 5k tokens)**：当语义匹配时，Claude 加载 `SKILL.md` 的完整指令。
3.  **External Assets**：只有在执行过程中，Claude 才会通过 `read_file` 或相关工具加载 Skill 文件夹内的脚本或参考文件。

## 3. SKILL.md 文件标准结构

一个标准的 Skill 实施文件由三部分组成：

```markdown
#---
name: your-skill-name
description: "关键：描述决定了触发逻辑。使用 Claude 视角描述触发场景、能力边界及具体输出。例如：'当用户需要...时，使用此 Skill。不适用于...'。"
# (可选) license, version 等元数据
---

# 技能标题

## 1. 概述 (Overview)
简述技能目标和核心逻辑。

## 2. 工作流决策树 (Workflow Decision Tree)
针对不同输入路径，指导 Claude 选择特定的子任务或工具。

## 3. 详细指令 (Instructions)
分阶段、步骤化的操作手册。使用 Markdown 标题和列表。

## 4. 示例 (Examples)
包含 Good/Bad 示例。对于复杂任务（如代码生成、财务报表），示例极其关键。

## 5. 错误处理与局限性 (Error Handling & Limitations)
明确告诉 Claude 什么情况下应该报错或请求用户介入。
```

## 4. 关键实施细节 (Implementation Details)

### 4.1 触发机制 (Triggering)
*   **注意**：**只有 `name` 和 `description` 影响触发**。正文指令不参与第一阶段的语义匹配。
*   **技巧**：在描述中使用动词（Extract, Analyze, Generate）和具体的场景描述，而不是堆砌关键词。

### 4.2 资源管理 (Resource Management)
*   **菜单化方法 (Menu Approach)**：不要在 `SKILL.md` 中塞入几千行文档。
*   **实现方式**：在指令中引用相对路径文件（如 `[阅读 detailed-rules.md](./detailed-rules.md)`），引导 Claude 在需要时去读取。

### 4.3 部署方式

| 平台 | 实施路径 |
| :--- | :--- |
| **Claude.ai** | 设置 (Settings) -> 功能 (Features) -> 启用 Skills -> 在 Project/Personal 中上传。 |
| **Claude Code** | 在项目根目录或插件根目录创建 `skills/` 文件夹。结构：`skills/[skill-name]/SKILL.md`。 |
| **Developer Platform** | 调用 `/v1/skills` API。需带 `anthropic-beta: skills-2025-10-02` 头部。 |

### 4.4 API 实施示例 (Curl)
```bash
curl -X POST "https://api.anthropic.com/v1/skills" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "anthropic-beta: skills-2025-10-02" \
  -F "display_title=My Custom Skill" \
  -F "files[]=@my-skill/SKILL.md;filename=my-skill/SKILL.md"
```

## 5. 组件协同与优先级

| 场景 | 优先选择 | 理由 |
| :--- | :--- | :--- |
| **重复性 SOP** | **Skill** | 跨会话持久，仅在需要时加载，节省上下文。 |
| **一次性调整** | **Prompt** | 灵活，无需正式封装。 |
| **大规模背景文档** | **Project** | 静态参考，始终在上下文（或通过 RAG）中。 |
| **独立任务/权限隔离** | **Subagent** | 拥有独立的上下文窗口和受限工具权限（如只读）。 |

## 6. 测试与验证矩阵 (Validation)

实施后必须进行的三个维度测试：
1.  **正常操作**：使用典型请求验证指令执行准确度。
2.  **边缘情况**：输入缺失、格式错误时，Skill 是否能优雅处理（而非幻觉）。
3.  **越界测试 (Trigger Test)**：在类似但不相关的请求中，Skill 是否保持静默。

---
*实施成功的 Skill 的标志是：Claude 能够像受过专门培训的人类员工一样，在正确的时机启动并在约定的标准下完成任务。*
