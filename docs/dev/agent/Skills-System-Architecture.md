# Skills 系统架构设计：三层智能体逻辑模型

本文件定义了 ATOMS 技能系统的核心哲学与架构设计逻辑，旨在建立一个符合“第一性原理”和“奥卡姆剃刀”的智能体执行范式。

> **实现状态**：Skills 系统已实现，采用符合奥卡姆剃刀原理的简洁设计：
> - ✅ **文件系统作为长期记忆**：Skills 存储在 `workspace/{project_id}/atoms/skills/` 目录下
> - ✅ **无需额外工具**：直接使用现有的 `ReadFile` 工具读取 `SKILL.md` 文件
> - ✅ **Prompt 引导机制**：通过 `TOOL_PROTOCOL` 中的"技能引用协议"引导模型主动读取
> - ✅ **前端支持**：支持通过 `@atoms/skills/.../SKILL.md` 引用技能
> - ✅ **模板系统**：项目创建时自动从 `atoms_template` 复制默认 skills
> - ⚠️ `OPERATIONAL_PHASES` 已被废弃（Phase 3.1），由 Skills 系统替代

## 1. 三层认知架构 (The Triple-Layer Cognitive Model)

我们将智能体的认知与行动空间拆分为垂直的三个层次：

| 层次 | 载体 | 核心作用 | 交互逻辑 |
| :--- | :--- | :--- | :--- |
| **Skill (灵魂层)** | `atoms/skills/` | **策略中心**：提供专家思维、领域 SOP、工具偏好、行为约束 | **统摄者**：决定 Plan 如何拆解，决定 Tool 如何调用 |
| **Plan (骨架层)** | `run.current_step` | **执行引擎**：维护进度、产出预期、任务拆解、外部化记忆 | **协调者**：连接抽象目标与具体行动，驱动技能切换 |
| **Tool (原子层)** | `system_tools` | **能力接口**：执行物理操作（读写文件、Bash、搜索等） | **执行者**：物理边界的落地点，反馈执行结果 |

---

## 2. 技能的分类：General vs Specialized

### 2.1 General Skills (通用底座)
*   **定义**：始终挂载在内核中的“基础协议模块”。
*   **内容**：`PLAN_PROTOCOL` (如何拆解任务)、`TOOL_PROTOCOL` (如何搜索与写入)、`CODING_STANDARDS` (基础代码标准)。
*   **作用**：保证模型在任何时候都具备 ATOMS 智能体的基本素养。

### 2.2 Specialized Skills (领域专家)
*   **定义**：按需挂载的“领域插件”。
*   **场景示例**：`DataAnalysis` (数据科学)、`EMCP_Modeler` (工业建模)、`Senior_Dev` (生产级代码优化)。
*   **作用**：在特定步骤提供“高浓度”的专家约束和特定的 SOP 指引。

---

## 3. 整体生命周期与交互 (Context Engineering Lifecycle)

上下文工程不仅仅是拼凑字符串，它是一个**“状态->感知->注入->执行->反馈”**的动态循环。

### 3.1 交互循环图

```mermaid
sequenceDiagram
    participant U as 用户 (User)
    participant C as 上下文引擎 (Context Engine)
    participant S as 技能注册表 (Skill Registry)
    participant P as 计划引擎 (Plan Engine)
    participant L as LLM (Expert Mindset)
    participant T as 运行环境 (Tools/FS)

    U->>C: 输入指令 (如 "分析数据")
    C->>P: 检查当前 Active Plan
    C->>S: 根据 Step 类型/语义识别潜在 Skill
    S-->>C: 返回特化 Prompt (SKILL.md)
    C->>C: 注入底座 (Kernel) + 技能 (Skill) + 锚点 (Constitution)
    C->>L: 发送组装后的 System Prompt
    L->>P: 更新 Plan 状态 (running)
    L->>T: 调用原子工具 (如 Bash 采样)
    T-->>L: 返回执行结果 (数据样本)
    L->>L: 根据 Skill 约束进行专家判断
    L->>P: 标记 Step 完成 (done)
    P->>S: 触发技能卸载/切换 (下一阶段)
    L-->>U: 输出最终结论
```

---

## 4. 关键交互机制设计

### 4.1 Skill 如何指导 Plan
Skill 本质上是 **“规划的先验模板”**。
*   加载 `DataSkill` 后，模型会倾向于在 Plan 中强制加入“数据采样”和“异常检测”步骤。
*   加载 `CodingSkill` 后，模型会在 Plan 中加入“Linter 检查”和“单元测试”步骤。

### 4.2 Skill 如何指导 Tool
Skill 改变了模型对工具调用的 **“直觉倾向”**：
*   **General**：`ReadFile` 是默认读取方式。
*   **Data Skill**：`Bash(head/tail/wc)` 成为大文件的首选探索工具，`python -c` 成为数据探测的首选工具。
*   **实现机制**：Skill 文件本身包含工具使用指导，模型读取 Skill 后自然遵循其中的 SOP 和工具偏好，无需额外的 Prompt 注入机制。

### 4.3 Skills 系统实现机制（奥卡姆剃刀设计）

**核心理念**：文件系统是最长期的记忆，无需额外的工具和中间层。

#### 4.3.1 文件系统存储

Skills 存储在项目工作空间的 `atoms/skills/` 目录下：

```
workspace/{project_id}/
└── atoms/
    └── skills/
        ├── modeling/
        │   └── SKILL.md
        ├── analyze/
        │   └── SKILL.md
        └── schema/
            └── SKILL.md
```

**特点**：
- 每个 Skill 是一个目录，包含 `SKILL.md` 核心文件
- 用户可以直接编辑文件系统中的 `SKILL.md`，系统自动识别
- 项目创建时从 `atoms_template` 自动复制默认 skills

#### 4.3.2 引用与加载机制

**用户引用方式**：
1. **前端 Mention**：用户可以通过 UI 选择 skill，系统自动生成 `@atoms/skills/.../SKILL.md` 引用
2. **手动输入**：用户直接在消息中输入 `@atoms/skills/industrial-modeling/SKILL.md`

**模型加载流程**：
1. 模型在 System Prompt 的 `PLAN_PROTOCOL` 模块中看到"技能引用协议"（`prompt_modules.py:96-99`）：
   ```
   ### 4. 技能引用协议 (Skill Protocol)
   - **静态知识锁 (Static Knowledge)**：`atoms/skills/` 下的 SKILL.md 属于项目静态知识。一旦你在 Thread 历史中看到过该文件的 `tool_result`，即视为你已永久掌握其内容。**在同一 Thread 内，严禁第二次调用 `ReadFile` 读取同一个 Skill 文件**。
   - **记忆检索优先**：如果你需要确认 Skill 的细节，请直接检索对话历史。重复读取手册是新手行为，专业专家应具备强大的知识内化与记忆能力。
   - **手册优先**：Skill 的 Workflow 和 Plan 协议是历史最佳实践，推进计划时应强烈参考，严禁脱离手册盲目行动。
   ```
2. 模型识别到 `@atoms/skills/.../SKILL.md` 引用
3. 模型主动调用 `ReadFile('atoms/skills/.../SKILL.md')` 读取技能手册（**注意**：工具参数中必须剥离 `@` 符号）
4. 模型根据技能手册中的 Workflow 和 SOP 执行任务
5. **记忆内化**：一旦读取过，在同一 Thread 内不再重复读取，直接使用历史记忆

**优势**：
- ✅ **零额外工具**：复用现有的 `ReadFile` 工具，无需 `LoadSkill` / `ListSkills`
- ✅ **文件系统即数据库**：Skills 就是文件，可编辑、可版本控制、可备份
- ✅ **按需加载**：模型只在需要时读取，不占用初始上下文
- ✅ **完全透明**：用户可以直接查看和编辑 `SKILL.md` 文件
- ✅ **记忆优化**：通过"静态知识锁"机制避免重复读取，节省 token

#### 4.3.3 与 Prompt 系统的集成

**集成点**：
- **PLAN_PROTOCOL 模块**（`prompt_modules.py:96-99`）：包含"技能引用协议"，引导模型正确使用 Skills
- **TOOL_PROTOCOL 模块**（`prompt_modules.py:123-126`）：包含"严禁复读"规则，禁止对静态参考文件（包括 Skills）进行重复读取
- **EnvironmentModule**（`prompt_modules.py:38`）：说明 `@` 符号仅为前端 UI 装饰器，工具调用时必须剥离

**设计原则**：
- Skills 作为"静态知识"，通过 Prompt 引导模型主动读取，而非系统强制注入
- 通过"记忆检索优先"机制，鼓励模型利用历史记忆，避免重复读取
- 与 Plan 系统深度集成：Skill 的 Workflow 和 Plan 协议是历史最佳实践

#### 4.3.4 前端集成

前端 `ChatPage.tsx` 中的 `handleContextAction` 函数支持：
- 将 skill 别名（如 `analyze`）转换为完整路径 `atoms/skills/data-analysis/SKILL.md`
- 生成包含技能引用的结构化提示词（使用 `@atoms/skills/.../SKILL.md` 格式）
- 引导模型读取技能手册并执行

---

## 5. 架构设计总结

*   **第一性原理**：技能是上下文的动态特化。智能体不需要全知全能，只需要在处理当前步骤时，拥有该领域最顶级的"思维模型"。
*   **奥卡姆剃刀**：
    - **文件系统即数据库**：Skills 存储在文件系统中，无需额外的数据库或索引
    - **零额外工具**：复用现有的 `ReadFile` 工具，无需 `LoadSkill` / `ListSkills` 等专用工具
    - **Prompt 引导**：通过 Prompt 中的"技能引用协议"引导模型主动读取，无需复杂的路由机制
    - **删除一切不必要的中间层**：让模型直接根据语义选择最合适的工具（Skill也是一种高级工具）
*   **简洁与效率**：
    - 通过按需读取保持 System Prompt 的精炼，避免上下文污染和模型幻觉
    - 文件系统作为最长期的记忆，Skills 可编辑、可版本控制、可备份
    - 用户可以直接查看和修改 `SKILL.md`，完全透明和可控
