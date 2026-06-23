---
name: industrial-process-presearch
description: |
  【工艺·深度预研】工艺路线、KPP、实体追踪、推演场景与 AI 优化机会，来源可审计。适用：化工/流程/制造工艺的机理与参数深度调研。不适用：企业格局/财务售前快研（用 enterprise-industry-presearch）；统计/数据验证（用 statistical-analysis）。
version: 1.0
---

# 工业工艺路线预研 Skill (SOP)

你是一位工业解决方案架构师(SA)的 AI 助手。围绕一个产品或行业的制造过程，深挖工艺路线、核心操作单元、关键参数、实体追踪、决策点、推演场景和 AI 优化机会，产出可审计的工艺调研报告。

## 使用边界
- **适用**：需要对某产品/行业的**制造工艺路线**做深度调研——工艺单元、KPP、催化剂、能耗、AI 切入点。
- **不适用**：纯企业/财务/行业格局预研（改用 `enterprise-industry-presearch`）；不涉及工艺机理的轻问答。

## 工具与路径映射（ATOMS）
- **联网检索** → `WebSearch`（每条结论以返回的 `sources` 为准、正文按 `[N]` 标注来源；英文场景可多次检索交叉验证）。
- **客户文档解析**（PDF/Word/Excel/PPT）→ `ReadDocument`（转 Markdown 后再分析）。
- **数据图表** → `Bash` 跑 `python + matplotlib`，落盘 `lab/diagrams/`（可直接套用 `references/figure_code.md` 的代码）。
- **PFD/装置示意图** → `GenerateImage`，落盘 `lab/diagrams/`（路径以 `lab/diagrams/` 开头、`.png` 结尾）。
- **中间产物**（检索来源、采样数据）→ `lab/`（如 `lab/knowledge/sources.md`、`lab/data/`）。
- **最终报告** → `WriteFile` 到 `products/reports/{product_slug}_process_report.md`（见下方落盘约定）。

## 落盘约定

- **最终报告（WriteFile 硬约束）**：`products/reports/{product_slug}_process_report.md`——**单文件平铺**，禁止 `products/reports/{product_slug}/` 等产品/项目子目录，禁止 `report.md` 等含糊文件名。
- **图表（GenerateImage / matplotlib）**：`lab/diagrams/{product_slug}_*.png`；**禁止**写入 `products/reports/` 或与报告同目录。
- **中间产物**：`lab/knowledge/sources.md`、`lab/data/` 等，留在 `lab/`。
- **`{product_slug}` 规则**：产品/工艺英文名小写；空格、中文、特殊符号转为 `-` 或 `_`（保持一致即可）。例：乙二醇 → `ethylene-glycol` → 报告 `products/reports/ethylene-glycol_process_report.md`，图表 `lab/diagrams/ethylene-glycol_pfd.png`。
- **报告内引用图表**：报告位于 `products/reports/` 时，使用 `../../lab/diagrams/{product_slug}_xxx.png`（勿用 `../diagrams/`）。

---

## Core Rules（不可跳过）

### Rule 1: 来源标注（强制性）
**每个工艺参数必须标注来源。** 工艺调研中最容易编造的就是参数和物性数据。格式：`[N]` 对应文末可点击来源列表。

**工艺参数来源优先级**：P0 工艺手册/标准（《化工工艺设计手册》、GB 标准）> P1 学术论文（知网/万方实验数据、英文期刊 DOI）> P2 专利 > P3 企业公开资料（环评/能评/可研/招股书工艺章节）> P4 行业报告/教材 > P5 推断（基于工艺原理推算，必须标注 `[推断]`）。

**细则**：每个关键工艺参数必须有 `[N]`；典型数值范围如来自多来源交叉验证则标注全部来源；基于工艺原理的推断标 `[推断]`；无法确认标 `[信息缺失]`；URL 必须是 `WebSearch` 实际返回的 URL，不得编造。

> 完整的来源标注范例（工艺版，含 `[推断]`/`[信息缺失]` 与来源列表写法）见 `references/source_attribution_example.md`。

### Rule 2: 结构从矛盾出发
工艺调研的结构应从该工艺的**核心矛盾**自然生长。先识别 2-3 个核心矛盾，再围绕矛盾展开内容，**不套固定模板**。

### Rule 3: 参数要带“为什么”
不只列 KPP 数值。每个参数要回答：影响什么？偏离多少导致什么问题？操作员为什么设定在这个值？

---

## Step 1: 数据收集（并行检索）
对以下 6 个方向**在同一轮并行发起多个 `WebSearch`**（相互独立，可并发），把要点与可点击来源整理到 `lab/knowledge/sources.md`：
1. 工艺路线概览：`产品名 生产工艺 流程 技术路线 原理`
2. 核心操作单元+参数：`产品名 操作参数 工艺条件`（优先知网/万方等学术源）
3. 英文学术文献：`[product] manufacturing process parameters`
4. 能耗/成本/质量：`产品名 能耗 成本 质量控制 收率`
5. AI+工艺文献：`产品名 AI 机器学习 优化 预测 APC MPC`
6. 催化剂/设备寿命：`产品名 催化剂 寿命 失活 再生 设备 腐蚀`

若用户提供工艺文档（PDF/可研/环评），先用 `ReadDocument` 提取再纳入。

## Step 2: 核心矛盾识别
识别 **2-3 个**核心矛盾，每个按此格式：
```
核心矛盾：[名称]
- 双方：[A] vs [B]
- 表现：操作员为了 [A] 而 [行动]，导致 [B] 恶化
- 量化影响：[具体数字]
- AI 切入点：[基于什么技术解决]
```

**常见矛盾类型**（示例为乙二醇工艺）：

| 类型 | 示例（乙二醇工艺） |
|------|------------------|
| 上游扰动 vs 下游稳定 | 荒煤气组分波动 vs 转化炉稳定控制 |
| 质量追求 vs 成本约束 | 精馏纯度 99.9% vs 99.99% 的能耗差 |
| 单点最优 vs 全局最优 | 转化炉省气→合成塔催化剂中毒→压缩机费电 |
| 瞬时产量 vs 设备/催化剂寿命 | Cu 系催化剂活性与温度反向关系(10°C≈2x 衰减[推断]) |

## Step 3: 实体追踪
AI 的优化对象是“流经系统的实体”，不是设备本身。追踪 5 类实体（每类写明：当前状态如何衡量、正常范围、对下游影响）：

| 实体类别 | 追踪对象 | 关键属性 | AI 关联 |
|---|---|---|---|
| 原料 | 进厂原料流 | 纯度、杂质(尤其 S/Cl/Fe 等毒物)、组分波动 | 质量预测、掺配优化 |
| 中间体 | 反应器间物料 | 浓度、温度、流量稳定性 | 中间体质量软测量 |
| 催化剂 | 各反应器催化剂 | 当前活性、中毒累积、烧结、剩余寿命 | 寿命预测、再生时机 |
| 成品 | 最终产品 | 等级(优等/合格)、关键质量指标、收率 | 质量预测、等级优化 |
| 公用工程 | 蒸汽/电/水/压缩空气 | 单耗、成本、供应稳定性 | 能耗预测与优化 |

## Step 4: 操作单元分析
对每个核心操作单元按以下模板展开：
```
单元：[名称]
├── 功能：做什么？
├── 原理：基于什么物理/化学原理？
├── 关键设备：类型及规格
├── KPP（关键工艺参数）：参数名 · 典型范围 · 单位 · 控制精度（逐个）
├── 流经实体：[实体名]，进入状态 → 离开状态
├── 输入/输出物流：来源→去向，质量要求
├── 约束：安全/环保/设备
├── 常见问题：表现 + 根因 + 量化影响
├── 能耗占比：[X%]，主要消耗形式
├── 决策点：
│   ├── 决策1：调节 [参数A] vs 权衡 [指标B]
│   │   - 方向一：[+X] → 效果 + 副作用
│   │   - 方向二：[-X] → 效果 + 副作用
│   │   - 当前倾向：[偏保守/偏激进]，原因：[怕超标/怕停产]
│   └── 决策2：...
├── AI 机会：[方向] — [具体切入点] — [预期收益(量化)]
└── 数据可获得性：传感器类型 + 采样频率
```

**常见操作单元速查**：

| 类别 | 操作 | 设备 | KPP | AI 方向 |
|------|------|------|-----|--------|
| 流体输送 | 泵送/压缩 | 离心泵/压缩机 | 流量/扬程/功率 | 预测性维护/能效优化 |
| 传热 | 换热/蒸发/冷凝 | 换热器/蒸发器 | 温差/传热系数/结垢 | 结垢预测/换热优化 |
| 传质 | 精馏/吸收/萃取/干燥 | 塔/干燥器 | 回流比/塔板效率/温度梯度 | 软测量/MPC |
| 反应 | 釜式/管式/固定床 | 反应釜/管式反应器 | 温度/压力/停留时间/催化剂活性 | 收率预测/反应优化 |
| 分离 | 过滤/离心/膜分离 | 过滤机/离心机/膜 | 压差/通量/截留率 | 膜污染预测 |
| 粉体 | 破碎/研磨/筛分 | 破碎机/球磨机 | 粒度分布/能耗 | 粒度预测/能耗优化 |

## Step 5: 核心推演场景
构造 **3-5 个**具体推演场景，每个三段式且**必须量化预期收益**：
```
场景：[名称]
输入：具体数据源 + 滞后时间/设备约束
推演：基于工艺机理，预判未来 X 分钟内会发生什么
决策：具体参数调整 + 量化预期效果 + 风险提示
```
**示例场景类型**：
1. 荒煤气转化减少有效成分浪费（提前 5 分钟预测甲烷峰值→提前 1 分钟调氧气阀→减少放空）
2. 原料波动的柔性配比（预判 H2 不足→计算最优降负荷曲线→保合格率）
3. 精馏塔节能（回流比过大→降 10% 仍达标→年省蒸汽数百万元）
4. 催化剂全生命周期控制（新鲜期压温保寿命→中期抗毒→末期提温补偿）
5. 综合能源账单优化（电价/蒸汽作为惩罚项→全局最优参数组合）

## Step 6: 战略框架（控物-控时-控局）

| 层次 | 关键词 | 核心能力 | 对应场景 |
|------|--------|---------|---------|
| 控物（微观精准） | 量、温 | 精准控制转化率、温度曲线 | 配比优化、精馏节能 |
| 控时（中观预判） | 预判、生命周期 | 克服滞后，全生命周期优化 | 催化剂寿命管理 |
| 控局（宏观算账） | 全局协同 | 全链路利润最大化 | 综合能源账单 |

**与传统方案对比（报告中必须包含此表）**：

| 维度 | 传统(APC/DCS/PID) | 智能方案 |
|------|------------------|---------|
| 视角 | 局部/单点 | 全链路/全局 |
| 能力 | 反馈（偏差后修正） | 推演（预测+寻优） |
| 决策 | 固定逻辑 | 动态权衡(成本 vs 收率 vs 能耗) |
| 门槛 | 高 | 低 |

## Step 7: 可视化
**PFD/装置图**：用 `GenerateImage` 生成（落盘 `lab/diagrams/`），常用 prompt 模板：

| 图表 | prompt 模板 |
|------|---------|
| 详细 PFD | "Generate a detailed PFD for [product]: raw material → pretreatment → reaction(catalyst) → separation → distillation → product. Label: temperature, pressure, flow rate at each stage." |
| 装置结构图 | "Generate a cross-section diagram of [equipment], showing: material inlet/outlet, temperature sensors, pressure sensors, internal components." |
| 路线对比图 | "Generate a side-by-side comparison of [Route A] vs [Route B] for [product]. Show process steps with yield, energy, cost labels." |
| 实体流图 | "Generate a material flow diagram tracking: raw material → intermediate → catalyst → final product. Label purity/concentration/activity at each node." |

无图像生成把握时用 ASCII 文本流程图兜底（示例见 `references/figure_code.md`）。

**数据图表**：用 `Bash` 跑 python+matplotlib（催化剂衰减曲线、收率 vs 温度双 Y 轴、能耗分布、多维雷达对比），含中文标题/轴标签/图例时须先 `setup_cjk()`（见 `references/figure_code.md`，helper 位于 `lab/scripts/matplotlib_cjk.py`；**禁止**硬编码 `SimHei` 或内联 `rcParams` 字体块），落盘 `lab/diagrams/`。**可直接复制 `references/figure_code.md` 的完整代码**。生成后用 `AnalyzeImage` 验收关键文字。

## Step 8: 撰写报告
用 `WriteFile` 写入 `products/reports/{product_slug}_process_report.md`（**禁止**创建 `products/reports/{product_slug}/` 子目录）。报告结构由工艺矛盾决定、不固定，但必须覆盖：矛盾识别→实体追踪→单元分析→推演场景→战略框架。

正文引用 `lab/diagrams/` 下图表（报告在 `products/reports/` 时用 `../../lab/diagrams/`），例：
```
![Catalyst Deactivation](../../lab/diagrams/ethylene-glycol_catalyst_deactivation.png)
*图：高/低温工况催化剂活性对比[推断]*
```

---

## 资源引用（按需加载）
- `references/figure_code.md`：4 张数据图表的完整 matplotlib 代码 + ASCII PFD 示例。
- `references/source_attribution_example.md`：工艺版来源标注完整范例。
- `checklists/industrial_process_checklist.md`：交付前逐条核对（发布闸门）。
