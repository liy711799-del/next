# Tool输入输出匹配通用领域规范

## 所需领域知识章节

本规范需要配合以下领域知识章节使用：
- 二、产线与设备结构
- 四、关键业务对象
- 五、数据文件与业务映射
- 六、关键字段语义
- 七、特殊业务逻辑
- 十、数据关联规则

---

## 文档说明

本文档定义了Tool输入输出实体匹配的通用方法论及Tool之间实体流转的匹配逻辑。Tool的输入输出匹配是确保数据流正确流转、避免产生笛卡尔积式冗余匹配的关键。

---

## 一、核心匹配原则

### 1.1 业务键分组原则

**定义**：以核心业务键为分组键，同一业务键的数据必须在同一组内处理。

**要求**：
- 识别业务流程中的核心标识键（如订单号、批次号、工单号等）
- 同一业务键的数据不得跨组混配
- 分组键应在业务上稳定、可重复

**示例**：
- 生产流程：以批次号或工单号为分组键
- 订单流程：以订单号为分组键
- 物流流程：以运单号为分组键

### 1.2 层级/设备区分原则

**定义**：使用层级标识或设备标识区分不同处理路径的数据。

**要求**：
- 当存在并行处理路径时，必须通过标识字段区分
- 不同路径的数据不得混配
- 设备对应关系需要明确定义

**示例**：
- 多产线场景：通过产线号区分
- 多设备场景：通过设备号区分
- 多工序场景：通过工序类型区分

### 1.3 工序/阶段区分原则

**定义**：使用工序类型或阶段标识区分不同阶段的数据。

**要求**：
- 同一实体在不同阶段产生的数据需要区分
- 配置输入输出时需要将对应阶段的实体与同阶段的Tool建立关联
- 不能跨阶段错位匹配

### 1.4 共享数据关联原则

**定义**：共享静态数据（如标准、规则、配置等）按业务键筛选后关联到每个业务实体。

**要求**：
- 不应将全部共享数据与每个实体配对（避免笛卡尔积）
- 应根据业务关联键筛选出相关的共享数据子集
- 筛选后的共享数据需要复制到每个业务实体的数据组中

**示例**：
- 成分标准按产品型号筛选
- 配料规则按配方号筛选
- 权限配置按角色筛选

### 1.5 时序逻辑原则

**定义**：按时间字段或状态序号进行排序，保证匹配符合业务顺序。

**要求**：
- 遵循业务流程的时间顺序进行匹配
- 有时间依赖关系的数据需要按时间戳排序
- 循环或迭代场景需要追踪迭代次数

---

## 二、匹配约束

### 2.1 禁止笛卡尔积

**定义**：不得生成所有可能的输入输出组合。

**要求**：
- 只有当实体间存在明确的业务关联时才生成配对
- 每个配对必须基于业务逻辑而非简单的组合枚举

**检查方法**：
- 配对数量应≤业务实例数量×合理系数
- 如果配对数量远超预期，说明可能产生了笛卡尔积

### 2.2 精确匹配

**定义**：只有当实体间存在明确的业务关联时才生成配对。

**业务关联类型**：
- 相同业务键（如相同订单号、批次号）
- 父子关系（如订单与订单明细）
- 关联关系（如产品与产品规格）
- 时序关系（如前序操作与后续操作）

### 2.3 数量限制

**定义**：每个Tool的配对数量应有合理的上限。

**参考值**：
- 一对一匹配：配对数量 ≈ 业务实例数量
- 一对多匹配：配对数量 ≤ 业务实例数量 × 平均关联数
- 通常安全阈值：配对数量 ≤ 业务实例数量 × 10

---

## 三、Tool类型与匹配策略

### 3.1 信息读入型Tool

**特征**：
- 将多个数据源的信息合并为一个实体
- 输入和输出描述的是**同一个业务实例**
- 没有复杂的转换逻辑

**匹配策略**：
- 按业务键严格一对一匹配
- 每组输入数量等于数据源数量
- 每组输出通常为1个实体

**常见错误**：
- 将所有源实体作为一组输入 → 错误！每个业务实例应该单独成组
- 生成笛卡尔积 → 错误！必须按业务键严格匹配

### 3.2 标准查询型Tool

**特征**：
- 根据业务实体的特征查询对应的标准/规则
- 输入不是"所有标准"，而是**当前业务实体需要的标准子集**

**匹配策略**：
- 按业务键分组
- 按关联键筛选对应的标准
- 每组输入数量 = 1个业务实体 + N个筛选后的标准实体

**常见错误**：
- 将所有标准实体作为每组的输入 → 错误！每组只需要关联的标准
- 生成过大的输入列表 → 错误！每组输入应有合理上限

### 3.3 计算处理型Tool

**特征**：
- 接收多个输入，进行计算或决策
- 可能是核心业务节点
- 输入来自多个上游Tool

**匹配策略**：
- 按业务键分组
- 聚合同一业务实例的所有相关输入
- 共享数据（如标准）需要复制到每组

**匹配逻辑**：
1. 获取业务实例特定数据
2. 获取共享数据（通过关联键筛选）
3. 组合为一组输入

### 3.4 检测/验证型Tool

**特征**：
- 对业务实体进行检测或验证
- 可能需要与标准进行比对
- 可能产生多轮检测结果

**匹配策略**：
- 按业务键分组
- 按阶段/工序筛选检测数据
- 按时序排序（区分不同轮次）

**时序匹配逻辑**：
- 首次检测：取最早的检测记录
- 后续检测：取特定时间点之后的检测记录
- 最终检测：取最晚的检测记录

### 3.5 决策/循环判断型Tool

**特征**：
- 根据当前状态决定下一步动作
- 可能是继续循环或流转到下一阶段

**匹配策略**：
- 按业务键分组
- 获取最新状态数据
- 统计循环次数（系统维护）

**输出结构**：
- 决策结果实体
- 包含动作类型（如继续/完成/转移）和原因

### 3.6 产出型Tool

**特征**：
- 流程的终点节点
- 根据条件分流（如合格/不合格）

**匹配策略**：
- 按业务键分组
- 按质量/状态标志筛选

---

## 四、通用匹配脚本模板

### 4.1 基础模板结构

```python
def match_input_output_entities(input_entities, output_entities):
    """
    Tool输入输出实体匹配函数
    
    Args:
        input_entities: 输入实体列表 [{"id": "entity_id", "attribute_values": {...}}, ...]
        output_entities: 输出实体列表 [{"id": "entity_id", "attribute_values": {...}}, ...]
    
    Returns:
        entity_pairs: 配对列表 [{"input_entity_id": [...], "output_entity_id": [...], "match_keys": {...}}, ...]
    """
    entity_pairs = []
    
    # ===== 配置区（根据业务场景修改）=====
    BUSINESS_KEY = "BUSINESS_ID"  # 核心业务键
    # =====================================
    
    # 按业务键分组（核心分组原则）
    input_by_key = {}
    for entity in input_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            if key_value not in input_by_key:
                input_by_key[key_value] = []
            input_by_key[key_value].append(entity)
    
    output_by_key = {}
    for entity in output_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            if key_value not in output_by_key:
                output_by_key[key_value] = []
            output_by_key[key_value].append(entity)
    
    # 按业务键匹配（避免笛卡尔积）
    for key_value in input_by_key.keys():
        if key_value in output_by_key:
            # 同一业务实例内的匹配逻辑
            input_ids = [e["id"] for e in input_by_key[key_value]]
            output_ids = [e["id"] for e in output_by_key[key_value]]
            
            entity_pairs.append({
                "input_entity_id": input_ids,
                "output_entity_id": output_ids,
                "match_keys": {
                    BUSINESS_KEY: key_value
                }
            })
    
    return entity_pairs
```

### 4.2 带层级/设备筛选的模板

```python
def match_with_device_filter(input_entities, output_entities):
    """
    带设备/层级筛选的匹配函数
    """
    entity_pairs = []
    
    # ===== 配置区 =====
    BUSINESS_KEY = "BUSINESS_ID"
    DEVICE_KEY = "DEVICE_NO"
    # ==================
    
    # 按业务键+设备键分组
    input_by_key = {}
    for entity in input_entities:
        attrs = entity["attribute_values"]
        business_key = attrs.get(BUSINESS_KEY)
        device_key = attrs.get(DEVICE_KEY)
        if business_key and device_key:
            composite_key = (business_key, device_key)
            if composite_key not in input_by_key:
                input_by_key[composite_key] = []
            input_by_key[composite_key].append(entity)
    
    output_by_key = {}
    for entity in output_entities:
        attrs = entity["attribute_values"]
        business_key = attrs.get(BUSINESS_KEY)
        device_key = attrs.get(DEVICE_KEY)
        if business_key and device_key:
            composite_key = (business_key, device_key)
            if composite_key not in output_by_key:
                output_by_key[composite_key] = []
            output_by_key[composite_key].append(entity)
    
    # 按复合键匹配
    for composite_key in input_by_key.keys():
        if composite_key in output_by_key:
            business_key, device_key = composite_key
            input_ids = [e["id"] for e in input_by_key[composite_key]]
            output_ids = [e["id"] for e in output_by_key[composite_key]]
            
            entity_pairs.append({
                "input_entity_id": input_ids,
                "output_entity_id": output_ids,
                "match_keys": {
                    BUSINESS_KEY: business_key,
                    DEVICE_KEY: device_key
                }
            })
    
    return entity_pairs
```

### 4.3 带共享数据关联的模板

```python
def match_with_shared_data(business_entities, shared_entities, output_entities):
    """
    带共享数据关联的匹配函数
    """
    entity_pairs = []
    
    # ===== 配置区 =====
    BUSINESS_KEY = "BUSINESS_ID"
    RELATION_KEY = "TYPE_CODE"  # 关联键（业务实体中的字段）
    SHARED_KEY = "STANDARD_NO"  # 共享数据的标识键
    # ==================
    
    # 按业务键分组业务实体
    business_by_key = {}
    for entity in business_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            business_by_key[key_value] = entity
    
    # 按标识键索引共享数据
    shared_by_key = {}
    for entity in shared_entities:
        key_value = entity["attribute_values"].get(SHARED_KEY)
        if key_value:
            if key_value not in shared_by_key:
                shared_by_key[key_value] = []
            shared_by_key[key_value].append(entity)
    
    # 按业务键分组输出实体
    output_by_key = {}
    for entity in output_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            if key_value not in output_by_key:
                output_by_key[key_value] = []
            output_by_key[key_value].append(entity)
    
    # 为每个业务实体关联对应的共享数据
    for business_key, business_entity in business_by_key.items():
        relation_value = business_entity["attribute_values"].get(RELATION_KEY)
        
        # 筛选关联的共享数据
        matching_shared = []
        for shared_key, shared_list in shared_by_key.items():
            if relation_value and relation_value in shared_key:
                matching_shared.extend(shared_list)
        
        if business_key in output_by_key:
            input_ids = [business_entity["id"]] + [s["id"] for s in matching_shared]
            output_ids = [e["id"] for e in output_by_key[business_key]]
            
            entity_pairs.append({
                "input_entity_id": input_ids,
                "output_entity_id": output_ids,
                "match_keys": {
                    BUSINESS_KEY: business_key,
                    RELATION_KEY: relation_value
                }
            })
    
    return entity_pairs
```

### 4.4 带时序筛选的模板

```python
def match_with_time_filter(input_entities, test_entities, output_entities):
    """
    带时序筛选的匹配函数
    """
    entity_pairs = []
    
    # ===== 配置区 =====
    BUSINESS_KEY = "BUSINESS_ID"
    STAGE_KEY = "STAGE_TYPE"  # 阶段/工序标识
    TIME_KEY = "RECORD_TIME"  # 时间字段
    TARGET_STAGE = "PROCESS_A"  # 目标阶段
    # ==================
    
    # 按业务键分组输入实体
    input_by_key = {}
    for entity in input_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            input_by_key[key_value] = entity
    
    # 按业务键+阶段分组检测实体，并排序
    test_by_key = {}
    for entity in test_entities:
        attrs = entity["attribute_values"]
        business_key = attrs.get(BUSINESS_KEY)
        stage = attrs.get(STAGE_KEY)
        
        if business_key and stage == TARGET_STAGE:
            if business_key not in test_by_key:
                test_by_key[business_key] = []
            test_by_key[business_key].append(entity)
    
    # 按时间排序
    for business_key in test_by_key:
        test_by_key[business_key].sort(
            key=lambda e: e["attribute_values"].get(TIME_KEY, "")
        )
    
    # 按业务键分组输出实体
    output_by_key = {}
    for entity in output_entities:
        key_value = entity["attribute_values"].get(BUSINESS_KEY)
        if key_value:
            if key_value not in output_by_key:
                output_by_key[key_value] = []
            output_by_key[key_value].append(entity)
    
    # 匹配：取第一条/最后一条检测记录
    for business_key, input_entity in input_by_key.items():
        if business_key in test_by_key and business_key in output_by_key:
            # 取第一条（最早的）检测记录
            first_test = test_by_key[business_key][0]
            # 或取最后一条（最晚的）：test_by_key[business_key][-1]
            
            entity_pairs.append({
                "input_entity_id": [input_entity["id"], first_test["id"]],
                "output_entity_id": [e["id"] for e in output_by_key[business_key]],
                "match_keys": {
                    BUSINESS_KEY: business_key,
                    STAGE_KEY: TARGET_STAGE
                }
            })
    
    return entity_pairs
```

---

## 五、关键注意事项

### 5.1 必须按业务键分组

这是避免笛卡尔积的核心策略。任何匹配逻辑都应该首先按业务键分组。

### 5.2 检查空值

在访问 `attribute_values` 前必须检查是否存在，避免空指针异常。

### 5.3 层级/设备筛选

对于需要区分不同处理路径的Tool，必须添加设备号或层级标识的筛选条件。

### 5.4 时序逻辑

对于有时间依赖的Tool，使用时间字段排序，区分不同轮次或阶段的数据。

### 5.5 共享数据筛选

共享数据（如标准、规则）需要按关联键筛选后复制到每个业务实体组，不能将全部共享数据与每个实体配对。

### 5.6 数量限制检查

每个Tool的配对数量应有合理上限。如果生成的配对数量异常大，需要检查匹配逻辑是否正确。

---

## 六、常见错误模式

### 6.1 笛卡尔积错误

```python
# ❌ 错误：生成所有输入×所有输出的组合
for input_e in input_entities:
    for output_e in output_entities:
        pairs.append({"input": input_e.id, "output": output_e.id})

# ✅ 正确：按业务键分组后匹配
for key in input_by_key:
    if key in output_by_key:
        pairs.append({
            "input": [e.id for e in input_by_key[key]],
            "output": [e.id for e in output_by_key[key]]
        })
```

### 6.2 共享数据未筛选

```python
# ❌ 错误：将所有标准作为每组的输入
for business_key in business_entities:
    pairs.append({
        "input": [business_entity.id] + [s.id for s in ALL_standards],  # 所有标准
        "output": [...]
    })

# ✅ 正确：按关联键筛选后关联
for business_key in business_entities:
    relation_key = business_entity.relation_key
    matching_standards = [s for s in standards if relation_key in s.key]
    pairs.append({
        "input": [business_entity.id] + [s.id for s in matching_standards],  # 筛选后的标准
        "output": [...]
    })
```

### 6.3 跨层级混配

```python
# ❌ 错误：不区分设备，混配不同设备的数据
for key in all_keys:
    pairs.append(...)  # M1和M2的数据混在一起

# ✅ 正确：按设备分组后分别匹配
for (business_key, device_key) in composite_keys:
    # M1和M2分别处理
    pairs.append({
        "match_keys": {"business_key": business_key, "device_key": device_key}
    })
```
