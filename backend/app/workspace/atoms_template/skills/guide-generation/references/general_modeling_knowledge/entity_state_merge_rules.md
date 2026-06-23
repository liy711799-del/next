# 实体状态合并通用规范

## 所需领域知识章节

本规范需要配合以下领域知识章节使用：
- 四、关键业务对象
- 五、数据文件与业务映射
- 六、关键字段语义
- 七、特殊业务逻辑

---

## 文档说明

本文档定义了实体状态合并的通用方法论。在数据抽取阶段，每一行数据通常被抽取为一个独立的实体实例，但实际上很多行数据描述的是**同一实体的不同状态**或**同一实体的不同组成部分**。本规范用于指导将这些"伪实体"合并为真正的实体。

### 核心问题

一个实体的各个组成部分可能分散在多个数据记录中，我们需要把这些分散的记录合并成一个完整的实体。模型需要依照本规范来确定每种实体的具体聚合方式：有些是聚合成不同实体的不同状态，有些是聚合成同一实体的同一状态。

---

## 一、核心概念

  ### 1.1 实体标识键（Entity Key）

  用于唯一标识一个实体的字段或字段组合。相同标识键的记录应合并为同一实体。

  **特征**：

  - 在业务上稳定、可重复
  - 不随时间变化
  - 可以是单字段或多字段组合

  **示例**：
  
  - 单字段标识键：订单号、产品编号、标准号
  - 多字段标识键：设备号+日期、批次号+物料编码
  
  ### 1.2 状态标识键（State Key）
  
  用于区分同一实体的不同状态的字段。相同实体标识键、不同状态标识键的记录应合并为同一实体的不同状态。
  
  **特征**：
  
  - 标识实体在不同时间点或不同阶段的快照
  - 通常与时间或序号相关
  
  **示例**：

  - 试样号、检测轮次、操作序号
  - 版本号、修订号
  
  ### 1.3 状态（State）
  
  实体在某一时刻的属性快照。合并后，每条原始记录或每组相关记录变为实体的一个状态。
  
  **状态结构要求**：
  每个 state 必须包含以下三个字段：

  - `timestamp`：状态变更时间
  - `tool_ids`：工具ID列表（可为空列表 `[]`）
  - `attribute_values`：实体在此时刻的具体属性值（所有业务属性都放在这里）

  ### 1.4 时间戳字段（Timestamp Field）
  
  用于更新合并后实体每个 state 的 `timestamp` 字段的原始数据字段。
  
  **选择原则**：
  
  - 若同时存在"开始/结束"类时间字段：优先使用结束/完成时间
  - 若同时存在"创建/修改"类时间字段：优先使用修改时间
  - 若无合适时间字段：timestamp 留空
  
  ---
  
  ## 二、三种合并策略
  
  ### 2.1 单级合并（状态合并）
  
  **适用场景**：同一实体在不同时间点有不同的状态记录，每条记录完整描述一个状态。

  **合并逻辑**：
  
  1. 按实体标识键分组
  2. 同一组内的每条原始记录成为合并后实体的一个独立 state
  3. 按时间戳排序
  
  **典型模式**：
  
  - 订单状态变更：待处理 → 处理中 → 已完成
  - 设备状态记录：运行 → 停机 → 维护 → 运行
  - 库存变动：入库 → 出库 → 盘点

  **合并前**（3条独立记录）：
  
  ```
  记录1: {ORDER_ID: "A001", STATUS: "待处理", TIME: "10:00"}
  记录2: {ORDER_ID: "A001", STATUS: "处理中", TIME: "11:00"}
  记录3: {ORDER_ID: "A001", STATUS: "已完成", TIME: "12:00"}
  ```
  
  **合并后**（1个实体，3个状态）：
  
  ```json
  {
    "id": "order_A001",
    "states": [
      {"timestamp": "10:00", "tool_ids": [], "attribute_values": {"ORDER_ID": "A001", "STATUS": "待处理"}},
      {"timestamp": "11:00", "tool_ids": [], "attribute_values": {"ORDER_ID": "A001", "STATUS": "处理中"}},
      {"timestamp": "12:00", "tool_ids": [], "attribute_values": {"ORDER_ID": "A001", "STATUS": "已完成"}}
    ]
  }
  ```
  
  ---
  
  ### 2.2 列表合并（无状态改变）
  
  **适用场景**：静态配置类数据，本身不会随时间发生状态变化。一个实体由多条记录组成，这些记录描述的是同一实体的不同组成部分，而非不同时间的状态。
  
  **合并逻辑**：
  
  1. 按实体标识键分组
  2. 同一组内的所有记录合并为一个 `item_list`
  3. `item_list` 作为**唯一 state** 的一个属性值
  4. 合并后只有一个 state
  
  **典型模式**：
  
  - 产品规格表：一个产品包含多个参数（重量、尺寸、颜色等）
  - 标准定义：一个标准包含多个元素的阈值
  - 配方表：一个配方包含多种原料的配比
  - 权限配置：一个角色包含多项权限
  
  **合并前**（3条独立记录，描述同一标准的3个元素）：
  
  ```
  记录1: {STANDARD_NO: "S001", ELEMENT: "A", MIN: 0, MAX: 10}
  记录2: {STANDARD_NO: "S001", ELEMENT: "B", MIN: 5, MAX: 15}
  记录3: {STANDARD_NO: "S001", ELEMENT: "C", MIN: 2, MAX: 8}
  ```
  
  **合并后**（1个实体，1个状态，状态中包含元素列表）：
  
  ```json
  {
    "id": "standard_S001",
    "states": [
      {
        "timestamp": "",
        "tool_ids": [],
        "attribute_values": {
          "STANDARD_NO": "S001",
          "item_list": [
            {"ELEMENT": "A", "MIN": 0, "MAX": 10},
            {"ELEMENT": "B", "MIN": 5, "MAX": 15},
            {"ELEMENT": "C", "MIN": 2, "MAX": 8}
          ]
        }
      }
    ]
  }
  ```
  
  **与单级合并的关键区别**：
  
  - 单级合并：每条记录是实体的一个**时间状态**，记录间有时序关系
  - 列表合并：所有记录是实体的**组成部分**，记录间无时序关系，只有一个 state
  
  ---

  ### 2.3 两级合并（嵌套状态）
  
  **适用场景**：实体有多个状态变化记录，且每个状态本身由多条明细记录组成。需要先将明细合并为列表，再将列表作为状态合并到实体。
  
  **合并逻辑**：
  
  1. **第一级（明细合并）**：相同实体标识键 + 相同状态标识键的记录合并为一个 `item_list`，形成一个 state
  2. **第二级（状态合并）**：相同实体标识键 + 不同状态标识键的 state 合并为同一实体的不同 state
  
  **典型模式**：
  
  - 订单明细：每个订单有多次发货，每次发货包含多个商品
  - 操作记录：每次操作包含多个明细项，而一个实体经历多次操作
  - 检测结果：每次检测包含多个指标，而一个样品经历多次检测
  - 投料记录：每次投料包含多种原料，而一个批次经历多次投料
  
  **合并前**（6条记录，描述2次操作，每次操作3个明细）：
  
  ```
  记录1: {BATCH: "B001", OP_NO: "OP1", ITEM: "X", QTY: 10}
  记录2: {BATCH: "B001", OP_NO: "OP1", ITEM: "Y", QTY: 20}
  记录3: {BATCH: "B001", OP_NO: "OP1", ITEM: "Z", QTY: 30}
  记录4: {BATCH: "B001", OP_NO: "OP2", ITEM: "X", QTY: 15}
  记录5: {BATCH: "B001", OP_NO: "OP2", ITEM: "Y", QTY: 25}
  记录6: {BATCH: "B001", OP_NO: "OP2", ITEM: "Z", QTY: 35}
  ```
  
  **合并后**（1个实体，2个状态，每个状态包含明细列表）：
  
  ```json
  {
    "id": "batch_B001",
    "states": [
      {
        "timestamp": "...",
        "tool_ids": [],
        "attribute_values": {
          "OP_NO": "OP1",
          "item_list": [
            {"ITEM": "X", "QTY": 10},
            {"ITEM": "Y", "QTY": 20},
            {"ITEM": "Z", "QTY": 30}
          ]
        }
      },
      {
        "timestamp": "...",
        "tool_ids": [],
        "attribute_values": {
          "OP_NO": "OP2",
          "item_list": [
            {"ITEM": "X", "QTY": 15},
            {"ITEM": "Y", "QTY": 25},
            {"ITEM": "Z", "QTY": 35}
          ]
        }
      }
    ]
  }
  ```
  
  ---

  ### 2.4 策略选择决策树

  ```
  实体数据是否随时间变化？
  │
  ├── 否 → 【列表合并】
  │         所有记录合并为 item_list，只有1个 state
  │
  └── 是 → 每个状态是否由单条记录完整描述？
            │
            ├── 是 → 【单级合并】
            │         每条记录成为一个独立 state
            │
            └── 否 → 【两级合并】
                      先按状态标识合并为 item_list，
                      再按实体标识合并为多个 state
  ```
  
  ---
  
  ## 三、合并实现指南
  
  ### 3.1 单级合并代码模板
  
  ```python
  def merge_entities_single_level(entities):
      """
      单级合并：按实体标识键分组，每条原始记录成为合并后实体的一个state
      
      适用场景：状态变更类实体，如订单状态、设备状态、库存变动等
      """
      from collections import defaultdict
      
      # ===== 配置区（根据实体类型修改）=====
      ENTITY_KEY_FIELDS = ["ORDER_ID"]      # 实体标识键，可以是单字段或多字段
      TIMESTAMP_FIELD = "UPDATE_TIME"        # 时间戳字段
      # =====================================
      
      groups = defaultdict(list)
      for e in entities:
          if not e.get("states"):
              continue
          attr = e["states"][0].get("attribute_values", {})
          # 构建标识键（支持单字段和多字段）
          if len(ENTITY_KEY_FIELDS) == 1:
              key = attr.get(ENTITY_KEY_FIELDS[0], "")
          else:
              key = tuple(attr.get(f, "") for f in ENTITY_KEY_FIELDS)
          # 跳过空键
          if not key or (isinstance(key, tuple) and not all(key)):
              continue
          groups[key].append(e)
      
      result = []
      for key, group in groups.items():
          # 按时间戳排序
          def get_ts(e):
              return e["states"][0].get("attribute_values", {}).get(TIMESTAMP_FIELD, "") or ""
          group.sort(key=get_ts)
          
          # 使用第一个实体的基本信息
          first = group[0]
          merged = {
              "id": first["id"],
              "name": first.get("name", ""),
              "entity_type_id": first.get("entity_type_id", ""),
              "emcp_type": "entity",
              "tags": first.get("tags", []),
              "states": []
          }
          # 收集所有状态
          for e in group:
              merged["states"].extend(e.get("states", []))
          result.append(merged)
      
      return result
  ```
  
  ### 3.2 列表合并代码模板
  
  ```python
  def merge_entities_list(entities):
      """
      列表合并（无状态改变）：按实体标识键分组，所有记录合并为一个item_list，作为唯一state的属性
      
      适用场景：静态配置类实体，如标准定义、配方表、规格表等
      
      ⚠️ 关键区别：
      - 与单级合并不同：单级合并每条记录成为一个独立state
      - 列表合并：所有记录合并为一个item_list，只有一个state
      - 原因：静态配置类数据不会随时间发生状态变化
      """
      from collections import defaultdict
      
      # ===== 配置区（根据实体类型修改）=====
      ENTITY_KEY_FIELD = "STANDARD_NO"      # 实体标识键
      TIMESTAMP_FIELD = "CREATE_TIME"       # 时间戳字段（可选，取最晚时间）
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
          # 提取所有原始属性值作为列表项
          items = []
          timestamps = []
          for e in group:
              state = e["states"][0]
              items.append(state.get("attribute_values", {}))
              ts = state.get("timestamp", "") or state.get("attribute_values", {}).get(TIMESTAMP_FIELD, "")
              if ts:
                  timestamps.append(ts)
          
          # 使用第一个实体的基本信息
          first = group[0]
          
          # 构建唯一的state，包含item_list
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
                          ENTITY_KEY_FIELD: key,  # 保留标识键
                          "item_list": items      # 所有记录合并为列表
                      }
                  }
              ]
          }
          result.append(merged)
      
      return result
  ```
  
  ### 3.3 两级合并代码模板
  
  ```python
  def merge_entities_two_level(entities):
      """
      两级合并（有状态改变）：
      - 第一级：相同实体标识键 + 相同状态标识键的多条记录合并为一个 item_list（一个state）
      - 第二级：相同实体标识键 + 不同状态标识键合并为同一实体的不同state
      
      适用场景：操作明细类实体，如投料记录、检测结果、发货明细等
      
      ⚠️ 与列表合并的区别：
      - 列表合并：静态数据，只有一个state
      - 两级合并：动态数据，有多个state（每次操作是一个state）
      """
      from collections import defaultdict
      
      # ===== 配置区（根据实体类型修改）=====
      ENTITY_KEY_FIELD = "BATCH_NO"         # 实体标识键
      STATE_KEY_FIELD = "OP_NO"             # 状态标识键
      TIMESTAMP_FIELD = "OP_TIME"           # 时间戳字段
      # =====================================
      
      # 第一级：按实体标识键 + 状态标识键分组
      first_level = defaultdict(list)
      for e in entities:
          if not e.get("states"):
              continue
          attr = e["states"][0].get("attribute_values", {})
          entity_key = attr.get(ENTITY_KEY_FIELD, "")
          state_key = attr.get(STATE_KEY_FIELD, "")
          if entity_key and state_key:
              first_level[(entity_key, state_key)].append(e)
      
      # 第二级：按实体标识键分组，每个状态标识键成为一个 state
      second_level = defaultdict(list)
      for (entity_key, state_key), group in first_level.items():
          # 提取所有原始属性值作为列表项
          items = []
          timestamps = []
          for e in group:
              state = e["states"][0]
              items.append(state.get("attribute_values", {}))
              ts = state.get("timestamp", "") or state.get("attribute_values", {}).get(TIMESTAMP_FIELD, "")
              if ts:
                  timestamps.append(ts)
          
          # 构建合并后的 state
          first_item = items[0] if items else {}
          new_state = {
              "timestamp": max(timestamps) if timestamps else "",
              "tool_ids": group[0]["states"][0].get("tool_ids", []),
              "attribute_values": {
                  STATE_KEY_FIELD: state_key,
                  "item_list": items  # 合并后的列表
              }
          }
          second_level[entity_key].append((state_key, new_state, group[0]))
      
      # 生成合并后的实体
      result = []
      for entity_key, states_info in second_level.items():
          states_info.sort(key=lambda x: x[0])  # 按状态键排序
          first = states_info[0][2]
          merged = {
              "id": first["id"],
              "name": first.get("name", ""),
              "entity_type_id": first.get("entity_type_id", ""),
              "emcp_type": "entity",
              "tags": first.get("tags", []),
              "states": [s[1] for s in states_info]
          }
          result.append(merged)
      
      return result
  ```
  
  ---
  
  ## 四、通用注意事项
  
  ### 4.1 时间戳处理
  
  - 合并后实体的 `states` 列表应按时间戳或状态标识键升序排列
  - 列表合并时，取所有记录中最晚的时间作为唯一 state 的 timestamp
  - 无合适时间字段时，timestamp 可留空
  
  ### 4.2 空值处理
  
  - 如果实体标识键字段为空，该记录应跳过，不参与合并
  - 如果状态标识键字段为空（两级合并场景），该记录也应跳过
  
  ### 4.3 合并冲突处理
  
  当同一 state 内的多条记录对同一属性有不同值时：
  
  - 列表合并和两级合并：冲突自然解决，因为原始记录保留在 `item_list` 中
  - 单级合并：每条记录独立成为一个 state，不存在冲突

  ### 4.4 常见错误模式
  
  **错误1：将列表合并误用为单级合并**
  
  ```json
  // ❌ 错误：每个组成部分成为独立的state
  {
    "states": [
      {"attribute_values": {"STANDARD_NO": "S001", "ELEMENT": "A", ...}},
      {"attribute_values": {"STANDARD_NO": "S001", "ELEMENT": "B", ...}}
    ]
  }
  // ✅ 正确：所有组成部分合并为item_list，只有一个state
  {
    "states": [
      {"attribute_values": {"STANDARD_NO": "S001", "item_list": [...]}}
    ]
  }
  ```
  
  **错误2：两级合并时未正确分组**
  
  ```json
  // ❌ 错误：每条明细记录成为独立的state
  {
    "states": [
      {"attribute_values": {"OP_NO": "OP1", "ITEM": "X", ...}},
      {"attribute_values": {"OP_NO": "OP1", "ITEM": "Y", ...}},
      {"attribute_values": {"OP_NO": "OP2", "ITEM": "X", ...}}
    ]
  }
  // ✅ 正确：相同OP_NO的记录应合并为一个state，明细放入item_list
  {
    "states": [
      {"attribute_values": {"OP_NO": "OP1", "item_list": [{ITEM: "X"}, {ITEM: "Y"}]}},
      {"attribute_values": {"OP_NO": "OP2", "item_list": [{ITEM: "X"}]}}
    ]
  }
  ```
  
  **错误3：业务属性直接放在 state 下**
  
  ```json
  // ❌ 错误：业务属性不应直接放在state下
  {
    "states": [
      {"timestamp": "...", "ORDER_ID": "A001", "STATUS": "已完成"}
    ]
  }
  // ✅ 正确：业务属性必须放在attribute_values内
  {
    "states": [
      {"timestamp": "...", "tool_ids": [], "attribute_values": {"ORDER_ID": "A001", "STATUS": "已完成"}}
    ]
  }
  ```
  
  ### 4.5 State 结构完整性
  
  每个 state 必须包含以下三个字段，缺一不可：
  
  - `timestamp`：状态变更时间（可为空字符串）
  - `tool_ids`：工具ID列表（可为空列表 `[]`）
  - `attribute_values`：实体在此时刻的具体属性值
