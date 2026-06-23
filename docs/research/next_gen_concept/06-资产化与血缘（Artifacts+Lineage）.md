# 06-资产化与血缘（Artifacts & Lineage）

## 1. 资产即建模目标
全要素建模系统的最终产出不是代码，而是**生产级工业资产**。所有资产必须符合 E-MCP 协议。

## 2. 核心资产清单 (Artifacts)
*   **要素资产**：`Entity`, `Environment`, `Entity_Type` 定义文件。
*   **算子资产**：`BusinessTool` 规范（含 L1 代码、L2/L3 模型权重、Gate 配置）。
*   **图资产**：`BusinessDAG` 拓扑定义、边约束。
*   **数据资产**：清洗后的 `Parquet` 数据、标准化后的训练样本 `Samples.jsonl`。
*   **评估资产**：建模过程报告、小模型评估报告、Gate 测试报告。

## 3. 血缘与可追溯性 (Lineage)
每一份资产必须包含元数据（Metadata）：
*   **Source**: 原始数据来源、文件哈希。
*   **Operator**: 建模该资产时使用的 Agent 版本、Skill 版本。
*   **Logic**: 生成该资产时的核心推理逻辑摘要（Thought Insight）。
*   **Validation**: 关联的测试用例与验证状态。

## 4. 版本与发布策略
*   **原子版本**：资产每次修改生成新 Hash。
*   **建模快照 (Modeling Snapshot)**：一组相互匹配的 `entities/entity_types/environments/tools/business_dag` 与训练产物（如 `theta_default/models/eval_report`）的集合，构成一个**可交付版本**（供推演/求解系统消费）。
*   **发布闸门**：只有通过训练验收与 Gate 统计审计的快照才能被标记为 `production`，并发布为稳定的对外交付物（例如 `config.yaml`、`{tool_id}.json`、`models/`）。

