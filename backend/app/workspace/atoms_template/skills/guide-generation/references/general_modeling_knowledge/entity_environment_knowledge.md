## ATOMS要素体系定义

### 实体 (Entity)

**定义**：在特定领域客观存在并可区分的事物，是特定实体类型的具体实例，具有状态，是流程中携带状态并流转的对象。实体状态的每次变更都由特定工具触发并记录在案，确保完整的状态追溯。
**作用**：作为"工具"的输入和输出，在DAG流程中流转并改变状态；其类型信息用于工具间的兼容性检查。
**抽取脚本的目标内容**：

- **实体实例 (Entity)**：EntityType的具体实例，包含完整的状态变更历史
  **要素类型积累输出的内容**：
- **实体类型 (EntityType)**：定义同一类实体的共同属性、约束和行为模式
  **JSON格式示例**：

```json
// 实体类型定义
{{
  "id": "product_batch_type",
  "name": "产品批次类型",
  "description": "生产线上的产品批次",
  "emcp_type": "entity_type",
  "attributes": [
    {{"name": "status", "type": "string", "required": true, "description": "status字段是描述······"}},
    {{"name": "quantity", "type": "integer", "required": true, "description": "quantity字段是描述······"}},
    {{"name": "quality_score", "type": "float", "required": false, "description": "quality_score字段是描述······"}},
    ······
  ]
}}

// 实体实例
{{
  "id": "batch_734",
  "name": "批次734",
  "emcp_type": "entity",
  "entity_type_id": "product_batch_type",  // 该实体所属EntityType的ID，确保类型约束
  "states": [  // 记录该实体的状态变更历史
    {{
        "timestamp": "2023-03-15T09:00:00Z",  // 状态变更时间
        "tool_ids": ["tool_ingestion_01"],  // 该实体被哪些工具使用（输入或输出），记录工具ID列表
        "attribute_values": {{"status": "received", "quantity": 100, ······}}  // 实体在此时刻的具体属性值
    }}
  ]
}}
```

### 环境 (Environment)

**定义**：系统运行、交互或模拟的上下文，为"工具"执行提供必要的上下文和约束。环境具有状态记录机制，能够追踪参数变化历史，支持动态环境感知和适应。
**作用**：为"工具"的执行提供必要的上下文信息或约束。多源数据接入依赖外部环境；优化策略最终部署到真实业务环境。
**抽取脚本的目标内容**：

- **环境实例 (Environment)**：EnvironmentType的具体实例，包含环境参数的变化历史
  **要素类型积累输出的内容**
- **环境类型 (EnvironmentType)**：定义环境上下文的"形状"和"规则"
  **JSON格式示例**：

```json
// 环境类型定义
{{
  "id": "factory_environment_type",
  "name": "工厂环境类型",
  "description": "工厂生产环境参数",
  "emcp_type": "environment_type",
  "attributes": [
    {{"name": "temperature", "type": "float", "required": true, "description": "temperature字段是描述······"}},
    {{"name": "humidity", "type": "float", "required": true, "description": "humidity字段是描述······"}},
    {{"name": "system_load", "type": "float", "required": false, "description": "system_load字段是描述······"}},
    ······
  ]
}}

// 环境实例
{{
  "id": "prod_line_1_env",
  "name": "生产线1环境",
  "emcp_type": "environment", 
  "environment_type_id": "factory_environment_type",  // 该环境所属EnvironmentType的ID
  "states": [  // 记录环境参数的变化历史
    {{
      "timestamp": "2023-03-15T08:00:00Z",  // 环境状态记录时间
      "tool_ids": ["tool_sensor_01"],  // 该环境被哪些工具使用，记录工具ID列表
      "attribute_values": {{"temperature": 22.5, "humidity": 45.0, ······}}  // 环境在此时刻的具体参数值
    }}
  ]
}}
```
