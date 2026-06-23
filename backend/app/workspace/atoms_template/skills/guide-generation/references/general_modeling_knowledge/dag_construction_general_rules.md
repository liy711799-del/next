# DAG组建通用规范

## 所需领域知识章节

本规范需要配合以下领域知识章节使用：
- 二、产线与设备结构
- 三、生产流程
- 七、特殊业务逻辑

---

## 文档说明

本文档定义了基于Tool定义构建DAG（有向无环图）的通用方法论。DAG是ATOMS中业务流程的执行图，节点是Tool，边表示Tool之间的数据依赖关系。

### 前置依赖

- **Tool抽取结果**：需要已完成Tool抽取，获得Tool列表及其输入输出定义
- **实体先验知识**：需要已完成实体抽取，获得实体类型列表

---

## 一、核心概念

### 1.1 DAG的定义

| 概念 | 定义 | 说明 |
|-----|------|-----|
| **DAG** | 有向无环图（Directed Acyclic Graph） | 描述Tool之间的执行依赖关系 |
| **节点（Node）** | DAG中的顶点 | 每个节点对应一个Tool |
| **边（Edge）** | DAG中的有向边 | 表示Tool之间的数据依赖关系 |

### 1.2 边的含义

```
Tool A → Tool B
```

含义：Tool A 的某个输出实体类型是 Tool B 的某个输入实体类型，因此 Tool B 依赖 Tool A 的执行结果。

### 1.3 DAG的作用

1. **执行顺序**：确定Tool的执行先后顺序
2. **数据流向**：明确实体在Tool之间的传递路径
3. **并行识别**：识别可以并行执行的Tool

---

## 二、DAG边的生成规则

### 2.1 核心原则：输出-输入匹配

**边生成的基本规则**：

```
如果 Tool A 的输出包含实体类型 E
且 Tool B 的输入包含实体类型 E
则生成边 Tool A → Tool B
```

### 2.2 匹配算法

```python
def generate_dag_edges(tools):
    """
    基于Tool的输入输出自动生成DAG边
    
    Args:
        tools: Tool列表，每个Tool包含inputs和outputs
    
    Returns:
        edges: 边列表，每条边为 (source_tool, target_tool, entity_type)
    """
    edges = []
    
    for tool_a in tools:
        for tool_b in tools:
            if tool_a == tool_b:
                continue
            
            # 检查A的输出与B的输入是否有交集
            common_entities = set(tool_a.outputs) & set(tool_b.inputs)
            
            for entity_type in common_entities:
                edges.append((tool_a.id, tool_b.id, entity_type))
    
    return edges
```

### 2.3 实体状态的匹配

同一实体类型可能有多个状态，匹配时需要考虑状态：

| 输出状态 | 输入状态 | 是否匹配 |
|---------|---------|---------|
| `C1Lx炉次配料实绩（预投料后）` | `C1Lx炉次配料实绩（预投料后）` | ✅ 匹配 |
| `C1Lx炉次配料实绩（预投料后）` | `C1Lx炉次配料实绩（熔炼炉投料后）` | ❌ 不匹配 |
| `C1Lx炉次配料实绩` | `C1Lx炉次配料实绩（任意状态）` | ⚠️ 需要根据上下文判断 |

**状态匹配规则**：
1. 精确匹配：输出状态与输入状态完全一致
2. 隐式匹配：输出是输入的前置状态（按业务流程顺序）

### 2.4 共享资源的边生成

共享资源（如标准类实体）会产生一对多的边：

```
获取成分标准 → 熔炼炉预投料
获取成分标准 → 熔炼炉投料
获取成分标准 → 保温炉投料
获取成分标准 → 铸造
```

**处理方式**：
- 共享资源Tool的输出会匹配多个下游Tool的输入
- 自动生成多条边

---

## 三、特殊结构处理

### 3.1 循环结构

#### 3.1.1 循环的识别

循环结构的特征：
- 存在"循环判断"类Tool
- 判断结果决定是回到循环起点还是继续向前

#### 3.1.2 循环的表示

```mermaid
flowchart TD
    A[熔炼炉投料] --> B[成分检测]
    B --> C[循环判断]
    C -->|继续配料| A
    C -->|转炉| D[保温炉成分检测]
```

#### 3.1.3 循环边的生成

循环边需要特殊标注：

```python
# 普通边
("成分检测", "循环判断", "检测结果")

# 循环边（回边）
("循环判断", "熔炼炉投料", "检测结果", {"is_loop": True, "condition": "continue_loop"})

# 退出边
("循环判断", "保温炉成分检测", "检测结果", {"is_loop": False, "condition": "transfer"})
```

#### 3.1.4 循环的DAG合规性

严格来说，包含循环的图不是DAG（因为有环）。处理方式：

1. **逻辑DAG**：将循环视为一个"超级节点"，内部包含循环逻辑
2. **展开DAG**：将循环展开为有限次迭代（如最多5次）
3. **标注DAG**：保留循环边，但标注为"回边"，执行时特殊处理

**推荐方式**：标注DAG，保留循环边并标注。

### 3.2 条件分支

#### 3.2.1 条件分支的识别

条件分支的特征：
- 存在"判断"类Tool
- 判断结果决定走哪条路径

#### 3.2.2 条件分支的表示

```mermaid
flowchart TD
    A[质量检测] --> B{质量判断}
    B -->|合格| C[产品入库]
    B -->|不合格| D[废料处理]
```

#### 3.2.3 条件边的生成

条件边需要标注条件：

```python
# 条件边
("质量判断", "产品入库", "判断结果", {"condition": "合格"})
("质量判断", "废料处理", "判断结果", {"condition": "不合格"})
```

### 3.3 并行结构

#### 3.3.1 并行的识别

并行结构的特征：
- 多个Tool有相同的前置依赖
- 多个Tool之间没有相互依赖
- 多个Tool的输出汇聚到同一个下游Tool

#### 3.3.2 并行的表示

```mermaid
flowchart TD
    A[生产计划分配] --> B[M1熔炼炉预投料]
    A --> C[M2熔炼炉预投料]
    B --> D[M1后续处理...]
    C --> E[M2后续处理...]
    D --> F[铸造]
    E --> F
```

#### 3.3.3 并行边的生成

并行边自动生成，无需特殊处理：
- 相同的前置Tool会自动生成多条出边
- 相同的后置Tool会自动生成多条入边

---

## 四、DAG验证规则

### 4.1 连通性验证

**规则**：DAG中不应存在孤立节点（除非是起始节点或终止节点）

```python
def validate_connectivity(tools, edges):
    """
    验证DAG的连通性
    """
    # 构建邻接表
    in_degree = {t.id: 0 for t in tools}
    out_degree = {t.id: 0 for t in tools}
    
    for source, target, _ in edges:
        out_degree[source] += 1
        in_degree[target] += 1
    
    # 检查孤立节点
    isolated = []
    for tool in tools:
        if in_degree[tool.id] == 0 and out_degree[tool.id] == 0:
            isolated.append(tool.id)
    
    if isolated:
        raise ValueError(f"发现孤立节点: {isolated}")
```

### 4.2 无环验证（除显式循环外）

**规则**：除了显式标注的循环边外，DAG不应存在环

```python
def validate_acyclic(tools, edges):
    """
    验证DAG无环（排除显式循环边）
    """
    # 过滤掉循环边
    non_loop_edges = [(s, t, e) for s, t, e, *meta in edges 
                       if not (meta and meta[0].get("is_loop"))]
    
    # 使用拓扑排序检测环
    # ... 标准拓扑排序算法
```

### 4.3 输入完整性验证

**规则**：每个Tool的所有输入都应有对应的来源（前置Tool的输出或外部输入）

```python
def validate_input_completeness(tools, edges):
    """
    验证每个Tool的输入都有来源
    """
    # 收集所有边传递的实体类型
    provided_entities = defaultdict(set)
    for source, target, entity_type in edges:
        provided_entities[target].add(entity_type)
    
    # 检查每个Tool的输入是否都被满足
    for tool in tools:
        missing = set(tool.inputs) - provided_entities[tool.id]
        # 起始节点的输入可以来自外部
        if missing and has_predecessors(tool, edges):
            raise ValueError(f"Tool {tool.id} 缺少输入: {missing}")
```

### 4.4 输出使用验证

**规则**：每个Tool的输出都应被使用（被下游Tool消费或作为最终输出）

```python
def validate_output_usage(tools, edges):
    """
    验证每个Tool的输出都被使用
    """
    # 收集所有被使用的输出
    used_outputs = defaultdict(set)
    for source, target, entity_type in edges:
        used_outputs[source].add(entity_type)
    
    # 检查每个Tool的输出是否都被使用
    for tool in tools:
        unused = set(tool.outputs) - used_outputs[tool.id]
        # 终止节点的输出可以作为最终结果
        if unused and has_successors(tool, edges):
            print(f"警告: Tool {tool.id} 有未使用的输出: {unused}")
```

---

## 五、DAG组建流程

### 5.1 组建步骤

```
1. 获取Tool列表及其输入输出定义
    ↓
2. 基于输出-输入匹配生成边
    ↓
3. 识别并标注特殊结构（循环、条件分支）
    ↓
4. 执行验证规则
    ↓
5. 生成DAG描述（Mermaid或JSON格式）
```

### 5.2 输出格式

#### 5.2.1 Mermaid格式

- **边标签（edge label）语法**：边上的说明文字用 `-->|标签|` 或 `-.->|标签|`。**标签内禁止使用双引号 `"`**，否则会导致 Mermaid 解析失败；若需引号请使用单引号 `'`。例如：
  - ❌ `A -.->|condition: action == "branch"| B`（会解析失败）
  - ✅ `A -.->|condition: action == 'branch'| B`

```mermaid
flowchart TD
    A[Tool A] --> B[Tool B]
    A --> C[Tool C]
    B --> D[Tool D]
    C --> D
```

#### 5.2.2 JSON格式

```json
{
  "nodes": [
    {"id": "tool_a", "name": "Tool A"},
    {"id": "tool_b", "name": "Tool B"},
    {"id": "tool_c", "name": "Tool C"},
    {"id": "tool_d", "name": "Tool D"}
  ],
  "edges": [
    {"source": "tool_a", "target": "tool_b", "entity_type": "实体类型1"},
    {"source": "tool_a", "target": "tool_c", "entity_type": "实体类型2"},
    {"source": "tool_b", "target": "tool_d", "entity_type": "实体类型3"},
    {"source": "tool_c", "target": "tool_d", "entity_type": "实体类型4"}
  ]
}
```

---

## 六、常见错误模式

### 6.1 遗漏共享资源的边

```
❌ 错误：只生成了"获取成分标准 → 熔炼炉预投料"一条边
✅ 正确：生成所有使用成分标准的Tool的边
```

### 6.2 循环边未标注

```
❌ 错误：循环边与普通边无区分
✅ 正确：循环边标注 is_loop: true 和 condition
```

### 6.3 并行结构边遗漏

```
❌ 错误：只生成了M1子产线的边，遗漏M2子产线
✅ 正确：两条子产线的边都要生成
```

### 6.4 状态不匹配的边

```
❌ 错误：将"预投料后"状态的输出连接到需要"熔炼炉投料后"状态的输入
✅ 正确：确保输出状态与输入状态匹配
```

---

## 七、DAG统计信息

组建完成后，应输出以下统计信息：

| 统计项 | 说明 |
|-------|------|
| 节点数 | Tool总数 |
| 边数 | 依赖关系总数 |
| 起始节点 | 无入边的节点 |
| 终止节点 | 无出边的节点 |
| 最大深度 | 从起始到终止的最长路径 |
| 并行度 | 可并行执行的最大Tool数 |
| 循环数 | 循环结构的数量 |

