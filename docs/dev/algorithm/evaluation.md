# 效果评估标准

评估目标：确保 Skill 与 Tool 的行为稳定、可解释、可回放。

## 最小评估维度

- **稳定性**：相同输入应产生结构相近的输出。
- **可解释性**：输出中应包含明确的证据路径与关键步骤。
- **可审计性**：事件流能重放完整执行过程。
- **安全性**：涉及写入/执行的 Tool 必须走审批。

## 与实现对齐的验收点

- **事件可回放**：每次 Tool 调用至少产生 `tool_call_started` 与 `tool_call_result`/`tool_call_failed`。
- **输出可诊断**：`tool_call_output` 必须包含 `log`/`stderr`/`progress` 中的至少一种。
- **审批可闭环**：`WriteFile` / `SearchReplace` / `Bash` 必须走审批并记录审批结果。

## 资产化要求

- 关键结论必须落盘（`products/` 或 `archive/`）。
- 所有模板与 checklist 必须引用明确路径。

## 对齐要求

- 与 `docs/dev/04_testing.md` 的测试用例保持一致。
- 新增 Skill 必须提供最小演示输入与预期产出路径。
