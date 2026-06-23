# ATOMS Next 前端风险登记表

审计日期：2026-06-07  
范围：`frontend/src/`（66 个 TS/TSX 源文件）、`frontend/vite.config.ts`、`frontend/index.html`

状态图例：`CONFIRMED` = 静态+运行时 PoC 已确认 | `STATIC` = 仅静态走读 | `MITIGATED` = 已有有效防护

---

## P0 — 阻断项

| ID | 严重度 | 类别 | 位置 | 描述 | 复现/验证 | 状态 |
|----|--------|------|------|------|-----------|------|
| R-FE-P0-001 | P0 | 正确性 | `api/client.ts:259` + `backend/db/store.py:1503-1509` | `listTurns` 默认 `limit=200`，后端 `ORDER BY created_at ASC LIMIT 200` 返回**最早** 200 条 turn；超过 200 轮的 run 刷新后**丢失最新对话** | 静态：SQL 排序+limit；前端未传更大 limit、无分页 | CONFIRMED |
| R-FE-P0-002 | P0 | 性能 | `App.tsx`、`FileViewer.tsx`、无 `React.lazy` | 主 bundle `index-*.js` **2.74 MB**（gzip **851 KB**），远超 500 KB 目标；mermaid/cytoscape/xlsx/docx-preview 等同步打入 | `npm run build` 产物分析 | CONFIRMED |

---

## P1 — 加固项

| ID | 严重度 | 类别 | 位置 | 描述 | 复现/验证 | 状态 |
|----|--------|------|------|------|-----------|------|
| R-FE-P1-001 | P1 | 安全 | `store/auth.tsx:31-36`、`api/client.ts:134-137` | JWT 存 `localStorage`（`atoms:token`）；任意 XSS 可窃取会话 | 代码审查 | STATIC |
| R-FE-P1-002 | P1 | 安全 | `ChatPage.tsx:932-936`、`gateway/deps.py:21-31` | SSE `EventSource` 将 JWT 放入 URL query；网关 access log、浏览器历史、Referer 可泄漏 | 代码审查 + Gateway 支持 query token | CONFIRMED |
| R-FE-P1-003 | P1 | 安全 | `package.json` → `xlsx` | `npm audit`：**High** — Prototype Pollution + ReDoS；**无 fix available** | `npm audit` | CONFIRMED |
| R-FE-P1-004 | P1 | 安全 | `DocxViewer.tsx:15-23` | `docx-preview` 向 DOM 注入 HTML（`renderAsync` → `innerHTML`），恶意 docx 可携带脚本/事件处理器 | 静态；需浏览器 E2E 验证恶意样本 | STATIC |
| R-FE-P1-005 | P1 | 架构 | `ChatPage.tsx`（2081 行，~76 hooks） | 单文件承载 SSE、hydrate、plan、mention、upload、dock；维护成本高、流式更新易全树重渲染 | 静态 | STATIC |
| R-FE-P1-006 | P1 | 性能/内存 | `ChatPage.tsx:1097-1098` | `llmInteractions` SSE 无上限 `append`，长 session 内存线性增长 | 静态 | STATIC |
| R-FE-P1-007 | P1 | 性能/内存 | `useExecutionLog.ts:70-84` | hydrate 循环最多 50×5000 条 execution log，每批 `setToolEvidences(new Map(...))` 触发重渲染 | 静态 | STATIC |
| R-FE-P1-008 | P1 | 安全 | `index.html` | 无 Content-Security-Policy meta/header | 静态 | STATIC |
| R-FE-P1-009 | P1 | 安全 | `auth.tsx:27-37` + `backend/dev_shim.py:63` | 无 token 时尝试 `/api/auth/auto-login`；dev 模式开放，生产依赖 `app_env != dev` | `main.py:1638` 条件加载 dev_shim | MITIGATED（生产） |

---

## P2 — 优化项

| ID | 严重度 | 类别 | 位置 | 描述 | 复现/验证 | 状态 |
|----|--------|------|------|------|-----------|------|
| R-FE-P2-001 | P2 | 安全 | `Markdown.tsx:77-89` | 无 `rehype-sanitize`；remark 默认剥离 `javascript:`/`data:` 链接（PoC：`href=""`），但无显式 scheme 白名单文档化 | Node PoC `renderToStaticMarkup` | MITIGATED（默认） |
| R-FE-P2-002 | P2 | 安全 | `XlsxViewer.tsx:35` | `dangerouslySetInnerHTML`；SheetJS `sheet_to_html` 对单元格文本做 HTML 转义（PoC 确认 `&lt;img...`） | Node PoC | MITIGATED（转义） |
| R-FE-P2-003 | P2 | 安全 | `MermaidBlock.tsx:32-35,78` | `securityLevel: 'strict'` + `dangerouslySetInnerHTML`；Node 环境 parse 报错（DOMPurify 依赖），浏览器内需 E2E 复核 | Node PoC 部分 | STATIC |
| R-FE-P2-004 | P2 | 安全 | `file-traversal.ts` + `api/client.ts:305` | 上传路径由客户端 `path`/`webkitRelativePath` 决定；前端无校验，后端 `..` 降级为 flat filename | `backend/main.py:1034-1043` | MITIGATED（后端） |
| R-FE-P2-005 | P2 | 正确性 | `ChatPage.tsx:1167-1200` | `send()` 乐观 UI，失败回滚消息；`retryLastAssistant` 先删 UI 再调 API，失败时 UI/DB 不一致 | 静态 | STATIC |
| R-FE-P2-006 | P2 | 正确性 | `ChatPage.tsx:993-1164` | SSE `streamUrl` 变化触发 `es.close()` 重建；`shouldSkipTimelineSeq` 缓解重复（有单测） | `chatScroll.test.ts` | MITIGATED（部分） |
| R-FE-P2-007 | P2 | 类型安全 | 全库 ~77 处 `any` | `types/chat.ts` `payload: any` 等，SSE 契约变化静默失败 | grep 统计 | STATIC |
| R-FE-P2-008 | P2 | 性能 | `Markdown.tsx:46-48` | `ResizeObserver` 每次高度变化 `window.dispatchEvent(resize)`，可能触发全局 layout | 静态 | STATIC |
| R-FE-P2-009 | P2 | 性能 | `MermaidBlock.tsx:32` | 每次 code/theme 变化调用 `mermaid.initialize()` | 静态 | STATIC |
| R-FE-P2-010 | P2 | 冗余 | `ChatPage.tsx` | `renderInputTokens` 与 `MessageItem.renderContent` 重复 mention 渲染；注释死代码 3 处 | 静态 | STATIC |
| R-FE-P2-011 | P2 | 依赖 | `npm audit` | 29 vulnerabilities（1 critical, 11 high, 17 moderate）；含 rollup、react-router、uuid | `npm audit` | CONFIRMED |
| R-FE-P2-012 | P2 | 工具链 | `package.json` lint script | ESLint 无配置文件，`npm run lint` 失败 | 命令执行 | CONFIRMED |
| R-FE-P2-013 | P2 | 测试 | `frontend/src/**/__tests__` | 10 个可执行测试文件、67 用例；**无** ChatPage/TurnAssembler/api/Markdown/SSE 测试 | `npm test` | CONFIRMED |

---

## 已有防护（记录）

| 项 | 位置 | 说明 |
|----|------|------|
| SSE hydrate 门控 | `ChatPage.tsx:934` | `hydrating` 期间不建 SSE，避免 DB 快照与 live 竞态 |
| Timeline seq 去重 | `chatScroll.ts:39`、`chatScroll.test.ts` | `shouldSkipTimelineSeq` 单测覆盖 |
| 消息虚拟列表 | `ChatPage.tsx:1676` | `virtua` VList 减少 DOM 节点 |
| Workspace 路径过滤 | `workspacePath.ts:12` | 拦截 `javascript:` 等 scheme 的 workspace chip |
| 上传 path traversal | `backend/main.py:1040-1043` | `..` 组件降级为文件名 |
| dev_shim 隔离 | `backend/main.py:1638` | 仅 `app_env==dev` 且非 Pod 时加载 |
| Markdown 默认 HTML | react-markdown v10 | 无 `rehype-raw` 时原始 HTML 转义为文本 |
| 外链 rel | `Markdown.tsx:87` | `rel="noreferrer"` 缓解 tabnabbing |

---

## 建议修复优先级

1. **立即**：R-FE-P0-001（turn 分页/取最新 N 条）、R-FE-P0-002（路由+预览器 lazy split）
2. **短期**：R-FE-P1-001/002（token 存储与 SSE ticket）、R-FE-P1-003（评估 SheetJS 替代或隔离解析）
3. **中期**：R-FE-P1-005（ChatPage 拆 hook）、R-FE-P1-006/007（debug 数据上限）、R-FE-P2-012（补齐 ESLint 配置）
4. **长期**：CSP、TurnAssembler 契约类型化、E2E 安全/竞态测试
