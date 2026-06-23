# ATOMS Next 前端审计报告

审计日期：2026-06-07  
执行方式：静态走读 + 自动化基线（lint/test/build/audit）+ Node 运行时 PoC（Markdown/XLSX/Mermaid）

---

## 执行摘要

对 ATOMS Next 前端（React 18 + Vite + TypeScript，66 源文件）完成六阶段审计。**确认 2 项 P0、9 项 P1、13 项 P2 风险**。最大正确性陷阱为长对话 `listTurns` 只加载最早 200 条；最大性能陷阱为 851 KB gzip 主 bundle 且无 code splitting。Markdown 默认管线对 `javascript:` 与原始 HTML 有内置缓解，但 Docx 预览与 JWT 存储/SSE query 仍是主要安全面。

**测试结论**：`67 passed`（10 个测试文件）；**lint 不可用**（缺少 ESLint 配置）；**build 成功**；**npm audit：29 漏洞**（1 critical / 11 high）。

---

## Phase 1 — 自动化基线

| 检查项 | 结果 | 说明 |
|--------|------|------|
| `npm run lint` | **FAIL** | 仓库无 ESLint 配置文件（`eslint .` 找不到 config） |
| `npm test` | **PASS** | 10 files, 67 tests, 1.07s |
| `npm run build` | **PASS** | 7.51s；Vite 警告 chunk > 500 KB |
| `npm audit` | **29 vulns** | 1 critical, 11 high, 17 moderate |

### 构建产物体积（`dist/assets/`）

| 资源 | 体积 | gzip |
|------|------|------|
| **主 chunk `index-*.js`** | **2.74 MB** | **851 KB** |
| `cytoscape.esm-*.js`（mermaid 依赖） | 442 KB | 141 KB |
| `treemap-*.js`（mermaid） | 375 KB | 93 KB |
| CSS `index-*.css` | 127 KB | 24 KB |
| **dist 总计** | ~5.8 MB | — |

主 chunk 远超计划中的 500 KB gzip 基线。**无 `React.lazy` / 路由级 code splitting**（[`App.tsx`](frontend/src/App.tsx) 同步 import 全部页面）。

### 高危依赖 CVE（`npm audit` 摘录）

| 包 | 严重度 | 说明 |
|----|--------|------|
| `xlsx` | High | Prototype Pollution + ReDoS；**无可用 fix** |
| `rollup` | High | 路径遍历写文件（dev/build 链） |
| `react-router` / `react-router-dom` | Moderate | 协议相对 URL open redirect |
| `uuid` | Moderate | buffer bounds |

---

## Phase 2 — 安全面审计

### 2.1 认证与令牌（P1）

**JWT 存储** — [`frontend/src/store/auth.tsx`](frontend/src/store/auth.tsx)、[`frontend/src/api/client.ts`](frontend/src/api/client.ts)

- Token 写入 `localStorage` 键 `atoms:token`。
- 影响：任何 XSS 可 `localStorage.getItem('atoms:token')` 劫持会话。
- 建议：迁移 HttpOnly Secure Cookie；短期配合 CSP + 严格 sanitization。

**SSE URL token** — [`frontend/src/pages/ChatPage.tsx:932-936`](frontend/src/pages/ChatPage.tsx)

```typescript
return `/api/projects/${projectId}/runs/${runId}/stream?since_seq=${streamSinceSeq}&token=${encodeURIComponent(token)}`
```

- 根因：浏览器 `EventSource` 不支持自定义 `Authorization` header。
- 泄漏面：
  - DevTools Network 面板明文可见；
  - 网关 [`gateway/app/deps.py`](gateway/app/deps.py) 显式支持 query `token` 作为 JWT 来源；
  - [`gateway/app/main.py:770-771`](gateway/app/main.py) 代理 SSE 时**原样转发** query string → access log 可能记录完整 JWT；
  - 浏览器历史、崩溃报告、Referer（若页面含外链）均可能泄漏。
- 后端直连 dev 模式（`:8001`）stream 端点 [`backend/app/main.py:338`](backend/app/main.py) **不校验 query token**，依赖网关层鉴权。
- 建议：短期 JWT 短 TTL + HTTPS；长期 **一次性 stream ticket**（query 仅带 ticket，后端兑换会话）。

**auto-login** — [`frontend/src/store/auth.tsx:27-37`](frontend/src/store/auth.tsx)

- 无 token 时 `fetch('/api/auth/auto-login')`。
- 后端 [`dev_shim.py:63`](backend/app/dev_shim.py) 仅在 `settings.app_env == "dev"` 且非 Pod 时挂载 [`main.py:1638`](backend/app/main.py)。
- 生产 Gateway 模式：**MITIGATED**（端点不存在）。桌面/dev 模式：预期行为。

### 2.2 XSS / HTML 注入 — PoC 结果

#### Markdown（[`Markdown.tsx`](frontend/src/components/markdown/Markdown.tsx)）

Node PoC（`react-markdown@10` + `remark-gfm`，模拟自定义 `a` 组件）：

| 输入 | 输出 | 结论 |
|------|------|------|
| `[x](javascript:alert(1))` | `<a href="" ...>x</a>` | **MITIGATED** — remark 剥离危险 scheme |
| `<img onerror=alert(1)>` | 转义为文本 | **MITIGATED** — 无 `rehype-raw` |
| `[x](https://evil.com)` | `href="https://evil.com"` + `rel="noreferrer"` | 正常外链；注意 tabnabbing 已部分缓解 |

风险降级为 **P2**：建议仍加 `rehype-sanitize` 作为显式防御层，并文档化允许的标签/属性。

#### Xlsx 预览（[`XlsxViewer.tsx`](frontend/src/components/preview/XlsxViewer.tsx)）

PoC：`XLSX.utils.sheet_to_html` 对 `<img onerror=alert(1)>` 输出 `&lt;img...&gt;`。

- **MITIGATED**（SheetJS 默认转义单元格文本）。
- 残留风险：复杂公式、未来 SheetJS 行为变更、`xlsx` 包自身 CVE（R-FE-P1-003）。

#### Docx 预览（[`DocxViewer.tsx`](frontend/src/components/preview/DocxViewer.tsx)）

- `docx-preview` 的 `renderAsync` 直接向 `bodyRef` 注入 HTML。
- **P1 STATIC**：恶意 docx 可嵌入 OLE/HTML；需在浏览器中用样本验证。
- 建议：sandbox iframe（`sandbox=""`）或服务端 `markitdown` 转纯 Markdown 再渲染。

#### Mermaid（[`MermaidBlock.tsx`](frontend/src/components/markdown/MermaidBlock.tsx)）

- 配置 `securityLevel: 'strict'`。
- Node 环境 `mermaid.parse` 对含 `click` 的图报错（DOMPurify 依赖问题）；浏览器内行为需 E2E 复核。
- SVG 经 `dangerouslySetInnerHTML` 注入 — 依赖 mermaid 内部净化。

### 2.3 文件上传路径（P2 MITIGATED）

- 前端 [`file-traversal.ts`](frontend/src/utils/file-traversal.ts) 可注入 `file.path`；[`api/client.ts:305`](frontend/src/api/client.ts) 提交 `paths` JSON。
- 后端 [`main.py:1040-1043`](backend/app/main.py)：`..` 组件时降级为 flat filename。
- 前端无需重复校验，但应在 UI 显示实际上传路径（后端返回的 `path`）。

### 2.4 其他安全项

| 项 | 级别 | 说明 |
|----|------|------|
| CSP | P1 | [`index.html`](frontend/index.html) 无 CSP |
| LLMDebugDrawer | P2 | 展示完整 prompt/tool payload；需确认仅开发者可见 |
| AdminUsersPage | P2 | 前端 `RequireAdmin`；后端 Gateway 必须二次校验（已存在） |

---

## Phase 3 — 性能审计

### 3.1 Bundle（P0）

- 所有页面同步 import：ChatPage、HomePage、AdminUsersPage、SettingsPage 等。
- [`FileViewer.tsx`](frontend/src/components/preview/FileViewer.tsx) 静态 import Docx/Xlsx/Pdf/Markdown/CodeBlock。
- mermaid 拆出多个 lazy chunk（flow/gantt/sequence 等），但 cytoscape + 主 bundle 仍极大。
- **建议**：`React.lazy` 路由分割；FileViewer 预览器 `import()`；ChatPage 子模块（PlanPanel、LLMDebugDrawer）按需加载。

### 3.2 ChatPage 热点（P1）

| 指标 | 值 |
|------|-----|
| 文件行数 | 2081 |
| hooks 约计 | ~76 |
| 虚拟列表 | `virtua` VList ✓ |
| MessageItem | `memo` 但无自定义 comparator；流式 `part_delta` 频繁更新同一 message → memo 击穿 |

[`Markdown.tsx:46-48`](frontend/src/components/markdown/Markdown.tsx)：`ResizeObserver` → `window.dispatchEvent(new Event('resize'))` 可能触发 AtomicBackground 等全局监听者重算 layout。

### 3.3 内存与数据膨胀（P1）

| 问题 | 位置 | 行为 |
|------|------|------|
| `llmInteractions` 无上限 | ChatPage SSE L1097-1098 | 每条 `llm_interaction` append 到数组 |
| hydrate `listEvents(..., 5000)` | ChatPage L899 | 单次最多 5000 条 debug 事件 |
| execution log 循环 | `useExecutionLog.ts` L70-84 | 最多 250k 条，每批 setState |
| 文件树 5000 节点 | ChatPage `filesTree(..., 5000)` | 大项目 ContextShelf 压力 |

---

## Phase 4 — 正确性 / 竞态

### 4.1 listTurns 截断（P0 CONFIRMED）

前端 [`api/client.ts:259`](frontend/src/api/client.ts)：

```typescript
listTurns(projectId, runId, includeSuperseeded = false, limit = 200)
```

后端 [`store.py:1503-1509`](backend/app/db/store.py)：

```sql
SELECT * FROM turns WHERE run_id=? ... ORDER BY created_at ASC LIMIT ?
```

**影响**：run 有 250 条 turn 时，UI 只显示**最早** 200 条，**最新 50 条对话不可见**。用户会误以为 agent 无响应或丢消息。

**验证步骤**（建议 E2E，不 mock）：

1. 在同一 run 发送 >200 轮对话；
2. 刷新 Chat 页；
3. 对比 `GET /turns?limit=1000` 总数与 UI 消息条数。

**修复建议**（需前后端协同）：

- 后端：改为 `ORDER BY created_at DESC LIMIT ?` 再反转为 ASC，或支持 `cursor`/`offset`；
- 前端：hydrate 时传 `limit=1000` 或循环分页直至 `has_more=false`。

### 4.2 SSE 与状态同步（P2 部分缓解）

| 机制 | 评估 |
|------|------|
| hydrate 门控 | ✓ `hydrating` 时不建 SSE |
| seq 去重 | ✓ `shouldSkipTimelineSeq` + 单测 |
| SSE 重连 | `streamUrl` deps 变化 → close + 新建；`lastSeqRef` + localStorage `atoms:last_seq:*` 持久化 seq |
| 乐观 send | 失败时 filter 掉 local message ✓ |
| retryLastAssistant | 先 splice UI 再 `api.retryRun`；API 失败时 assistant 已从 UI 消失 ✗ |

### 4.3 类型安全（P2）

全库约 **77 处** `any`（含 `types/chat.ts` 的 `payload: any`）。TurnAssembler、pendingApprovals、ToolApprovalCard 对 SSE payload 做运行时拼装，契约漂移时**静默丢字段**。

---

## Phase 5 — 冗余与技术债

| 类别 | 发现 |
|------|------|
| God component | ChatPage 应拆为 `useChatHydrate`、`useChatStream`、`useChatInput` 等 |
| 重复逻辑 | `renderInputTokens`（L154）与 `MessageItem.renderContent`（L298）均 tokenize mention |
| 死代码 | 注释的 `asstByMessageIdRef`、`toolArgsByIdRef`、`filesPulseKey`（L555-600） |
| 相似工具 | `chatScroll.ts` / `traceScroll.ts` 滚动辅助逻辑可评估合并 |
| ESLint | script 存在但 config 缺失 → CI 无法门禁 |

### 测试覆盖缺口

**已有**（67 tests）：

- utils：workspacePath、workspaceMentions、mentionFromInput、planSignature、pendingApprovals、chatScroll、traceScroll、traceDisplay、fileKind
- hooks：useRightDock

**缺失**（关键路径）：

- ChatPage（SSE、hydrate、send、approval）
- TurnAssembler（hydrate + applyEvent 对称性）
- api/client（http 错误、token header）
- Markdown/XSS 回归
- FileViewer / Office 预览
- MentionPicker、DragDrop（仅有 `.test.md` 文档，**非可执行**）

---

## 分级汇总

### Critical

*（本次 PoC 未发现可直接执行的 Markdown/XSS；原预估项降级）*

- 无独立 Critical 安全漏洞；**最高优先级正确性/性能问题归入 P0**。

### High（P0 + P1）

1. **长对话历史截断** — 最早 200 turns only（R-FE-P0-001）
2. **主 bundle 851 KB gzip** — 无 code splitting（R-FE-P0-002）
3. **JWT localStorage + SSE query 泄漏**（R-FE-P1-001/002）
4. **xlsx 依赖 CVE 且无修复**（R-FE-P1-003）
5. **Docx HTML 注入面**（R-FE-P1-004）
6. **ChatPage 单体架构**（R-FE-P1-005）
7. **llmInteractions / execution log 无界增长**（R-FE-P1-006/007）
8. **无 CSP**（R-FE-P1-008）

### Medium（P2 安全/正确性）

- Markdown 无显式 sanitize（默认缓解）
- 上传路径依赖后端
- SSE 重连 / retry 乐观 UI 边界
- 广泛 `any`
- MessageItem memo 流式击穿
- npm audit 其他漏洞、ESLint 缺失

### Low

- 死代码与重复 mention 渲染
- `http()` 错误字符串直出 UI
- `mermaid.initialize` 重复调用
- ResizeObserver 全局 resize

---

## 附录 A — PoC 命令（可复现）

```bash
cd frontend

# 基线
npm test
npm run build
npm audit

# Markdown / XLSX PoC（需 node --input-type=module，见审计过程脚本）
# 核心结论已写入 Phase 2.2 表格
```

## 附录 B — 建议验证用例（E2E，不 mock）

| ID | 场景 | 预期 |
|----|------|------|
| TC-FE-01 | Markdown 含 `javascript:alert(1)` 链接 | 点击不执行脚本（href 为空或剥离） |
| TC-FE-02 | 打开含 HTML 的 xlsx | 单元格转义显示，不执行脚本 |
| TC-FE-03 | run 有 250 turns，刷新 Chat | UI 显示 250 条（**当前预期失败：仅 200**） |
| TC-FE-04 | `npm run build` 主 chunk gzip | 记录 baseline 851 KB；目标 <500 KB |
| TC-FE-05 | 2h SSE 流式 + 开 debug drawer | heap 中 `llmInteractions` 不应无限线性增长 |

---

## 附录 C — 关联文档

- 风险登记表：[`frontend-risk-register.md`](frontend-risk-register.md)
- 后端 Agent 审计：[`agent-audit-report.md`](agent-audit-report.md)

---

## 明确未纳入范围

- Gateway Pod 生命周期、后端工具执行安全（见 agent 审计）
- Desktop Electron 壳层（除非影响 CSP/token 边界）
- **本次不修改应用代码**（仅产出报告）
