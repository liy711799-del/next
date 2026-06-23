# 前端组件约定

## 核心页面

- `frontend/src/pages/ChatPage.tsx`: 主交互页面。
- `frontend/src/pages/HomePage.tsx`: 项目/运行入口。

## 关键组件

- `ContextShelf`: 文件树与技能入口。
- `CrystalTrace`: Tool 证据流展示。
- `ToolStatusItem` / `ToolApprovalCard`: Tool 状态与审批交互。

- **ChatPage 拆分**：详见 [chat-page-refactor.md](./chat-page-refactor.md)（Utils / Hooks / 子组件拆分方案与迁移步骤）。

## 组件职责（来自实现）

- `ChatPage` 负责：
  - SSE 事件分发与消息合并（`applyTimelineEvent`）。
  - Tool 状态展示（`ToolStatusItem` / `ToolStatusPill`）。
  - 执行证据流（`CrystalTrace` / `CrystalTraceSidePanel`）。
  - 技能选择与文件引用（`ContextShelf` / `MentionPicker`）。
- `LLMDebugDrawer` 用于展示 `llm_interaction` 事件。

## 组件设计原则

- UI 仅展示后端事件与 API 状态，不推导业务逻辑。
- 任何新 Tool 类型必须补充对应展示策略或落入通用展示。
