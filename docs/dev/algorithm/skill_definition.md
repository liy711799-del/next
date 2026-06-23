# Skill 定义规范

Skill 文件位于 `backend/app/workspace/atoms_template/skills/<skill>/SKILL.md`。

## 基本结构（参考现有示例）

```text
---
name: <skill_name>
description: <一句话说明>
version: <x.y>
---

# 标题

## 1. 核心目标
## 2. 核心指令 (instruction / role / rule / thinking)
## 3. 决策树 (Decision Tree)
## 4. 资源索引 (Workflows / Templates / Checklists)
```

示例文件：

- `backend/app/workspace/atoms_template/skills/data-analysis/SKILL.md`
- `backend/app/workspace/atoms_template/skills/diagnosis/SKILL.md`

## 关键原则

- Skill 是可执行资产，不只是文档。
- 引用路径必须稳定，前端通过 `@atoms/skills/.../SKILL.md` 进行引用。
- 任何关键规则必须落盘，避免口头约定。

## 现有实现中的结构要点

从 `skills/data-analysis/SKILL.md` 可见：

- 顶部 YAML 元信息：`name` / `description` / `version`。
- 核心章节：方法论、决策树、核心指令、资源索引。
- 指令块采用 `<instruction>` / `<role>` / `<rule>` / `<thinking>` 标签。

## 资源索引约束（来自现有示例）

- Workflows、Templates、Checklists 均用相对路径指向同目录下资源。
- 强制自检项在 `checklists/` 下声明，并在规则中引用。
