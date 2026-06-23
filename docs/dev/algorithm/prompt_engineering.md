# Prompt 管理与迭代流程

Prompt 相关逻辑集中在 `backend/app/context/`。

## 关键模块

- `prompts.py` / `prompt_modules.py`: Prompt 片段与模板集合
- `prompt_assembler.py`: Prompt 组装逻辑
- `token_estimator.py`: Token 估算与压缩策略

## 组装流程（来自实现）

- `PromptAssembler` 固定加载 kernel 模块：
  - `CoreIdentityModule`
  - `EnvironmentModule`
  - `ExecutionParadigmModule`
  - `PlanProtocolModule`
  - `ToolProtocolModule`
  - `CodingStandardsModule`
  - `PythonExecutionProtocolModule`
- 组装顺序即模块列表顺序，最终以 `\n\n` 拼接。

## Token 估算策略（来自实现）

- 优先使用 `tiktoken` 的 `cl100k_base` 编码。
- 若不可用则退化为 CJK/ASCII 的启发式估算（单调、可治理）。

## 迭代原则

- 每次改动必须说明“为何改动”与“预期行为变化”。
- 复杂逻辑优先拆成模块，避免单一巨型 Prompt。
- 与 Tool/Skill 的契约变更必须同步更新 `docs/dev/03_protocol.md` 与 `docs/dev/algorithm/*`。
