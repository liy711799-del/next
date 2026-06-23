# ATOMS-Core Skills 与 Prompt 工程

## 1. Skills：程序性知识的容器

在 ATOMS-Core 中，Skill 不仅仅是一段 Prompt，它是一个**可执行的、结构化的知识包**。我们将复杂的业务流程（SOP）封装为 Skill，使 Agent 能够像加载插件一样获得专家能力。

### 1.1 Skill 的标准结构

每个 Skill 都是一个独立的目录，核心是 `SKILL.md`。

```text
skills/
└── industrial_modeling/     # Skill ID
    ├── SKILL.md             # 核心定义
    ├── templates/           # 代码模板
    │   ├── l1_model.py.j2
    │   └── l2_gate.py.j2
    └── references/          # 参考文档
        └── formula_handbook.md
```

### 1.2 `SKILL.md` 详解

`SKILL.md` 包含三个关键部分：

1.  **Metadata (元数据)**: 用于路由匹配。
    ```yaml
    ---
    name: industrial_modeling
    description: 用于构建全要素工业模型，包括定义实体(Entity)、编写L1确定性逻辑、设计L2/L3概率模型。
    version: 1.0
    ---
    ```

2.  **Decision Tree (决策树)**: 引导 Agent 分析用户意图。
    ```markdown
    # Decision Tree
    1. 用户是否想要定义新实体？ -> 转至 [Workflow 1: Entity Definition]
    2. 用户是否想要训练模型？ -> 转至 [Workflow 2: Model Training]
    ```

3.  **SOP (标准作业程序)**: 具体的执行步骤。
    ```markdown
    ## Workflow 1: Entity Definition
    1. **Analyze**: 确定实体的物理属性。
    2. **Draft**: 使用 `Entity` 基类创建 Python Class。
    3. **Constraint**: 必须定义 `snapshot()` 方法，返回 `Dict` 而非对象。
    4. **Verify**: 运行 `hooks/validate_entity.py`。
    ```

---

## 2. 动态路由与加载 (Router & Loader)

为了处理成百上千个 Skill，我们设计了 **Lazy Loading** 机制。

### 2.1 索引阶段
系统启动时，仅扫描所有 `SKILL.md` 的 Metadata（Header 部分），构建一个轻量级的索引：
`{ "industrial_modeling": "用于构建全要素..." }`

### 2.2 路由阶段
当用户输入指令时，Kernel 的 Router 模块（一个小模型或 Prompt）会分析意图：
*   User: "帮我建一个铝水温度预测模型。"
*   Router: 匹配到 `industrial_modeling`。

### 2.3 加载阶段
系统读取 `skills/industrial_modeling/SKILL.md` 的**全部内容**，并将其作为 System Message 的一部分注入到当前的 Context Window 中。
此时，Agent 瞬间“学会”了工业建模的所有规则。

---

## 3. Prompt 工程范式

为了确保 LLM 精确遵循 Skill 中的指令，我们采用 XML Tag 增强的 Prompt 结构。

### 3.1 结构化指令
在编写 SOP 时，强制使用以下 XML 标签：

*   `<rule>`: 必须遵守的铁律。
*   `<step>`: 顺序执行的步骤。
*   `<example>`: 正确/错误的示例 (Few-Shot)。
*   `<thinking>`: 强制模型输出思考过程（Chain of Thought）。

### 3.2 示例

```markdown
<instruction>
在定义 Entity 时，你必须遵守以下规则：
<rule>Entity 的状态必须是 snapshot (快照) 形式，存储在 list 中。</rule>
<rule>禁止使用 Django ORM，必须使用 Pydantic + SQLite。</rule>

<bad-example>
class Pot(Entity):
    temperature = FloatField()  # 错误：这是 ORM 写法
</bad-example>

<good-example>
class Pot(Entity):
    def snapshot(self) -> dict:
        return {"timestamp": time.now(), "temperature": self.temp}
</good-example>
</instruction>
```

---

## 4. Skills 设计反模式 (Anti-Patterns)

**不要**将以下内容设计为 Skill：

1.  **一次性任务**: 不要为了“写一个特定的脚本”而创建 Skill。直接用 Prompt 解决。
2.  **纯创意发散**: 如果任务没有固定的 SOP（如“设计一个很酷的 Logo”），不适合用 Skill。
3.  **简单问答**: 不要为 FAQ 创建 Skill。应该将其放入 RAG 或 `atoms.md`。
4.  **过度封装**: 避免创建“万能 Skill”。Skill 应该聚焦于一个具体的领域任务（如“L2 建模”而非“解决所有工业问题”）。
