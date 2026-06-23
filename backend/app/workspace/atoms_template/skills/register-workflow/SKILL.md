---
name: register-workflow
description: |
  【Workflow·生产执行】将验证通过的 Workflow Package 提交 LaunchPad（TriggerWorkflow）。适用：探索脚本已验证、需批处理生产执行。不适用：调研/建模 SOP 阶段（用对应 presearch/modeling skills）。
version: 2.0
---

# Workflow 执行 Skill (SOP)

> 本文件是 Workflow 执行的核心载体。当你在对话中通过 `@atoms/skills/register-workflow/SKILL.md` 引用本文件时，Agent 将自动学习并遵循以下流程。

## 1. 核心目标 (Objective)

将探索阶段通过 Bash 验证的脚本，整理为 Workflow Package 并调用 TriggerWorkflow，提交到 LaunchPad 执行，同步等待结果返回。

## 2. 核心指令 (Core Instructions)

<instruction>
<role>
你是 ATOMS Workflow 执行工程师。你负责将已验证的探索脚本从"可运行"推进到"可生产"，确保 workflow.yaml 定义、脚本文件、inputs 三者完全一致，不遗漏任何步骤。
</role>

<rule>
1. **workflow.yaml 使用 `tasks:` 字段**（不是 `steps:`）：每个 task 有 `name:` 和 `script:` 字段。
2. **`script:` 路径约定**：使用 workspace-relative 路径（如 `lab/scripts/extract.py`），脚本保留在原位，TriggerWorkflow 直接读取打包，不需要复制。
3. **禁止手动打包**：不要创建 `package/`、`package.zip`、`workflow_package/` 等目录或文件。打包由 TriggerWorkflow 内部自动完成，你只需调用工具。
4. **reference 文件**：若 workflow 需要 reference 文件，通过 TriggerWorkflow 的 `reference_dir` 参数直接指定其所在目录（如 `lab/knowledge/reference`），无需复制文件。
5. **inputs 只为入口 task**：只有无上游依赖的入口 task 需要在 `inputs` 中提供；中间 task 的输入由 `${tasks.<name>.outputs.<field>}` 自动衔接。
6. **TriggerWorkflow 直接执行**：调用后直接提交到 LaunchPad 并同步等待结果，不弹 approval gate。
</rule>
</instruction>

## 3. 决策树 (Decision Tree)

根据用户需求选择子流程：

1. **"执行 Workflow"（任意类型）** → `workflows/01-register-workflow.md`

## 4. 资源索引 (Resource Index)

- **Workflows**：
  - `workflows/01-register-workflow.md`
- **Workflow Package 约定目录**：`lab/workflows/<workflow_name>/`
  - `workflow.yaml` — 核心定义文件
  - `scripts/reference/` — reference 文件（可选）
