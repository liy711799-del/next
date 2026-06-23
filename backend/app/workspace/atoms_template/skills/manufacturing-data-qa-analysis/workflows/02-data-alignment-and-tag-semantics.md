# Workflow 2: 数据对齐与点位语义 (Data Alignment & Tag Semantics)

## 目标
把“能算”的数据变成“算得对”的数据：
- 时间戳可对齐、可去重、可定义连续性
- 点位名可统一、可匹配到语义与单位
- 多源数据可合并且冲突规则清晰

> **前置依赖**：必须先完成本 skill 的 `workflows/01-data-source-inventory-and-lineage.md`，明确“对齐母表规格（Spec）”与合并契约；并已具备上游工艺 skill 的 `products/extracted/unit_inventory.md`（存在性三态）与 `products/extracted/entity_map.json`（塔级拓扑，topology-only）。

## 步骤

### Step 1: 时间列识别与解析（Time Contract）
必须明确：
- 时间列字段名（通常为第 2 列）
- 时区与格式（`YYYY-MM-DD HH:MM:SS` 等）
- 非法时间处理（`errors='coerce'` → NaT → 后续剔除/回溯）
- 采样频率（1min/5min/1h），以及对“连续”的定义（如相邻间隔 ≤ 30min）

### Step 2: 重复时间点处理（Dedup）
常见原因：
- 导出重复
- 多文件拼接重复
- 通讯重传

规则必须写清楚：
- `drop_duplicates(subset=[timestamp], keep='first')` 或 `keep='last'`
- 如同一时间点来自多源，按 `merge_contract` 的优先级处理

### Step 3: 多行表头（元数据层）处理
如果表格存在“多行表头”（描述/要点/规程/设计值/报警限等），建议拆成两层：
- **元数据层 header_meta**：点位 → 描述/单位/范围/设计值/报警限/来源
- **数据层 data_table**：时间点 → 点位值

后续处理要确保：
- 表头行在输出中**整体保留**（若业务需要）
- 或以结构化元数据文件输出（推荐，便于治理）

### Step 4: 点位名归一化（Tag Normalization）
推荐最小归一化规则：
- 分隔符统一：`-` → `_`
- 后缀忽略：`.PV/.MV/.OUT/.VALUE/.SP/.OP` 等按需去除
- 大小写统一：建议 upper

> **注意**：后缀忽略只用于“匹配/映射”，不建议直接丢弃在最终列名中（否则 PV/MV/OUT 可能混淆）。

### Step 5: 点位语义来源优先级（Description Priority）
为每个点位填充“物理含义/单位/范围/来源”，建议优先级如下（从高到低，项目可调整）：
1. **权威位号表/测点清单**（如公用位号表、仪表台账）
2. **历史 CSV 的描述行**（常见结构：第 1 行位号、第 2 行描述）
3. **报警/GDS 统计表、补充点位信息表**
4. **操作规程文本抽取/AI 摘要**（必须标注来源路径与置信度）

### Step 6: 生成数据字典与清洗规则草案
输出：
- `products/extracted/data_dictionary.md`（点位、含义、单位、类型、频率、范围、备注）
- `products/extracted/cleaning_rules.yaml`（物理越限、冻结值、重复时间点、短缺口填补策略等）
- `products/extracted/missing_tags.md`（缺失/未匹配点位清单 + 建议补齐路径）

#### 6.1 点位“缺失/未匹配”的类型（必须区分）
为了避免把“没有列”与“有列但没值”混为一谈，必须把缺失拆开统计：
0. **存在性未确认（ProcessNotConfirmed）**：来自上游工艺 skill 的 `products/extracted/unit_inventory.md` 中，条目为 **State_C（未确认存在）** 的单元/流股/产物。
   - 这类问题是“工艺侧证据不足”，不是“点位缺失”，禁止在此阶段写成“无计量点”。
   - 处理动作：回到上游工艺 skill 补证据（流程叙述/PFD/P&ID/设备清单/下游去向证据），把条目提升到 State_A 或 State_B 后再进入计量匹配。
1. **Schema 缺失（列缺失）**：母表中没有某个关键点位列（Tag 不存在）→ 属于对齐/合并问题，必须在此 workflow 解决。
2. **语义缺失（描述/单位缺失）**：列存在但没有可靠的含义/单位/范围 → 属于元数据治理问题，必须在此 workflow 补齐或标注来源等级。
3. **数据缺失（值缺失/NaN）**：列存在但某些时间段缺值 → 属于数据质量与稳态齐全性问题，需在 `workflows/03-steady-state-identification.md` 按连续段检查与处理。

建议在 `products/extracted/missing_tags.md` 中按上述各类分别输出清单与处理建议。

#### 6.2 “设备口径 vs 计量口径”强制对齐（泵号≠流量计）
在很多连续制造项目中，流程叙述常以“泵/设备编号”描述（例如“由某泵输送/由某泵决定负荷”），但数据计算必须以**计量点位**为准（流量计/累积量/功率计）。

必须产出一份“计量口径映射”（建议以 `products/extracted/tag_map.csv` 与 `products/extracted/entity_map_enriched.json` 表达）：
- 文档对象（设备/泵/流股/能量注入） → 计量点位（FT/TT/PT/累计量/功率等）
- 并指明“指标口径的唯一合法来源”（metric-of-record）：例如负荷口径必须使用 FT，而非泵运行信号

**存在性闸门（必须）**：
- 仅当对象在 `products/extracted/unit_inventory.md` 中为 **State_A/State_B** 时，才允许进入“计量点匹配/metric-of-record 确认”。
- 若对象为 **State_C**，在 `products/extracted/missing_tags.md` 中归类为 **ProcessNotConfirmed**，并回到上游工艺 skill 补证据；禁止将其写成“无计量点/需要代理”。
- 若对象为 **State_A/State_B** 但确实无法匹配到任何计量点位，才允许将其标注为“**可能无计量点（候选代理待定）**”，并给出候选代理规则与证据链（例如：累计量替代瞬时流量、下游合并流量替代、功率计/阀位作为弱代理等）。

> **Rule**：任何 KPI/单耗/标杆计算，必须引用该映射中的“metric-of-record”点位；禁止直接用设备编号/泵号替代计量点位。

#### 6.3 基于塔级拓扑补齐点位（Tower Topology Enrichment）
输入：
- `products/extracted/entity_map.json`（来自上游工艺 skill，节点=精馏塔+公用工程，边=物流/能量；不含点位号）
- `products/extracted/unit_inventory.md`（来自上游工艺 skill，存在性三态）
- `products/extracted/mother_table_aligned.csv` 的列名（来自本 skill workflow01）与/或权威位号表

目标：把拓扑图变成“能计算”的映射，并进行可用性校验：
- **对每条物流边（material edge）**：补齐 `flow_tag`（优先 FT/累计量）与单位；必要时补齐 `composition_tags`（可选）。
- **对每条能量边（energy edge）**：补齐 `steam_flow_tag` / `cw_flow_tag` / `power_tag` 等，并标注压力等级/单位（如适用）。
- **对每个塔节点（tower node）**：按项目需要补齐 `top_temp_tag` / `bottom_temp_tag` / `pressure_tag` / `level_tag` 等（用于稳态判据或诊断）。

校验（必须）：
- 补齐的每个 tag 必须能在母表列名或位号表中找到；找不到则进入 `products/extracted/missing_tags.md`，并按本 workflow 的缺失类型分类输出。
- 若某对象在 `products/extracted/unit_inventory.md` 为 State_C，则该对象的任何“边/节点补齐”都应停下并归类为 `ProcessNotConfirmed`（不得写成无计量点）。

输出（新增）：
- `products/extracted/tag_map.csv`：一行一个 mapping（对象/边/节点 → tag → role → 单位/来源/置信度）
- `products/extracted/entity_map_enriched.json`：在 `products/extracted/entity_map.json` 的 nodes/edges 上补齐 tags 与 role（用于自动校验与下游计算）

## 产出物
- `products/extracted/data_dictionary.md`（建议使用模板：`templates/data_dictionary.md.tpl`）
- `products/extracted/cleaning_rules.yaml`（建议使用模板：`templates/cleaning_rules_draft.yaml.tpl`）
- `products/extracted/missing_tags.md`
- `products/extracted/tag_map.csv`（拓扑补齐后的计量口径映射）
- `products/extracted/entity_map_enriched.json`（tower topology + tags）

## 闸门（确认后进入下一 Workflow）
在进入 `workflows/03-steady-state-identification.md`（稳态识别）或任何 KPI/单耗/标杆计算前，必须确认本 workflow 产出无误，并在 `products/extracted/data_dictionary.md` 或 `products/extracted/missing_tags.md` 末尾追加“确认记录”（日期/确认人/结论/疑点与后续动作）。最少确认：
- **强制产出物是否齐全**：`products/extracted/data_dictionary.md`、`products/extracted/cleaning_rules.yaml`、`products/extracted/missing_tags.md`、`products/extracted/tag_map.csv`、`products/extracted/entity_map_enriched.json` 是否都已生成且内容完整。
- 点位语义来源优先级已执行：权威位号表/描述行/补充点位信息表等来源记录清晰、置信度合理。
- `products/extracted/missing_tags.md` 已区分 `ProcessNotConfirmed` 与 schema/语义/数据缺失，避免“工艺未确认”被误写成“无计量点”。
- `products/extracted/tag_map.csv`/`products/extracted/entity_map_enriched.json` 的 metric-of-record 映射可用于计算，且能在母表列名/位号表中验证存在。

## 示例（Example）
常见做法示例（仅展示方法，不依赖具体项目文件）：
- 位号表/仪表台账作为“点位语义与单位”的第一权威来源
- 历史 CSV 第二行常包含“描述行”，可作为语义补齐来源之一
- 多行表头建议拆为 `header_meta`（元数据）+ `data_table`（数据层），避免后续误读
