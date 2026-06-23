# ChatPage 代码拆分方案

遵循 **frontend-design** 技能规范：保持生产级实现、清晰审美方向、可维护结构与精细节奏。本文档基于对 `ChatPage.tsx` 的扫描与中文注释，提出模块化拆分方案与迁移步骤。

---

## 1. 现状概览

| 维度 | 说明 |
|------|------|
| **文件** | `frontend/src/pages/ChatPage.tsx`（约 2200 行） |
| **职责** | 主聊天页：对话列表、SSE 流、@ 提及 / 技能、输入框、执行岛、审批、预览、Debug |
| **结构** | Utils → 小组件 → `MessageItem` → `ChatPage`（状态、副作用、布局、输入区、弹层） |

### 1.1 已标注模块（#region）

- **Utils**：`STOP_CHARS`、`applyTimelineEvent`、`extractSkillName`、`formatMention`、`tokenize`、`flattenTreeForSkills`、`SkillPicker`
- **Components**：`renderInputTokens`、`ThinkDots`、`ThinkingIcon`、`ActionIcon`、`useOnClickOutside`
- **MessageItem**：单条消息渲染（blocks、提及、复制/重试）
- **ChatPage**：State、路由/水合/SSE/树刷新等 effect、send/stop/retry、布局与表单

### 1.2 主要依赖

- `@/api/client`、`@/types/chat`、`@/utils/*`、`@/hooks/useExecutionLog`、`@/hooks/useRunSnapshot`
- `ContextShelf`、`CrystalTrace`、`MentionPicker`、`ToolStatusItem`、`ToolApprovalCard`、`Markdown`、`FilePreviewModal`、`LLMDebugDrawer` 等

---

## 2. 拆分原则（对齐 frontend-design）

- **单一职责**：每个模块只做一类事（纯函数、hook、展示组件、编排组件）。
- **可测试性**：Utils、hooks 可单测；UI 可基于 props 做快照或交互测试。
- **审美一致**：拆出后的组件继续复用现有 design tokens（CSS 变量、motion、布局），不引入新的视觉语言。
- **渐进迁移**：按阶段提取，每步保持可运行、可回滚；优先提取无 UI 依赖的 utils 和 hooks。

---

## 3. 目标结构

```
frontend/src/
├── pages/
│   └── ChatPage.tsx                 # 编排层：布局、组合 hooks、挂载子组件
├── components/
│   ├── chat/                        # 新建：聊天模块（utils、hooks、子组件）
│   │   ├── index.ts                 # 对外导出
│   │   ├── utils/
│   │   │   ├── timelineReducer.ts   # applyTimelineEvent + 相关类型
│   │   │   ├── mentionUtils.ts      # tokenize, formatMention, extractSkillName, STOP_CHARS, Token
│   │   │   └── skillTreeUtils.ts    # flattenTreeForSkills
│   │   ├── hooks/
│   │   │   ├── useChatHydrate.ts    # DB 水合、历史分页、initialMessage
│   │   │   ├── useChatSSE.ts        # SSE 连接、timeline_event 处理、streamUrl
│   │   │   ├── useChatInput.ts      # 输入 state、mention/skill 状态、发送/重试/停止
│   │   │   └── useChatLayout.ts     # 左右侧栏、执行岛 viewState、scroll 贴底（可选）
│   │   ├── ChatHeader.tsx           # 顶栏：品牌、连接、用户、模型、Thinking、主题、Debug
│   │   ├── ChatMessageList.tsx      # VList、loadMore、MessageItem 列表
│   │   ├── ChatMessageItem.tsx      # 原 MessageItem
│   │   ├── ChatInput.tsx            # 输入框、overlay、MentionPicker、SkillPicker、审批条、发送/停止
│   │   ├── SkillPicker.tsx          # 从 ChatPage 提纯
│   │   ├── shared/
│   │   │   ├── ThinkDots.tsx
│   │   │   ├── ThinkingIcon.tsx
│   │   │   └── ActionIcon.tsx
│   │   └── constants.ts             # STOP_CHARS 等（若不入 utils）
│   └── ...                          # 现有共享组件（ContextShelf、CrystalTrace 等）
├── hooks/
│   └── useOnClickOutside.ts         # 通用点击外部 hook（若别处复用）
└── ...
```

---

## 4. 模块职责与接口草案

### 4.1 Utils

| 模块 | 职责 | 输入/输出 |
|------|------|-----------|
| `timelineReducer` | 根据 `StreamEnvelope` 更新 `ChatMessage[]`，幂等、仅追加/原地更新 | `(prev, env) => next` |
| `mentionUtils` | `tokenize`、`formatMention`、`extractSkillName`、`STOP_CHARS`、`Token` | 纯函数 + 类型 |
| `skillTreeUtils` | `flattenTreeForSkills` | `(FileTreeNode) => { path, name }[]` |

### 4.2 Hooks

| Hook | 职责 | 主要返回 |
|------|------|----------|
| `useChatHydrate` | projectId/runId 解析、DB 水合、历史分页、approvalsRef、initialMessage | `{ messages, setMessages, hydrating, loadingHistory, historyComplete, loadMoreHistory, cursorRef, syncMessagesWithApprovals, ... }` |
| `useChatSSE` | streamUrl、EventSource、timeline 处理、plan/execLog/runSnapshot 等侧效 | `{ connected, errorHint, setErrorHint }` 及在内部更新 messages / plan / execLog 等 |
| `useChatInput` | input、mention/skill 浮层状态、发送、停止、重试、Boost、树刷新 scheduling | `{ input, setInput, send, stopGeneration, retryLastAssistant, ... }` |

依赖关系：`useChatHydrate` 不依赖 SSE；`useChatSSE` 依赖 hydrate 提供的 `messages`/`setMessages`、`runId`、`projectId` 等；`useChatInput` 依赖 `projectId`、`runId`、`send` API 等。

### 4.3 组件

| 组件 | 职责 | Props 要点 |
|------|------|------------|
| `ChatHeader` | 顶栏：品牌、连接灯、用户、模型下拉、主题、Debug 入口 | `profiles`、`currentProfileId`、`onProfileChange`、`isDark`、`toggleTheme`、`user`、`connected` |
| `ChatMessageList` | 虚拟列表、上滑加载更多、贴底、`MessageItem` 渲染 | `messages`、`projectId`、`runId`、`isDark`、`onRetry`、`onCopy`、`onOpenFile`、`onRefreshSnapshot`、`loadMoreHistory`、`loadingHistory`、`historyComplete` |
| `ChatMessageItem` | 单条消息（user/assistant、blocks、提及、操作按钮） | 同当前 `MessageItem` |
| `ChatInput` | 输入区、overlay、Mention/Skill 浮层、待审批条、发送/停止 | `input`、`onInputChange`、`onSend`、`onStop`、`tree`、`pendingApprovals`、`isStreaming`、`projectId`、`runId`、`inputRef`、`overlayRef`、… |
| `SkillPicker` | 技能浮层 | 同当前，从 `ChatPage` 拆出 |

`ThinkDots`、`ThinkingIcon`、`ActionIcon` 为无状态展示/交互原子，放入 `components/chat/shared/` 便于复用与测试。

### 4.4 ChatPage 编排职责

- 路由、`FlexibleLayout` 三栏布局。
- 调用 `useChatHydrate`、`useChatSSE`、`useChatInput` 等，以及 `useExecutionLog`、`useRunSnapshot`、`useTheme`、`useAuth`。
- 组合 `ContextShelf`、`ChatHeader`、`ChatMessageList`、`ChatInput`、`CrystalTrace`、侧板、`FilePreviewModal`、`LLMDebugDrawer`。
- 将 `handleContextAction`、`openFile`、`refreshTree` 等通过 props 或 context 下发给子组件。

---

## 5. 迁移步骤（渐进式）

1. **Phase 1：Utils 与常量**
   - 新增 `components/chat/utils/`，迁移 `applyTimelineEvent`、`tokenize`、`formatMention`、`extractSkillName`、`flattenTreeForSkills`、`STOP_CHARS`、`Token`。
   - `ChatPage` 改为从 `@/components/chat` 引入，运行现有测试与手工用例。

2. **Phase 2：通用 hook**
   - 若 `useOnClickOutside` 仅聊天页用，可保留在 `components/chat/hooks` 或 `useChatLayout` 内；若多页面复用，则抽到 `hooks/useOnClickOutside`。

3. **Phase 3：小组件**
   - 抽 `ThinkDots`、`ThinkingIcon`、`ActionIcon` → `components/chat/shared/`。
   - 抽 `SkillPicker` → `components/chat/SkillPicker.tsx`。
   - 抽 `MessageItem` → `ChatMessageItem`（`components/chat/ChatMessageItem.tsx`），依赖 `mentionUtils`、`shared` 图标。

4. **Phase 4：Composite 组件**
   - 实现 `ChatHeader`，替换 `ChatPage` 内顶栏 JSX。
   - 实现 `ChatMessageList`（VList + loadMore + `ChatMessageItem`），替换主内容区。
   - 实现 `ChatInput`（输入框、overlay、Mention/Skill、审批条、发送/停止），替换 footer 输入区。

5. **Phase 5：Hooks 抽取**
   - 实现 `useChatHydrate`，把水合、历史分页、approvalsRef、initialMessage 等逻辑迁入。
   - 实现 `useChatSSE`，把 `streamUrl`、EventSource、`timeline_event` 分支与侧效迁入。
   - 实现 `useChatInput`，把 input、mention/skill、send/stop/retry、Boost、树刷新等迁入。
   - `ChatPage` 仅消费 hooks 与布局组件，保持薄编排层。

6. **Phase 6：整理与测试**
   - 统一 `components/chat` 导出入口，收敛 `ChatPage` 对 chat 内部的引用路径。
   - 补充或调整单测（utils、hooks），回归 E2E/集成测试。

---

## 6. 与 frontend-design 的对应

- **Typography / Color / Motion**：拆出组件不改现有 design tokens 与动效，沿用当前 `motion`、`globals.css` 变量。
- **Spatial composition**：三栏、执行岛、输入区层级保持现有布局，仅将实现挪到子组件。
- **维护性与扩展**：单一职责与清晰边界便于后续加新消息类型、新工具展示、新浮层，且不破坏既有风格。

---

## 7. 小结

| 项目 | 内容 |
|------|------|
| **目标** | 将 2200+ 行 `ChatPage` 拆成 utils、hooks、小组件、复合组件与薄编排层 |
| **新增目录** | `frontend/src/components/chat/`（utils、hooks、子组件及 shared） |
| **原则** | 单一职责、可测、审美一致、渐进迁移 |
| **顺序** | Utils → 通用 hook → 小组件 → 复合组件 → hooks → 整理与测试 |

完成拆分后，`ChatPage.tsx` 将收敛为以布局与 hook 组合为主的薄页面，便于迭代与协作，同时保持与现有 frontend-design 规范一致。
