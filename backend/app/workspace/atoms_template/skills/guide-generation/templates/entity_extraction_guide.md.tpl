# ${PROJECT_NAME}实体抽取指南

## 数据文件映射

> 以下是所有需要抽取的实体类型与其对应的数据文件映射关系。每个数据文件都必须有对应的抽取内容，一个文件可能对应多个实体类型。

### 占位符说明

下表中的实体类型使用占位符表示，**抽取时必须替换为实际值**：

${PLACEHOLDER_DEFINITIONS}

**⚠️ 严禁在抽取结果中出现占位符形式，必须替换为具体值！**

### 实体-数据文件映射表

| 实体类型 | 数据文件 | 关键字段 | 时间戳字段 | 抽取注意事项 |
| :------- | :------- | :------- | :--------- | :----------- |
${ENTITY_FILE_MAPPING_TABLE}

---

## 按数据文件的实体抽取规则

> 以下按数据文件逐一说明实体抽取规则。每个数据文件都必须有对应的抽取内容，一个文件可能包含多种实体类型，需要根据数据内容进行区分。

${FILE_ENTITY_EXTRACTION_RULES}

---

## 实体抽取注意事项

### 时间戳字段选择规范

- 若同时存在"开始/结束"类时间字段：优先使用**结束/完成**时间
- 若同时存在"创建/修改"类时间字段：优先使用**修改**时间
- 若无合适时间字段：timestamp 字段留空

### 设备/层级区分规范

${DEVICE_LEVEL_RULES}

### 实体完整性检查

- [ ] 所有数据文件都已映射到对应的实体类型（无遗漏）
- [ ] 同一文件包含多种实体类型时，已正确区分并分别抽取
- [ ] 所有占位符都已说明替换规则
- [ ] 时间戳字段选择符合规范
- [ ] 如有跳过的文件，已明确说明跳过原因

---

## 实体JSON格式示例

### 实体类型定义示例

```json
{
  "id": "${ENTITY_TYPE_ID_EXAMPLE}",
  "name": "${ENTITY_TYPE_NAME_EXAMPLE}",
  "description": "${ENTITY_TYPE_DESC_EXAMPLE}",
  "emcp_type": "entity_type",
  "attributes": [
    {"name": "attr1", "type": "string", "required": true, "description": "..."},
    {"name": "attr2", "type": "integer", "required": false, "description": "..."}
  ]
}
```

### 实体实例示例

```json
{
  "id": "${ENTITY_ID_EXAMPLE}",
  "name": "${ENTITY_NAME_EXAMPLE}",
  "emcp_type": "entity",
  "entity_type_id": "${ENTITY_TYPE_ID_EXAMPLE}",
  "states": [
    {
      "timestamp": "${TIMESTAMP_EXAMPLE}",
      "tool_ids": [],
      "attribute_values": {
        "attr1": "value1",
        "attr2": 100
      }
    }
  ]
}
```
