# Workflow 01: 注册并执行 Workflow Package

## 1. 目标

将 workspace 内已验证的 Workflow Package 通过 `TriggerWorkflow` 提交到 LaunchPad 执行，并同步等待结果。

## 2. 前置条件

- Package 目录：`lab/workflows/<workflow_name>/`
  - `workflow.yaml`（顶层仅 `name` / `version` / `tasks`）
  - `scripts/*.py`（入口 `def run(inputs, params, outputs) -> dict`）
- 入口 task 的 `inputs` 使用 `workspace://input/raw/...` 引用真实数据
- 禁止手动创建 `package/`、`package.zip`

## 3. 执行步骤

1. `ListDir` 确认 `lab/workflows/<workflow_name>/` 结构完整
2. 调用 `TriggerWorkflow(workflow_dir="lab/workflows/<workflow_name>", inputs={...}, wait=True)`
3. Job 终态为 COMPLETED 后，从返回结果或 `lab/experiments/`（若已回写）读取产出
4. 失败时记录 `job_id` 与错误信息，不重复提交未修复的 package

## 4. 产出物

| 产出物 | 路径 | 说明 |
|---|---|---|
| Workflow Package | `lab/workflows/<workflow_name>/` | 提交前已存在 |
| 执行日志/指标 | LaunchPad job 输出或 `lab/experiments/` | 按 package 设计落盘 |

## 5. 闸门

- [ ] `workflow.yaml` 与 `scripts/` 路径一致，无 `package/` 手工打包
- [ ] `TriggerWorkflow` 已调用且终态已确认
- [ ] 关键 outputs 已可读（metrics/产物文件存在）
