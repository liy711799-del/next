# ${PROJECT_NAME}项目级验收Checklist（模块化）

> 本Checklist由 `lab/guides/process_data_spec.md` 派生生成，用于验收本项目的 5 份指南是否覆盖关键结构与数据锚点约束。

## 0. 使用说明

- 本Checklist不引入新节点/新锚点；每条检查项都应能回指Spec中的具体条目。
- 检查项必须落在正确粒度：EntityType/Entity/Tool/DAG/匹配规则；不得把字段/属性当实体，不得把设备/字段当Tool。

---

## 1. 全局约束（All Guides）

${GLOBAL_CHECKS}

---

## 2. 实体抽取指南（Entity Extraction Guide）

${ENTITY_EXTRACTION_CHECKS}

---

## 3. 实体状态合并指南（Entity State Merge Guide）

${ENTITY_STATE_MERGE_CHECKS}

---

## 4. Tool抽取指南（Tool Extraction Guide）

${TOOL_EXTRACTION_CHECKS}

---

## 5. Tool输入输出匹配指南（Tool IO Matching Guide）

${TOOL_IO_MATCHING_CHECKS}

---

## 6. DAG组建指南（DAG Generation Guide）

${DAG_GENERATION_CHECKS}

---

## 7. 防简化硬门槛（Anti-Over-Summarization Gates）

> 用于阻断“总结版流程/少量大节点”。

${ANTI_SUMMARIZATION_GATES}
