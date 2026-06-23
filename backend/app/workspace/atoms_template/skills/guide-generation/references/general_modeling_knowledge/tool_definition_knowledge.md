## ATOMS要素体系定义

### 工具 (Tool)

**定义**：在ATOMS的DAG流程中作为可执行节点，是对特定任务处理流程或业务逻辑的抽象封装，而非直接映射物理世界的具体设备。工具本身不代表物理实体，而是定义了如何处理输入"实体要素"和/或"环境要素"的逻辑。
**作用**：是构成可运行DAG业务流程的可执行节点，封装了特定业务操作和决策逻辑。其输入输出基于实体类型进行约束，确保类型安全和流程兼容性。
**要素类型积累输出的内容**

- **工具类型 (ToolType)**：定义工具上下文的"形状"和"规则"
  **抽取脚本的目标内容**：
- **工具定义 (Tool)**：包含完整的版本管理和Meta/Model/Data三层架构
  **JSON格式示例**：

```json
{{
  "id": "conveyor_transport_tool",
  "name": "传送带运输工具",
  "description": "通过传送带设备执行物料运输的业务逻辑",
  "emcp_type": "tool",
  "tool_type": "transport_processor",
  "current_stable_version": "1.0",
  "versions": {{
    "1.0": {{
      "description": "留空",
      "status": "stable",
      "meta": {{
        "inputs": {{
  	  "entity_type_id_1": ["该类型的实体实例ID1", "该类型的实体实例ID2"],
          "entity_type_id_2": ["该类型的实体实例ID1", "该类型的实体实例ID2"],
          ······
          "environment_type_name1": ["环境类别id1", "环境类别id2"],
          "environment_type_name2": ["对应类别的环境id1", "对应类别的环境id2"],
          ······
        }},
        "outputs": {{
          "entity_type_name1": ["对应类别的实体id1","对应类别的实体id2"······],
          "entity_type_name2": ["对应类别的实体id1","对应类别的实体id2"······],
          ······
        }}
      }},
      "model": {{
        "model_type": "留空",
        "model_reference": "留空,
        "parameters": {{"留空"}}
      }},
      "data": {{
        "training_data_refs": ["留空"],
        "execution_history_ref": "留空"
      }}
    }}
  }}
}}
```
