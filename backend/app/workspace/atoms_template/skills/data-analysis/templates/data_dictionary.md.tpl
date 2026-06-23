# 数据字典 (Data Dictionary)

| 字段名称 (Field) | 物理含义 (Meaning) | 单位 (Unit) | 数据类型 (Type) | 精度 (Precision) | 采样频率 (Hz) | PLC点位 (Address) | 备注 (Remarks) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `timestamp` | 采样时间戳 | `ISO8601` | `datetime` | `ms` | - | - | 必须单调递增 |
| `heat_no` | 炉次号 (Business Key) | - | `string` | - | - | `DB10.DBW0` | 关联主键 |
| `temp_liquid` | 铝液温度 | `°C` | `float` | `0.1` | `1` | `DB10.DBW4` | 正常范围 700-800 |
| `pressure_inlet` | 进口压力 | `MPa` | `float` | `0.01` | `10` | `DB10.DBW8` | - |

## 补充说明
- **缺失值代码**: `-9999` (传感器故障), `0` (停机/无信号)
- **时间对齐**: 所有传感器数据已对齐至 `timestamp`
