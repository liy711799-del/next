# ${PROJECT_NAME}实体状态合并指南

## 文档说明

本文档定义了${PROJECT_NAME}中各类实体的状态合并规则。在数据抽取阶段，每一行数据会被抽取为一个独立的实体实例，但实际上很多行数据描述的是**同一实体的不同状态**或**同一实体的不同组成部分**。本规则用于指导将这些"伪实体"合并为真正的实体。

### 核心概念

- **实体标识键（Entity Key）**：用于唯一标识一个实体的字段组合，相同标识键的记录应合并为同一实体
- **状态标识键（State Key）**：用于区分同一实体的不同状态的字段
- **状态（State）**：实体在某一时刻的属性快照，合并后每条原始记录或每组记录变为实体的一个状态
- **时间戳字段（Timestamp Field）**：用于更新合并后实体每个 state 的 `timestamp` 字段

---

## 合并策略概览

| 合并策略 | 适用场景 | 特征 | 合并后状态数 |
| :------- | :------- | :--- | :----------- |
| **单级合并** | 状态变更类实体 | 每条记录完整描述一个状态 | 多个 |
| **列表合并** | 静态配置类数据 | 多条记录组成一个完整实体 | 1个 |
| **两级合并** | 嵌套状态类数据 | 每个状态由多条记录组成 | 多个 |

---

## 列表合并实体（无状态改变）

> ⚠️ **关键理解**：以下实体是**静态参考数据**，不会随时间发生状态变化。每个标识键下有多条记录，应合并为一个 `item_list` 作为**唯一 state** 的一个属性值。

${LIST_MERGE_ENTITIES}

---

## 单级合并实体（状态变更）

> 这类实体会随时间产生状态变化，每条原始记录成为合并后实体的一个独立 state。

${SINGLE_LEVEL_MERGE_ENTITIES}

---

## 两级合并实体（嵌套状态）

> ⚠️ **重要**：这类实体的每个状态由多条记录组成。第一级按状态标识合并为 `item_list`，第二级按实体标识合并为多个 state。

${TWO_LEVEL_MERGE_ENTITIES}

---

## 合并实现指南

### 代码模板

> **说明**：以下代码模板可直接使用。输入的 `entities` 是已抽取的实体列表，每个实体包含 `id`、`name`、`entity_type_id`、`states` 等字段。

#### 单级合并模板

```python
def merge_entities_single_level(entities):
    """
    单级合并：按实体标识键分组，每条原始记录成为合并后实体的一个state
    
    适用场景：${SINGLE_LEVEL_USE_CASES}
    """
    from collections import defaultdict
    
    # ===== 配置区（根据实体类型修改）=====
    ENTITY_KEY_FIELDS = ${ENTITY_KEY_FIELDS}  # 实体标识键
    TIMESTAMP_FIELD = "${TIMESTAMP_FIELD}"     # 时间戳字段
    # =====================================
    
    groups = defaultdict(list)
    for e in entities:
        if not e.get("states"):
            continue
        attr = e["states"][0].get("attribute_values", {})
        if len(ENTITY_KEY_FIELDS) == 1:
            key = attr.get(ENTITY_KEY_FIELDS[0], "")
        else:
            key = tuple(attr.get(f, "") for f in ENTITY_KEY_FIELDS)
        if not key or (isinstance(key, tuple) and not all(key)):
            continue
        groups[key].append(e)
    
    result = []
    for key, group in groups.items():
        def get_ts(e):
            return e["states"][0].get("attribute_values", {}).get(TIMESTAMP_FIELD, "") or ""
        group.sort(key=get_ts)
        
        first = group[0]
        merged = {
            "id": first["id"],
            "name": first.get("name", ""),
            "entity_type_id": first.get("entity_type_id", ""),
            "emcp_type": "entity",
            "tags": first.get("tags", []),
            "states": []
        }
        for e in group:
            merged["states"].extend(e.get("states", []))
        result.append(merged)
    
    return result
```

#### 列表合并模板

```python
def merge_entities_list(entities):
    """
    列表合并（无状态改变）：按实体标识键分组，所有记录合并为一个item_list
    
    适用场景：${LIST_MERGE_USE_CASES}
    """
    from collections import defaultdict
    
    # ===== 配置区（根据实体类型修改）=====
    ENTITY_KEY_FIELD = "${LIST_ENTITY_KEY_FIELD}"
    TIMESTAMP_FIELD = "${LIST_TIMESTAMP_FIELD}"
    # =====================================
    
    groups = defaultdict(list)
    for e in entities:
        if not e.get("states"):
            continue
        attr = e["states"][0].get("attribute_values", {})
        key = attr.get(ENTITY_KEY_FIELD, "")
        if not key:
            continue
        groups[key].append(e)
    
    result = []
    for key, group in groups.items():
        items = []
        timestamps = []
        for e in group:
            state = e["states"][0]
            items.append(state.get("attribute_values", {}))
            ts = state.get("timestamp", "") or state.get("attribute_values", {}).get(TIMESTAMP_FIELD, "")
            if ts:
                timestamps.append(ts)
        
        first = group[0]
        merged = {
            "id": first["id"],
            "name": first.get("name", ""),
            "entity_type_id": first.get("entity_type_id", ""),
            "emcp_type": "entity",
            "tags": first.get("tags", []),
            "states": [
                {
                    "timestamp": max(timestamps) if timestamps else "",
                    "tool_ids": [],
                    "attribute_values": {
                        ENTITY_KEY_FIELD: key,
                        "item_list": items
                    }
                }
            ]
        }
        result.append(merged)
    
    return result
```

---

## 合并后实体结构示例（必须遵守）

**⚠️ 关键约束**：合并后的实体必须严格遵守标准实体结构定义，每个 state 必须包含：

- `timestamp`：状态变更时间
- `tool_ids`：工具ID列表（可为空列表 `[]`）
- `attribute_values`：实体在此时刻的具体属性值（所有业务属性都放在这里）

### 正确示例

```json
{
  "id": "entity_001",
  "name": "实体名称",
  "entity_type_id": "entity_type_001",
  "emcp_type": "entity",
  "tags": [],
  "states": [
    {
      "timestamp": "2023-01-01T10:00:00",
      "tool_ids": [],
      "attribute_values": {
        "field1": "value1",
        "field2": 100
      }
    }
  ]
}
```

### 错误示例

```json
// ❌ 错误：业务属性直接放在 state 下
{
  "states": [
    {
      "timestamp": "2023-01-01T10:00:00",
      "field1": "value1"  // 应该放在 attribute_values 内
    }
  ]
}
```

---

## 注意事项

1. **时间戳处理**：合并后实体的 `states` 列表应按时间戳或状态标识键升序排列
2. **空值处理**：如果实体标识键字段为空，该记录应跳过，不参与合并
3. **State结构完整性**：每个 state 必须包含 `timestamp`、`tool_ids`、`attribute_values` 三个字段
