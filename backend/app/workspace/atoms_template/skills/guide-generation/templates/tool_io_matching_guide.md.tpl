# ${PROJECT_NAME}Tool输入输出实体匹配指南

## 文档说明

本文档定义了${PROJECT_NAME}中所有Tool的输入输出实体匹配规则，用于指导生成精确的实体匹配脚本，避免产生笛卡尔积式的冗余匹配。

---

## 核心匹配原则

### 1. 业务键分组原则

**核心业务键**：`${PRIMARY_BUSINESS_KEY}`

所有执行类Tool必须以核心业务键为分组键，同一业务键的数据必须在同一组内处理，避免跨组混配。

### 2. 层级/设备区分原则

**设备区分键**：`${DEVICE_KEY}`

当存在并行处理路径时，必须通过设备标识字段区分不同子产线/设备的数据。

${DEVICE_SEPARATION_RULES}

### 3. 阶段区分原则

**阶段标识键**：`${STAGE_KEY}`

同一实体在不同阶段产生的数据需要区分，配置输入输出时需要将对应阶段的实体与同阶段的Tool建立关联。

${STAGE_DETERMINATION_RULES}

### 4. 共享数据关联原则

共享静态数据（如标准、规则等）按业务键筛选后关联到每个业务实体。

${SHARED_DATA_ASSOCIATION_RULES}

### 5. 最新状态优先原则

当同一实体存在多个状态版本时，必须选择 `state_index` 最大的实体状态作为匹配结果。

---

## 决策/循环判断信号最小化规范（必须）

> 目的：对循环/分支/判定类Tool，给出**可执行、可由数据字段机械推导**的最小信号定义，供 DAG 条件边引用。
>
> **硬约束**：
> - 本指南中不得出现 `Unknown / TODO` 清单或“待确认”占位内容
> - 若某个条件无法由数据推导出有限枚举信号，必须停止输出本指南（阻断），而不是写 TODO

${DECISION_SIGNAL_SPECS}

---

## 匹配约束

- **禁止笛卡尔积**：不得生成所有可能的输入输出组合
- **精确匹配**：只有当实体间存在明确的业务关联时才生成配对
- **数量限制**：每个Tool的配对数量应 ≤ 业务实例数量 × ${MAX_PAIR_FACTOR}

---

## 辅助函数定义

> 以下辅助函数必须在匹配脚本中定义

${HELPER_FUNCTIONS}

---

## Tool匹配规则详述

${TOOL_MATCHING_RULES}

---

## 通用匹配脚本模板

```python
def match_input_output_entities(input_entities, output_entities):
    """
    Tool输入输出实体匹配函数
    
    Args:
        input_entities: 输入实体列表
        output_entities: 输出实体列表
    
    Returns:
        entity_pairs: 配对列表
    """
    
    # ============================================================
    # 辅助函数定义
    # ============================================================
    
${HELPER_FUNCTIONS_CODE}
    
    # ============================================================
    # 预处理 - 提取属性并分组
    # ============================================================
    
    # 按业务键分组输入实体
    inputs_by_key = {}
    for e in input_entities:
        attrs = e.get("attribute_values", {})
        key = find_value_in_dict(attrs, "${PRIMARY_BUSINESS_KEY}")
        if key:
            inputs_by_key.setdefault(key, []).append(e)
    
    # 按业务键分组输出实体
    outputs_by_key = {}
    for e in output_entities:
        attrs = e.get("attribute_values", {})
        key = find_value_in_dict(attrs, "${PRIMARY_BUSINESS_KEY}")
        if key:
            outputs_by_key.setdefault(key, []).append(e)
    
    # ============================================================
    # 匹配逻辑
    # ============================================================
    
    entity_pairs = []
    
    for key in inputs_by_key.keys():
        if key not in outputs_by_key:
            continue
        
        matched_inputs = inputs_by_key[key]
        matched_outputs = outputs_by_key[key]
        
        # 应用最新状态选取
        matched_inputs = select_latest_states(matched_inputs)
        matched_outputs = select_latest_states(matched_outputs)
        
        entity_pairs.append({
            "input_entity_state": [f"{e['id']}::{e['state_index']}" for e in matched_inputs],
            "output_entity_state": [f"{e['id']}::{e['state_index']}" for e in matched_outputs],
            "match_keys": {"${PRIMARY_BUSINESS_KEY}": key}
        })
    
    return entity_pairs
```

---

## 性能优化规范

### 1. 预分组原则（必须）

在遍历之前，先将所有实体按匹配键分组，然后使用 O(1) 的字典查找。

### 2. 预提取属性原则（推荐）

在预处理阶段一次性提取所有需要的属性并缓存，避免后续重复递归搜索。

### 3. 尽早continue原则（必须）

在循环中发现数据缺失时立即跳过，避免无效计算。

### 4. 禁止使用正则表达式模块

执行环境中没有预导入 `re` 模块，使用字符串方法替代正则表达式。

---

## 注意事项

1. **必须使用find_value_in_dict**：属性可能嵌套在子结构中，禁止直接使用 `.get()` 访问
2. **业务键分组**：以遍历业务实体为核心，通过业务键关联其他实体
3. **设备号筛选**：对于需要区分子产线的Tool，添加设备号筛选
4. **最新状态选取**：在生成配对前，必须对匹配结果调用 `select_latest_states()` 去重
