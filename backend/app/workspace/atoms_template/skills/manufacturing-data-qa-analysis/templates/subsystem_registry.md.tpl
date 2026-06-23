# 子系统登记表 (Subsystem Registry)

> 目的：把“一个大系统如何拆分为多个子系统（按进料/负荷）”与“能耗介质等级的消费者覆盖检查”固化为可审计口径。
> 本文件一旦确认，将作为后续 `workflow04`（单耗/年化/波动）的唯一边界与口径约束。

## 0. 基本信息

- **系统/工艺段名称**：${SYSTEM_NAME}
- **登记日期**：${DATE}
- **负责人**：${OWNER}
- **稳态数据输入**：`products/extracted/steady_state_table.csv`
- **口径来源**：`products/extracted/unit_inventory.md`、`products/extracted/tag_map.csv`、`products/extracted/entity_map_enriched.json`

---

## 1. 成本介质口径（Primary Cost Driver Spec，必填）

- **介质类型**：${ENERGY_MEDIUM}（steam / power / fuel_gas / raw_material / ...）
- **介质等级/规格**：${ENERGY_GRADE}（例如 steam@1.0MPa / steam@LP / power@kW）
- **消耗量 Q 定义**：${Q_DEFINITION}（单点/多点求和/换算规则）
- **单位**：${Q_UNIT}
- **净值规则**：${NET_RULES}（是否扣除回流/旁路/内循环等）

---

## 2. 子系统列表（按进料/负荷拆分，必填）

| subsystem_id | subsystem_name | feed/load tags（负荷口径） | unit/tower 清单（边界内） | 备注 |
|-------------|----------------|----------------------------|---------------------------|------|
| S1 | ${SUBSYSTEM_1_NAME} | ${SUBSYSTEM_1_LOAD_TAGS} | ${SUBSYSTEM_1_UNITS} | ${SUBSYSTEM_1_NOTE} |
| S2 | ${SUBSYSTEM_2_NAME} | ${SUBSYSTEM_2_LOAD_TAGS} | ${SUBSYSTEM_2_UNITS} | ${SUBSYSTEM_2_NOTE} |

> **拆分依据（必填）**：说明为何需要拆分，并写出判定证据。建议至少覆盖以下通用原则：
> - **进料位置原则（强烈建议默认采用）**：若不同进料进入不同的“直接接收装置/进料位置”（例如分别进入不同塔/不同预处理单元），则应拆分为不同子系统（每股进料对应一个子系统），避免把不同入口的系统硬合并造成口径错误。
>   - 证据优先来自上游工艺 skill 输出的“进料去向映射表”（Feed → DirectReceivingUnit）与 `products/extracted/entity_map_enriched.json` 的边界进料边（Boundary_Feed_* → Unit）。
> - **互斥/分模式原则**：若多股进料在稳态数据中明显互斥（A 开时 B 基本为 0），应拆分为不同 mode/subsystem。
> - **合并的例外条件**：只有在能证明进料在上游很快汇合并共享同一套主要能耗介质/主要塔器链路时，才允许合并，并必须说明为何不会导致口径缺股或重复计入。
${SPLIT_RATIONALE}

---

## 3. 子系统负荷与系统总计规则（必填）

### 3.1 子系统负荷定义

对每个子系统写清楚：
- **L_s(t) 公式**：${LOAD_FORMULA}
- **多股进料合并规则**：sum / mode / other
- **互斥/并行判断**：${MUTUAL_EXCLUSION_RULE}

### 3.2 系统总计规则

- **L_total(t)**：${L_TOTAL_RULE}
- **Q_total(t)**：${Q_TOTAL_RULE}
- **共享项分摊/不分摊**：${ALLOCATION_RULES}（若无法分摊，必须标注风险）

---

## 4. 介质等级“消费者覆盖完整性检查”（必填）

> 目标：确保所有“使用该介质等级”的装置都纳入 Q 统计，避免漏项（例如某些塔使用 1.0MPa 蒸汽但未计入总蒸汽）。

### 4.1 expected_consumers（理论应计入）

来源：`products/extracted/unit_inventory.md` 的 `energy_interfaces` 与/或 `products/extracted/entity_map_enriched.json` 的 energy edges。
| unit/tower | energy_interface | medium@grade | 证据位置 |
|-----------|------------------|--------------|----------|
| ${UNIT_1} | ${IFACE_1} | ${GRADE_1} | ${EVID_1} |

### 4.2 metered_consumers（实际已计量并纳入 Q）

来源：`products/extracted/tag_map.csv`（能耗边/节点对应 tag）。
| unit/tower | q_tag(s) | unit | 来源/置信度 |
|-----------|----------|------|-------------|
| ${UNIT_1} | ${TAG_1} | ${UNIT} | ${SRC} |

### 4.3 缺口与处理

| unit/tower | 缺口类型 | 影响 | 处理建议 |
|-----------|----------|------|----------|
| ${UNIT_X} | Unmetered / TagMissingInMotherTable / ProcessNotConfirmed | ${IMPACT} | ${ACTION} |

> **结论（必填）**：覆盖是否完整？若不完整，是否允许继续计算（需在 `products/extracted/consumption_summary.md` 与后续 ROI 中标注风险）？
${COVERAGE_CONCLUSION}

---

## 5. 按子系统的能耗计入规则（必填）

对每个子系统说明：
- 纳入哪些 unit/tower 的能耗（与覆盖检查一致）
- 若有共享蒸汽表/共用工程：如何分摊到子系统（或不分摊）

---

## 6. 确认记录（闸门）

- **确认日期**：${CONFIRM_DATE}
- **确认人**：${CONFIRMER}
- **结论**：[ ] 通过 / [ ] 需修改
- **变更记录**：${CHANGELOG}

