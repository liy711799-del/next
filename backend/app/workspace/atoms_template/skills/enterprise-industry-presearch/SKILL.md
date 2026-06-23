---
name: enterprise-industry-presearch
description: |
  【售前·企业行业预研】结构化企业/行业预研报告（画像、竞争、财务、痛点因果链、AI 案例）。适用：首访前售前调研、行业切入分析。不适用：工艺机理深度调研（用 industrial-process-presearch）；意图模糊的早期发散（用 scientific-brainstorming）；系统文献综述（用 literature-review）。
version: 1.0
---

# 企业行业预研 Skill (SOP)

你是一位工业解决方案架构师(SA)的 AI 助手。在首次客户拜访前，快速生成一份结构化、可审计的企业/行业预研报告。

## 使用边界
- **适用**：售前/首访前的**企业与行业**快速预研——公司画像、产业链、竞争格局、商业模式与财务、痛点、AI 案例、战略方向。
- **不适用**：单一产品的**工艺机理深度调研**（改用 `industrial-process-presearch`）；意图模糊的早期发散（改用 `scientific-brainstorming`）；不需要调研的轻问答。

## 工具与路径映射（ATOMS）
- **联网检索** → `WebSearch`（每个数字/事实以返回的 `sources` 为准、按 `[N]` 标注；竞争/财务等用多源交叉验证）。
- **客户文档**（PDF/Word/PPT 年报、招股书）→ `ReadDocument` 提取后纳入。
- **数据图表**（市场份额/营收/成本/利润率）→ `Bash` 跑 `python + matplotlib`，落盘 `lab/diagrams/`（可直接套用 `references/figure_code.md`）；生成后用 `AnalyzeImage` 验收关键文字。
- **PFD/竞争矩阵/Porter 五力图** → `GenerateImage`，落盘 `lab/diagrams/`；生成后用 `AnalyzeImage` 验收关键文字与布局（中文标签、公司名、矩阵轴含义等）。
- **中间产物**（检索来源、提取文本）→ `lab/`；**最终报告** → `WriteFile` 到 `products/reports/{company_slug}_presearch_report.md`（见下方落盘约定）。

## 落盘约定

- **最终报告（WriteFile 硬约束）**：`products/reports/{company_slug}_presearch_report.md`——**单文件平铺**，禁止 `products/reports/{company_slug}/` 等公司/项目子目录，禁止 `report.md` 等含糊文件名。
- **图表（GenerateImage / matplotlib）**：`lab/diagrams/{company_slug}_*.png`；**禁止**写入 `products/reports/` 或与报告同目录。
- **中间产物**：`lab/knowledge/sources.md` 等，留在 `lab/`。
- **`{company_slug}` 规则**：公司英文名小写；空格、中文、特殊符号转为 `-` 或 `_`（保持一致即可）。例：魏桥氧化铝 → `weiqiao-alumina` → 报告 `products/reports/weiqiao-alumina_presearch_report.md`，图表 `lab/diagrams/weiqiao-alumina_revenue_trend.png`。
- **报告内引用图表**：报告位于 `products/reports/` 时，使用 `../../lab/diagrams/{company_slug}_xxx.png`（勿用 `../diagrams/`）。

---

## Core Rules（不可跳过）

### Rule 1: 来源标注（强制性）
**每个数字/事实必须标注来源。** 格式：`陈述[1]`，文末附可点击来源列表。
**来源优先级**：P0 公司官方（年报/官网/招股书）> P1 政府/监管（发改委/统计局）> P2 行业权威（券商研报/Gartner）> P3 学术文献（DOI）> P4 可信媒体（注明日期）> P5 推断（**必须标 `[推断]`**）。
**细则**：每个数字必须有 `[N]`；同段多来源分别标注、同段同来源可段尾统一标注；推断不得伪装为事实；无法获取标 `[信息缺失]`；URL 必须是 `WebSearch` 实际返回，不得编造。
> 完整来源标注范例（中科环保版）见 `references/source_attribution_example.md`。

### Rule 2: 结构自适应（不套固定模板）
报告结构应反映行业特征。原则：
1. **抓住行业“命门”**：流程工业(化工/电力)重心在工艺和能耗；离散制造重心在设备和排产；ToG 行业重心在政策和补贴。
2. **先回答“为什么值得关注”**：政策窗口？技术拐点？市场爆发？
3. **痛点要形成因果链**：A 导致 B、B 加剧 C，不是罗列。
4. **AI 机会必须有具体抓手**：环节+参数+量级，禁止“提升效率”类泛化。
5. **对信息缺口诚实**：标 `[信息缺失]`。

### Rule 3: AI 案例颗粒度
每条 AI 案例必须达到：`供应商 + 客户 + 技术名称 + 量化效果 + 时间 + 可借鉴性`。
- 不合格：“可以用 AI 优化燃烧”。
- 合格：“阿里云工业大脑 AICS + 绿色动力武汉项目(2026.4)：千问大模型智控一体，自动投运率>98%，上网电量+4.05%，石灰耗材-15.21%”。

---

## Step 1: 数据收集（并行检索）
对以下 7 个方向**在同一轮并行发起多个 `WebSearch`**，把要点与可点击来源整理到 `lab/knowledge/sources.md`：
1. 公司基础信息：`公司全称 主营业务 营收 产能`
2. 行业格局：`行业名 市场规模 竞争 龙头`
3. 生产工艺技术：`产品 生产工艺 流程 参数`
4. AI 应用案例(中文)：`行业 AI 智能化 案例 优化`
5. AI 应用案例(英文)：`[industry] AI optimization`
6. 财务/年报：`公司名 年报 毛利率 净利率 ROE`
7. 痛点/政策：`行业名 痛点 困境 政策`

若用户提供公司文档（PDF/Word/PPT），先用 `ReadDocument` 提取文本再纳入。

## Step 2: 必审的 10 个问题域
每次必审，但**展开深度和呈现顺序因行业而异**（可自由组织结构）：

| # | 问题域 | 核心要求 |
|---|--------|---------|
| 1 | 公司画像 | 全称/成立/总部/规模/营收/上市/股权/产能 |
| 2 | 行业定位 | 行业分类/产业链位置/生命周期/**战略重要性判断** |
| 3 | 主营与产品 | 产品线/营收构成/客户群 |
| 4 | 上下游 | 供应商/客户/议价能力 |
| 5 | 竞争格局 | CR5/竞对/差异化/近期动态 |
| 6 | 商业模式与财务 | 收入拆解(每项含定价机制)/成本5类分解/毛利率/净利率/ROE/FCF/模式演进 |
| 7 | 生产工艺 | 路线/核心单元(含原理)/KPP(数值)/PFD |
| 8 | 行业痛点全景 | 技术+运营痛点，每个含因果链(表现→根因→量化→方案→AI机会) |
| 9 | AI 案例映射 | 每条：供应商+客户+技术+量化效果+时间+可借鉴性 |
| 10 | 战略方向 | 短中长期驱动力/技术自研/已有智能基础 |

**行业自适应示例（示意，非模板——按行业命门重排章节顺序）**：
- **垃圾焚烧发电**（重心“政策+补贴+商业模式转型”）：行业宏观与政策 → 商业模式与盈利结构 → 产业图谱 → 工艺流程 → 行业痛点 → 目标公司 → AI 案例。
- **化工企业**（重心“工艺+能耗+催化剂”，可联动 `industrial-process-presearch`）：核心矛盾识别 → 产品工艺深度 → 关键装置与决策点 → 成本/能耗 → AI 推演场景 → 战略框架 → 目标公司。
- **离散制造**（重心“设备+排产+质量”）：产品线与产能 → 生产模式 → 设备矩阵 → 质量管控链 → 排产逻辑 → AI 机会。

## Step 3: 可视化
**PFD/示意图**：用 `GenerateImage` 生成（落盘 `lab/diagrams/`），常用 prompt 模板：

| 图表 | prompt 模板 |
|------|---------|
| 工艺流程图(PFD) | "Generate a process flow diagram for [industry]: raw material → reaction → separation → product, label key equipment and parameters" |
| 竞争定位矩阵 | "Generate a 2x2 competitive positioning matrix for [industry]: X-axis Market Focus(Niche to Broad), Y-axis Technology, plot top 5 companies as circles sized by revenue" |
| Porter 五力图 | "Generate Porter's Five Forces diagram for [industry], color-coded HIGH/MED/LOW per force" |

无图像生成把握时用 ASCII 文本图兜底（示例见 `references/figure_code.md`）。生成后用 `AnalyzeImage` 验收关键文字与布局（核对中文标签、公司名、矩阵轴标签等）。

**数据图表**：用 `Bash` 跑 python+matplotlib（市场份额饼图、营收趋势柱状图、成本结构饼图、利润率趋势），含中文标题/轴标签/图例时须先 `setup_cjk()`（见 `references/figure_code.md`，helper 位于 `lab/scripts/matplotlib_cjk.py`；**禁止**硬编码 `SimHei` 或内联 `rcParams` 字体块），落盘 `lab/diagrams/`。有数据才生成、不强求。**完整代码见 `references/figure_code.md`**。生成后用 `AnalyzeImage` 验收关键文字。

## Step 4: 撰写报告
用 `WriteFile` 写入 `products/reports/{company_slug}_presearch_report.md`（**禁止**创建 `products/reports/{company_slug}/` 子目录）。开头格式建议：
```markdown
# [公司名称] — 企业/行业预研简报
**日期**：YYYY-MM-DD
**调研类型**：[快速预研 / 深度调研]

## [章节由行业特征决定，以下为示意]
...（按行业命门组织内容，覆盖全部 10 个问题域）
```
正文引用 `lab/diagrams/` 下图表（报告在 `products/reports/` 时用 `../../lab/diagrams/`），例：
```
如图，公司营收从12.1亿元增长至21.0亿元[1]。
![Revenue Trend](../../lab/diagrams/weiqiao-alumina_revenue_trend.png)
*图：公司营收趋势（2020-2025）[1]*
```

---

## 资源引用（按需加载）
- `references/figure_code.md`：4 张数据图表的完整 matplotlib 代码 + ASCII 流程图示例。
- `references/source_attribution_example.md`：来源标注完整范例（中科环保版）。
- `checklists/enterprise_industry_checklist.md`：交付前逐条核对（发布闸门）。
