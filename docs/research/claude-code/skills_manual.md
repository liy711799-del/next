# Claude Skills 实战指南

## 一、什么时候用 Skills？

### 判断标准

1. **这个任务你会反复做吗？**
2. **你有一套方法论/检查清单吗？**

**两个都是 ✅ → 用 Skills**
否则 → 不需要

### 常见适用场景

**管理提示词**
- ✅ 写作检查（反复做 + 有检查清单）
- ✅ 代码审查（反复做 + 有规范）
- ✅ 周报生成（反复做 + 有模板）

**对接 API**
- ✅ 图片生成（一句话出图）

### 不适合的场景
- ❌ 一次性任务
- ❌ 纯创意工作
- ❌ 简单问答

## 二、什么是 Skills？

### 一句话定义
**Skills = 按需加载的提示词（上下文）管理系统**

传统提示词是"一次性塞给 AI"，Skills 是"AI 需要什么，才读什么"。

Skills 是一个容器/框架，它组织和调用：
1. 工作流
2. 任务说明
3. 代码

**Skills 最大的优势**：可以通过管理笔记一样管理提示词——用文件夹组织，随时更新，版本可控。

## 三、Skills 原理：Claude 怎么用 Skills

### 一个 Skill 的结构

```
weekly-report/          # Skill 文件夹
├── SKILL.md            # 核心配置文件
└── templates/          # 资源文件夹
    ├── format.md       # 格式模板
    └── checklist.md    # 检查清单
```

### SKILL.md 三层结构

1. **元数据**（头部）：名称 + 简介
2. **指令**（正文）：告诉 Claude 怎么做、读哪些文件
3. **资源引用**：指向 templates/ 或 docs/ 等目录

### 工作流程

1. **启动索引**：Claude Code 启动时，读取所有 Skills 的「名称 + 简介」到系统提示词（省 Token）。
2. **意图匹配**：用户输入指令 -> Claude 匹配最相关的 Skill。
3. **读取指令**：Claude 读取选定 Skill 的 `SKILL.md`。
4. **按需加载**：根据 `SKILL.md` 的指引，只读取需要的资源文件（如 `templates/format.md`）。

**Token 节省对比**：
- 只读 1 个文件：~330 token
- 读完整个 Skill：1000+ token

## 四、从 0 开始写一个 Skill

### 第1步：创建文件夹
在 `~/.claude/skills/` 下创建一个文件夹，例如 `my-skill`。

### 第2步：写 SKILL.md

```markdown
---
name: my-skill
description: 一句话描述这个 Skill 能做什么
---

# 使用说明

当用户说「xxx」时：
1. 读取 templates/xxx.md
2. 执行 xxx 任务
3. 返回结果
```

### 第3步：添加资源文件
在同级目录下创建资源文件夹（如 `templates/`），放入具体的 Prompt 或模板文件。

### 懒人方案
直接对 Claude 说：
> 帮我创建一个 Skill：
> 名称：[例如：weekly-report]
> 功能：[例如：帮我写周报]
> 使用场景：[例如：用户说"写周报"时，整理本周工作生成周报]

## 五、实践案例：写作助手

### 设计思路
将写作分为不同阶段，每个阶段有对应的检查清单。

### 文件结构
```
writing-assistant/
├── SKILL.md           # 入口
├── about-me.md        # 作者定位
├── user-personas.md   # 目标用户画像
└── content/methods/   # 方法论（分阶段）
```

### 迭代机制
- **成功案例**：让 AI 分析成功原因，更新到 `methods/`。
- **失败教训**：让 AI 诊断问题，更新检查清单。
- **新知吸收**：看到好观点，转化为检查项加入 Skill。

## 附录：Skill 生成提示词模板

```markdown
我要创建一个 [领域] Skill，帮我生成完整结构。

## 基本信息
- Skill 名称：[例如：writing-assistant]
- 领域：[例如：自媒体写作]
- 使用场景：[例如：检查文章质量、诊断数据不佳原因]

## 文件位置
生成到：~/.claude/skills/[skill名称]/

## 核心功能
我需要这个 Skill 帮我：
1. [功能1]
2. [功能2]

## 架构要求
1. 生成完整的 YAML frontmatter（name + description）
2. 在 workflows/ 目录创建独立的检查文件
3. 使用渐进式披露结构（SKILL.md 引用 workflows）

## 输出格式
1. 目录结构说明
2. 逐个文件完整内容
3. 安装验证步骤
```

