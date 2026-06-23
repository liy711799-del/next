# 用户旅程手测清单

> 关联：[20260610-01 复盘](./20260610-01.md) §5  
> 环境：`APP_ENV=prod`、IAM `9988`、Vite → Gateway `8080`

## 自动化回归（本地，2026-06-10）

- [x] Gateway BDD：`pytest tests/bdd/ -q` → 20 passed
- [x] Frontend vitest：`pnpm test` → 52 passed
- [ ] Prod 手测：以下四条旅程需在 `APP_ENV=prod` 环境逐项勾选

| 旅程 | 验收项 | 自动化 | 手测 |
|------|--------|--------|------|
| A | 飞书预览 / 加链 / status | `user_journey_a.feature` | — |
| A | CONTEXT 含飞书文件 | — | [ ] |
| A | 首条消息 SSE + Agent 读文件 | — | [ ] |
| B | 增量 sync API has_diff | `user_journey_b.feature` | — |
| B | 进 Chat 自动 sync + CONTEXT 更新 | `useFeishuSyncOnEnter` vitest | [ ] |
| B | Agent 引用新文件 | — | [ ] |
| C | 飞书 OAuth URL | `feishu_oauth.feature` | — |
| C | 回调后 Context.token + SSE | `auth` / `FeishuCallback` vitest | [ ] |
| C | 真实 SSE 流不断 | — | [ ] |
| D | listProjects 仅 joined | `project_list.feature` | [ ] |
| D | 已加入项目 API 200 | `project_access.feature` | [ ] |
| D | 未加入项目 403 | `user_journey_d.feature` | [ ] |

---

## 旅程 A：新建项目 + 飞书 + 首条对话

- [ ] 飞书预览、建项、成员、上传、飞书 poll 完成
- [ ] 进入 Chat，CONTEXT 含飞书落盘文件
- [ ] 首条消息 SSE 正常、Agent 能读文件

## 旅程 B：已有项目 — 飞书远端增文件后再进对话

- [ ] 在飞书 wiki/文件夹下新增文件（不重新建项）
- [ ] 首页发消息或打开历史 run 进入 Chat
- [ ] 自动触发 diff sync（或显示「正在同步飞书文档…」）
- [ ] CONTEXT 出现新文件，Agent 能引用新文件

## 旅程 C：飞书 OAuth 登录后进对话

- [ ] 飞书一键登录，**不刷新页面**
- [ ] 建 run / 进 Chat，SSE 立即连接（非仅历史水合）

## 旅程 D：非管理员、多项目列表与项目内 API

- [ ] `listProjects` 只显示已加入项目，速度可接受
- [ ] 进已加入项目的 runs/files/feishu 不 403
- [ ] 未加入项目 403
