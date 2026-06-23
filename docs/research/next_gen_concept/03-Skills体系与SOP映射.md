# 03-Skills 体系与 SOP 映射

## 1. 什么是 Skill？
Skill 是**按需加载的全要素建模 SOP**。它不是 Python 代码，而是结构化的 Markdown 文档，包含了该阶段的“方法论、模板、检查清单（Checklist）”。

## 1.1 什么时候需要用 Skills？（判据）
当且仅当同时满足以下两条时，将该能力固化为 Skill：
1. 该任务会反复做（跨项目/跨客户/跨场景重复出现）。
2. 该任务有稳定的方法论或检查清单（可被写成 SOP）。

不满足则不做 Skill：交给 Agent 临时搜索、临时推理与临时代码生成即可（避免过度工程化）。

## 2. 建模阶段与 Skills 映射

| 建模阶段 | Skill 模块 | 核心指令内容 | 关键资产产出 |
| :--- | :--- | :--- | :--- |
| **S1. 数据理解** | `data-profiling` | 业务键识别、属性分布分析、数据字典生成 | `data_overview.json` |
| **S2. 类型系统（Entity/Env Types）** | `type-system` | 抽象 `EntityType/EnvironmentType`、单位/量纲、ID策略；为 Tool contracts 提供地基 | `entity_types.json`、`environment_types.json`、`units_map.json`、`id_policy.json` |
| **S3. 数据治理** | `data-governance` | 脏数据模式识别、自动清洗脚本生成、一致性验证、血缘记录 | `cleaned_data.parquet`、`governance_scripts/`、`data_lineage.json` |
| **S4. 轨迹构建（Entities/Environments）** | `trajectory-construction` | 构造 `Entity.states[]` 与 `Environment.states[]`，并生成 `derived_features` 口径 | `entities.json`、`environments.json`、`derived_features_spec.json` |
| **S5. 业务工具抽取（BusinessTools）** | `tool-abstraction` | **基于状态迁越反推算子**；固化 Tool `meta.contracts`、L1 骨架方向、Gate 雏形 | `tools.json`、`rag_evidence_{tool_id}.json`（推荐） |
| **S6. 逻辑 DAG 组装** | `dag-assembly` | 基于 contracts 的可组合性验证与因果边推理（允许环但需显式） | `business_dag.json`、`dag_validation.json` |
| **S7. 训练数据准备（参数驱动口径）** | `sample-preparation` | 从 (S,E,S') 构造参数驱动训练样本；对齐 `theta_default_version/delta_theta/sigma` 口径 | `train_samples_{tool_id}.jsonl`、`dataset_info.json` |
| **S8. Tool 训练与校准验收** | `tool-training-calibration` | profiling→`theta_default`→参数反演→训练 L2/L3→校准与 Gate 统计→决定退化策略 | `theta_default.json`、`inversion_results_{tool_id}.*`、`models/{tool_id}/`、`eval_report_{tool_id}.json` |
| **S9. 版本发布与对接交付** | `release-assetization` | 版本化发布“建模快照”，形成推演系统可消费的稳定交付物 | `config.yaml`、`{tool_id}.json`、`models/`（可选）、`assets_manifest.json` |

## 3. Skill 目录规范
Skills 是“按需加载的上下文容器”，应以文件夹组织，并支持版本控制与渐进式披露（Lazy Loading）。

### 3.1 标准目录结构
每个 Skill 目录（如 `skills/tool-abstraction/`）必须包含：
*   `SKILL.md`: 核心入口（元数据 + 指令 + 资源引用）。
*   `workflows/`: 分步骤 SOP（建议按子任务拆成多个文件）。
*   `templates/`: 产物模板（JSON/YAML/MD），用于保证资产口径稳定。
*   `checklists/`: **强制性的自检清单**（在提交产物前必须逐条核对）。

### 3.2 SKILL.md 的三层结构（最小稳定协议）
`SKILL.md` 必须包含三段（对应“索引→执行→按需加载”）：
1. **元数据（frontmatter）**：`name`、`description`（用于启动时只加载索引）。
2. **指令正文**：定义“什么时候使用本 Skill、执行步骤、必须产物、失败判据与回滚行为”。
3. **资源引用**：指向 `workflows/`、`templates/`、`checklists/`，并说明读取顺序（只读必要文件）。

示例模板：

```markdown
---
name: tool-abstraction
description: 基于 Entity/Environment 状态迁越反推 BusinessTool，并固化 contracts、L1 骨架与 Gate 雏形
---

# 使用边界
- 适用：当已存在 `entities.json/environments.json/entity_types.json/environment_types.json`
- 不适用：当数据尚未统一口径或尚未构造状态轨迹（先执行 trajectory-construction）

# 执行流程（概述）
1. 读取 workflows/01-intent.md
2. 读取 workflows/02-from-transition-to-tool.md
3. 读取 checklists/pre_publish.md 并逐条自检
4. 按 templates/tools.json.tpl 生成 `tools.json`

# 资源引用（按需加载）
- workflows/01-intent.md
- workflows/02-from-transition-to-tool.md
- templates/tools.json.tpl
- checklists/pre_publish.md
```

### 3.3 Checklist 的强制语义
Checklist 不是“建议”，而是**发布闸门**的一部分。任何一个关键条目失败，必须：
*   返回到上一步补齐证据/口径；或
*   明确标记为“退化交付”（例如仅交付 L1 + 保守 contracts），并把原因写入建模报告。

## 4. 加载与执行逻辑
1.  **意图识别**：Agent 根据当前任务目标匹配最相关的 Skill 索引。
2.  **内容注入**：系统将选定的 `SKILL.md` 内容注入 Agent 的上下文。
3.  **约束执行**：Agent 必须按照 Skill 中的 Workflow 和 Checklist 执行任务。
4.  **结果验证**：根据 Skill 提供的模板生成资产。

## 5. 懒加载（Lazy Loading）与最小上下文策略
为避免把“全流程 SOP”一次性塞进上下文，加载策略应遵循：
*   **启动只加载索引**：仅加载各 Skill 的 `name + description`。
*   **运行时再加载入口**：命中某个 Skill 后，读取其 `SKILL.md`。
*   **再按需加载资源**：只读取该次任务真正需要的 workflow/template/checklist 文件。

## 6. Skill 的迭代机制（越用越稳）
每个 Skill 都必须可迭代：把成功与失败转化为可复用资产，而不是把经验写死在代码里。

*   **成功案例**：提取“关键决策点 + 证据模式 + 产物结构”，更新 `workflows/` 或 `templates/`。
*   **失败教训**：把失败模式固化为 `checklists/` 的新条目（或更严格的拒绝条件）。
*   **知识沉淀**：与行业/客户知识库的条目建立引用（RAG 可检索），避免重复解释同一公式/口径。

