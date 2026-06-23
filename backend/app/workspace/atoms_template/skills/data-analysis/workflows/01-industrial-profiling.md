# Workflow 1: 深度工业画像与流程还原 (Deep Industrial Understanding)

## 目标
超越简单的数据统计，建立对物理系统的"数字孪生"认知。还原工艺流程，映射物理实体，理解工况模式。

## 步骤

### Step 1: 多维数据接入与概览
> **取证要求**：本步骤所有数值须先通过 ReadFile/Bash 从源数据取得，并标注 `来源: <path>`；无法取得则写「待确认」。
1. **结构化时序数据**：使用 `ReadFile` 读取 Header 和样本行，识别时间戳、TagID、Value。
2. **离散事件/日志**：读取报警记录、操作日志，识别 EventType, Message。
3. **元数据/BOM**：如果有，读取设备清单或物料清单。

### Step 2: 物理实体映射 (Entity Mapping)
**思考**: 这个 Tag 代表什么物理意义？它属于哪个设备？
1. **语义推断**: 从 TagName (e.g., `301-TT-102`) 推断：
   - `TT` -> Temperature Transmitter (温度)
   - `102` -> 设备/回路编号
   - `301` -> 车间/工段
2. **角色分类**:
   - **操纵变量 (MV)**: 设定值 (SP)、控制输出 (OP)。
   - **过程变量 (PV)**: 实际反馈值 (Feedback)。
   - **关键绩效 (KPI)**: 产量、能耗。

### Step 3: 工艺流程还原 (Process Mining)
**思考**: 物料是如何流动的？状态是如何变迁的？
1. **阶段识别 (Stage Identification)**:
   - 观察关键状态变量（如电流、温度）的突变点。
   - 定义工序：`Idle` -> `Ramping` -> `Stable` -> `Cooling`。
2. **批次切分 (Batch Segmentation)**:
   - 如果是批次生产，寻找批次开始/结束信号（如 `Batch_Start` 信号，或 `Level` 从 0 突变）。
   - 将连续时间序列切分为 Batch 片段。

### Step 4: 工况识别 (Regime Detection)
1. **稳态 vs 瞬态**: 区分系统是在稳定运行还是在转换状态。
2. **多工况聚类**: 是否存在不同的生产模式（如：生产产品 A vs 产品 B）？
   - 依据：设定值 (SP) 的不同组合。

### Step 5: 产出落地
- 填写 `products/extracted/domain_knowledge.md` 的「一、业务背景与目标」与「二、产线与设备结构」（结构参考 `templates/domain_knowledge_template.md.tpl`）。
- 生成 `products/extracted/tag_entity_map.json`（Tag → Entity 映射表；与工艺拓扑 `entity_map.json` 分离）。
- 生成或更新 `products/extracted/data_dictionary.md`（结构参考 `templates/data_dictionary.md.tpl`，含 Tag/字段物理含义与单位）。
