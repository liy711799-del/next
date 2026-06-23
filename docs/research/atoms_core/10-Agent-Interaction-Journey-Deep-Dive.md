# Atoms-next Agent 交互旅程深度调研报告

## 1. 整体 Agent 交互旅程：意图与共生的循环
**核心哲学**：将 AI 视为一个具备“神经反射”与“社会协作”能力的数字孪生伙伴。算法在后台处理复杂的意图对齐与状态同步，用户感知到的是顺滑的协作。

```mermaid
graph TD
    %% 定义节点
    User((👤 用户意图))
    
    subgraph "感知与对齐 (Perception)"
        Align[<b>意图对齐</b><br/>提取 Intent Invariant<br/>确保目标不偏移]
        Anchor[<b>环境锚定</b><br/>感知计划进度与<br/>项目宪法约束]
    end

    subgraph "认知思考 (Reasoning)"
        Think{<b>神经反射</b><br/>思考链 Thinking Chain}
        Strategy[<b>策略选择</b><br/>观察环境 vs 干预环境]
    end

    subgraph "动作与反馈 (Action & Feedback)"
        Observe[<b>静默观察</b><br/>自动读取环境信息]
        Intervene[<b>谨慎干预</b><br/>提出修改建议/待审批]
        SelfHeal[<b>隐形自愈</b><br/>检测截断与错误<br/>后台自我修正]
    end

    subgraph "记忆固化 (Memory)"
        Compress[<b>状态迁移</b><br/>将长对话压缩为<br/>结构化快照]
    end

    %% 连接流程
    User --> Align
    Align --> Anchor
    Anchor --> Think
    
    Think -->|决策| Strategy
    Strategy -->|读取/搜索| Observe
    Strategy -->|写入/执行| Intervene
    
    Observe -->|获得新事实| Think
    Intervene -->|等待共识| User
    
    Think -->|Token 压力| Compress
    Compress -->|携带关键指针| Align
    
    Think -->|最终结论| User

    %% 样式美化
    style User fill:#f9f,stroke:#333,stroke-width:2px
    style Think fill:#69f,stroke:#333,color:#fff
    style Compress fill:#f96,stroke:#333
    style Align fill:#dfd,stroke:#333
```

---

## 2. Tool Loop 旅程：从“神经反射”到“社会协作”
**核心逻辑**：区分“观察态”与“干预态”。观察类工具是 AI 的直觉反应，干预类工具是 AI 的正式请示。

```mermaid
sequenceDiagram
    participant AI as 🧠 AI 认知层
    participant Runtime as 🛠️ 执行运行时
    participant Sandbox as 🛡️ 安全沙箱
    participant User as 👤 用户 (决策者)

    Note over AI, User: 工具执行循环 (Max 16 Steps)

    AI->>Runtime: 发起工具调用 (Tool Call)
    
    alt 观察态 (ReadFile / ListDir / Grep)
        Runtime->>Sandbox: 路径合法性校验 (Path Jail)
        Sandbox-->>Runtime: 允许访问
        Runtime->>User: 实时流式反馈 (Crystal Trace)
        Runtime-->>AI: 返回观察到的事实 (Result)
    else 干预态 (WriteFile / SearchReplace / Bash)
        Runtime->>Sandbox: 写入权限/路径校验
        Runtime->>User: 提出变更申请 (Propose Mode)
        Note right of User: 暂停执行 (ApprovalSuspended)
        User->>Runtime: 批准执行 (Approve)
        Runtime->>Sandbox: 物理应用变更
        Runtime->>User: 实时回传执行日志
        Runtime-->>AI: 返回执行结果 (Result)
    end

    AI->>AI: 吸收结果，进行下一步思考
```

---

## 3. 上下文工程旅程：全要素记忆的装配与压缩
**核心逻辑**：通过“备课”与“笔记”机制，将散落的对话、工具结果、计划与技能装配成 AI 的即时认知。

```mermaid
graph TD
    %% 定义节点
    UserMsg((💬 用户自然对话))
    DB[(🗄️ 档案室<br/>Messages/Events)]
    
    subgraph "装配引擎 (Assembler)"
        direction TB
        L1[<b>L1: 项目宪法</b><br/>ATOMS.md 规则约束]
        L2[<b>L2: 技能库</b><br/>Skills 领域专家知识]
        L3[<b>L3: 动态环境</b><br/>Active Plan 进度/Step]
        L4[<b>L4: 经验事实</b><br/>Tool Results 工具执行结果]
        L5[<b>L5: 历史记忆</b><br/>Effective History 对话流]
    end

    subgraph "压缩与迁移 (Compaction)"
        Summarizer[🧠 状态摘要算法]
        Snapshot[📄 认知快照<br/>Intent/State/Pointers]
    end

    LLM(🧠 AI 大脑)

    %% 流程连接
    UserMsg --> DB
    DB --> L4
    DB --> L5
    
    Assembler --> L1
    Assembler --> L2
    Assembler --> L3
    Assembler --> L4
    Assembler --> L5

    L1 & L2 & L3 & L4 & L5 --> LLM
    
    LLM -->|Token 压力| Summarizer
    Summarizer --> Snapshot
    Snapshot -->|作为背景注入| L5
```

**全要素说明：**
- **L1 项目宪法**：确保 AI 的行为始终符合项目定义的“第一性原理”。
- **L2 技能库**：根据任务动态加载的 Skills，提供“润物细无声”的专业领域增强。
- **L3 动态环境**：将 Plan 的 Step 状态实时注入，让 AI 始终知道“我在哪，下一步去哪”。
- **L4 经验事实**：不仅看对话，更看工具执行的真实反馈（如文件内容、Bash 输出），确保 AI 基于事实而非幻觉。
- **L5 历史记忆**：经过清洗的自然对话流，保持人机协作的连贯性。

---

## 4. 认知层级：Skills, Plan 与 Action 的垂直映射
**核心逻辑**：通过“战略-战术-执行”的三层架构，实现从抽象目标到具体动作的精准转化。

```mermaid
graph TD
    %% 定义节点
    Goal((🎯 用户原始目标))
    
    subgraph "战略层 (Strategy): Skills"
        Skill[<b>领域专家技能</b><br/>Skills / SOP]
        Guidance[提供方法论与<br/>工具使用范式]
    end

    subgraph "战术层 (Tactics): Plan"
        Plan[<b>动态计划</b><br/>Plan / Steps]
        Step[分解为可验证的<br/>原子步骤]
    end

    subgraph "执行层 (Execution): Action"
        Action[<b>工具动作</b><br/>Tool Calls / Actions]
        Result[获得环境反馈<br/>Tool Results]
    end

    %% 流程连接
    Goal --> Skill
    Skill -->|指导| Plan
    Plan -->|驱动| Action
    Action -->|反馈| Step
    Step -->|更新| Plan
    Plan -->|达成| Goal

    %% 样式美化
    style Goal fill:#f9f,stroke:#333,stroke-width:2px
    style Skill fill:#69f,stroke:#333,color:#fff
    style Plan fill:#dfd,stroke:#333
    style Action fill:#f96,stroke:#333
```

**层级深度解析：**
- **Skills (战略层)**：这是 Agent 的“专业背景”。它决定了 Agent 面对特定问题（如：铝合金熔铸分析）时，应该采用什么样的思维模式和工具组合。它不直接干活，但决定了干活的“手感”和“套路”。
- **Plan (战术层)**：这是 Agent 的“行动大纲”。它将 Skills 提供的方法论具象化为一系列有顺序、可检查的 Steps。每一阶段的 Plan 都是动态的，会根据 Action 的反馈进行 Re-plan。
- **Action (执行层)**：这是 Agent 的“神经末梢”。每一个 Tool Call 都是一次对物理世界的真实探索或干预。Action 的结果（Success/Error）是修正战术和验证战略的唯一标准。
