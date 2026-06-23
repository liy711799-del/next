# 10-NEXT 小而美 Agent 设计哲学

## 1. 核心判断

NEXT 不追求“工具最多、自动化最重、框架最复杂”的 Agent，而应成为一个**小内核、强状态、重证据、会收敛**的任务执行助手。

它的理想形态不是多智能体操作系统，也不是万物插件平台，而是：

- 像一位靠谱的高级工程搭档：先理解任务，再维护计划，再基于证据行动。
- 像一台稳定的加工机床：工具少但语义清楚，每次状态转移可追踪、可回放、可审批。
- 像一个工业建模外脑：知识沉淀在文档与资产里，而不是隐藏在不可解释的框架状态里。

## 2. 北极星

**让模型负责智能判断，让系统负责事实边界。**

系统不替模型写死业务决策，也不把 Agent 做成复杂图编排。系统只稳稳提供五类边界：

- **任务状态**：当前目标、计划、步骤、确认状态。
- **物理证据**：文件内容、命令输出、工具结果、审批记录。
- **行动边界**：workspace jail、审批、输入输出目录、写入策略。
- **上下文连续性**：turns/parts、Compact Summary、`atoms/` 外脑。
- **最小行动集**：读、搜、写、跑、看图、查网、计划、触发工作流。

## 3. 产品人格

NEXT 的产品人格是：**克制、准确、可托付**。

表现为：

- 不急着展示聪明，而是先确认事实。
- 不用复杂术语掩盖不确定性。
- 不为了继续执行而越权。
- 不因为工具失败就编造结果。
- 不每一步都打扰用户，但关键决策会停下。
- 做完会留下证据、产物和可复用经验。

## 4. 内核边界

Kernel 的职责应少而硬：

- 组装上下文。
- 维护计划。
- 执行工具。
- 记录证据。
- 控制权限。
- 压缩历史。

业务能力应沉淀在 `ATOMS.md`、`atoms/skills/`、`atoms/memory/`、`products/` 与 Workflow Package 中，而不是继续膨胀 Python runtime。

长期稳定性来自“核心不常变，知识常更新”。

```mermaid
flowchart TD
    user[User] --> missionOwner[MissionOwnerAgent]
    missionOwner --> planState[PlanState]
    missionOwner --> evidence[EvidenceLog]
    missionOwner --> toolKernel[SmallToolKernel]
    missionOwner --> externalBrain[AtomsExternalBrain]
    missionOwner --> products[Products]

    toolKernel --> fileOps[FileOps]
    toolKernel --> shellOps[ShellOps]
    toolKernel --> imageOps[ImageOps]
    toolKernel --> webOps[WebSearch]
    toolKernel --> workflowOps[WorkflowExecution]

    externalBrain --> constitution[ATOMS]
    externalBrain --> skills[Skills]
    externalBrain --> memory[Memory]
    externalBrain --> knowledge[Knowledge]

    planState --> currentStep[CurrentStep]
    evidence --> verification[Verification]
    workflowOps --> products
```

## 5. Plan 是导航系统，不是仪式

Plan 只服务两个目的：**防漂移、可接力**。

因此 Plan 不应变成冗长流程，也不应强迫所有小任务都先做复杂规划。理想策略：

- 简单问答：无需 Plan。
- 明确小修改：轻量 Plan 或隐式步骤即可。
- 多文件、多阶段、工业建模任务：必须 Plan。
- 用户确认后：Plan 驱动连续执行。
- 每步完成：必须有证据支撑。

Plan 的权威来自它能对齐目标、当前步骤和物理现实，而不是来自步骤数量。

## 6. 工具是状态转移算子

在 NEXT 中，工具不是“能力按钮”，而是状态转移算子。每个工具都应有清晰的输入、输出、副作用和审计痕迹。

工具设计应遵守：

- 每个工具只有一个清晰状态转移语义。
- 工具结果必须足够结构化，便于模型判断下一步。
- 写入、运行、触发工作流必须留下可审计痕迹。
- 不为了“方便”引入大而全工具。

复杂判断属于模型与 Skills，确定性动作属于 Tools。

## 7. 文档即代码，但文档需要分层治理

Doc-Centric 是 NEXT 的优势，但文档不是越多越好。每一层都必须有明确权威和生命周期：

- `ATOMS.md`：项目宪法，只放长期稳定原则。
- `atoms/knowledge/`：高密度领域知识，工程师维护，Agent 谨慎读取，不擅自写。
- `atoms/skills/`：可执行 SOP，供 Agent 按需加载。
- `atoms/memory/`：任务经验、边界条件、失败教训，可由 Agent 回写。
- `products/`：经过验证、具备交付价值的最终资产。

## 8. 连贯性来自外化状态

不要把长上下文当核心解法。模型上下文只是临时工作台，长期可靠性来自外化状态：

- Plan 当前步骤。
- turns/parts 可回放历史。
- Compact Summary。
- `atoms/` 外脑。
- `products/` 资产。
- 工具执行日志与审批记录。

任何重要信息都不能只存在于最近几轮对话中。

## 9. 审批是信任界面

审批不是阻碍，而是用户与 Agent 之间的信任界面。

默认策略应保守：

- 用户能看懂将改变什么。
- 拒绝后 Agent 明确知道没有发生变更。
- 高频低风险操作可以未来分级授权。
- 高风险写入、命令执行、任务重规划必须可审计。

## 10. Workflow 承接确定性复杂度

对于确定性强、步骤长、可复用的工业处理任务，应沉淀为 Workflow Package，再由 `TriggerWorkflow` 执行。

Agent loop 负责探索、建模、修复、编排；Workflow 负责稳定批处理。这避免 Agent 在长脚本、长数据转换、长计算中反复消耗上下文，也符合“小内核 + 外化资产”的原则。

## 11. 不应该成为什么

NEXT 应避免以下方向：

- **不要成为工具百货商店**：每遇到一个格式或平台就加一个工具，会稀释内核边界。
- **不要成为复杂多 Agent 框架**：当前阶段更需要一个可靠 Mission Owner，而不是不透明的 Agent 群。
- **不要成为 Prompt 堆叠系统**：Prompt 应越来越短、越来越原则化，细节进入 Skills。
- **不要成为全自动黑箱**：工业建模任务需要可审计、可解释、可回滚。
- **不要把 memory 当垃圾桶**：任务进度、临时结论、半成品不应长期污染外脑。

## 12. 设计原则清单

1. **少即是稳**：系统工具只保留原子能力，复杂流程进入 Skill/Workflow。
2. **状态外化**：任何长期事实都必须落在 Plan、DB、`atoms/` 或 `products/` 中。
3. **证据闭环**：没有文件、命令、工具结果，就不能宣称完成。
4. **用户授权清晰**：高风险动作默认审批，拒绝就是事实。
5. **模型优先判断**：不要用框架替模型做业务推理，只提供边界和证据。
6. **文档分层治理**：不同文档层有不同权威、写入权限和生命周期。
7. **工作流沉淀确定性**：重复、长耗时、批处理逻辑应从 Agent loop 下沉到 Workflow。
8. **上下文可压缩**：重要信息必须可从事实源重建。
9. **失败可恢复**：失败结果必须结构化，下一步能修复或停下。
10. **交付可审计**：最终产物应能追溯输入、脚本、工具调用和验证结果。

## 13. 一句话结论

NEXT 应该是一个**以 Plan 为脊柱、以证据为血液、以 Markdown 为知识外脑、以少量原子工具为手脚**的稳定 Agent。它不靠堆功能显得强，而靠每一次行动都可解释、可确认、可恢复、可沉淀，长期变得可信。
