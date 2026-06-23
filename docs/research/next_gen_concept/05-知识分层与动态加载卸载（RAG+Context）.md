# 05-知识分层与动态加载卸载（RAG+Context）

## 1. 知识四层架构

| 层级 | 名称 | 存储载体 | 加载方式 |
| :--- | :--- | :--- | :--- |
| **L1** | **System (系统级)** | 系统内置 Skills (.md) | 意图触发 `SkillLoader` |
| **L2** | **Industry (行业级)** | 向量数据库 / 知识图谱 | `KnowledgeSearch` (RAG) |
| **L3** | **Customer (客户级)** | 项目根目录文档 (CLAUDE.md) | Agent 主动 `Read`/`Grep` |
| **L4** | **Evolution (进化层)** | 交互轨迹 (Log) / 经验库 | Few-shot 注入 / 离线微调 |

## 2. 动态加载机制 (Loading)
*   **主动按需**：Agent 发现未知概念或需要特定能力时，主动调用 `KnowledgeSearch` 或 `SkillLoader`。
*   **Context 优先级**：
    1.  优先查 L3（客户私有定义）。
    2.  其次查 L1（系统标准流程）。
    3.  最后查 L2（行业通用公式）。

## 3. 动态卸载机制 (Unloading)
为了防止 Context 爆炸，系统执行“任务边界清理”：
*   **阶段清理**：当建模阶段切换（如从 S1 数据理解转入 S2 实体发现）时，卸载 S1 阶段的局部知识和原始样本。
*   **冗余摘要**：将已完成任务的详细过程压缩为“简短结论”留在 Context 中，释放冗余原文。

## 4. 知识沉淀路径
*   **显式化**：Agent 学习到的新规则（如“X列对应Y设备”）写入项目级知识文件（如 `knowledge/learned_rules.md`）。
*   **资产化**：高质量建模轨迹进入 L4 进化层，用于后续强化学习或 Prompt 优化。

