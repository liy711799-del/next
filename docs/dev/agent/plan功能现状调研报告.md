# Plan功能现状调研报告

## 一、功能概述

Plan功能是Atoms-next系统中用于任务规划和进度跟踪的核心机制。它采用"混合状态规划协议"(Hybrid State Planning Protocol),将计划视为"高频更新的导航系统",而非一次性静态文档。

### 1.1 核心定位

- **Plan是run级共享工作记忆**: Plan作为run的外部化工作记忆,用于将"意图/进度"从模型脑内抽到事实源里(可回放)
- **单一活跃计划不变量**: 每个run同时最多只有**一个active plan**
- **DB-first存储**: Plan数据存储在`runs.current_step`字段中(JSON格式),通过事件总线(EventBus)进行SSE实时同步

### 1.2 设计理念

参考了Manus的上下文工程策略和planning-with-files项目的文件系统记忆模式:
- **文件系统作为外部记忆**: 重要信息写入数据库,不依赖上下文窗口
- **注意力操作**: 通过CheckPlan工具在决策前重读计划,将目标重新带入注意力窗口
- **证据驱动**: 物理证据(文件变更、脚本输出)是更新进度的唯一依据

---

## 二、后端实现

### 2.1 数据存储

#### 数据库Schema
```sql
-- runs表包含current_step字段
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  name TEXT NOT NULL,
  status TEXT NOT NULL,
  current_step TEXT,  -- Plan JSON存储在这里
  ...
);
```

#### Plan数据结构
Plan以JSON格式存储在`runs.current_step`中,结构如下:
```json
{
  "plan_id": "plan_08f0d11a73df",
  "title": "数据深度分析：精细化执行计划",
  "status": "active",  // active | finished | cancelled
  "created_at": "2026-01-14T13:48:19Z",
  "confirmed_at": "2026-01-14T13:50:00Z" | null,  // 用户确认执行的时间戳
  "finished_at": null,
  "summary": null,
  "replan_reason": null,  // 重规划原因(可选)
  "current_step_index": 1,  // 当前步骤索引(0-based)
  "steps": [
    {
      "step_id": "step_abc12345",
      "title": "步骤标题",
      "status": "pending" | "running" | "done",
      "description": "步骤描述(可选)",
      "done_criteria": "完成标准(可选)",
      "artifacts": ["产物1", "产物2"]  // 预计产物列表(可选)
    }
  ]
}
```

### 2.2 工具实现

Plan功能通过4个系统工具实现,位于`backend/app/agentbase/tools/runtime.py`:

#### 2.2.1 CreatePlan
**功能**: 创建新计划或进行大规模重规划(Re-plan)

**实现位置**: `runtime.py:1630-1717`

**关键逻辑**:
- 生成唯一`plan_id`: `plan_{uuid12}`
- 为每个步骤生成唯一`step_id`: `step_{uuid8}`
- 自动对齐`current_step_index`到第一个非done步骤
- **强制重置确认状态**: `confirmed_at = None`(触发HITL审批)
- 存储到`runs.current_step`
- 发布`plan_created`事件

**参数**:
- `title` (必需): 计划标题
- `steps` (必需): 步骤列表,每个步骤包含:
  - `title` (必需)
  - `status` (可选,默认pending)
  - `description` (可选)
  - `done_criteria` (可选)
  - `artifacts` (可选)
- `replan_reason` (可选): 重规划原因

**不变量**:
- 允许覆盖现有计划(OVERWRITING)
- 重规划时应在steps中包含已标记为done的步骤以继承进度

#### 2.2.2 UpdatePlan
**功能**: 运营性更新,用于标记进度或精化当前步骤细节

**实现位置**: `runtime.py:1719-1897`

**关键逻辑**:
- 从`runs.current_step`读取当前计划
- 支持通过`step_id`或`current_step_index`定位步骤
- **原子推进**: `advance=true`时,原子地将当前步标记为done并推进到下一步
- **状态一致性**: 确保最多只有一个running步骤
- 支持更新`done_criteria`和`artifacts`
- 支持`confirm=true`设置`confirmed_at`时间戳
- 支持`add_step`追加新步骤

**参数**:
- `plan_id` (可选): 计划ID,提供时会校验一致性
- `step_id` (可选): 要更新的步骤ID(优先使用)
- `status` (可选): pending | running | done
- `done_criteria` (可选): 精化完成标准
- `artifacts` (可选): 精化预计产物列表
- `confirm` (可选): 确认开始执行(设置confirmed_at)
- `advance` (可选): 原子推进到下一步
- `add_step` (可选): 追加新步骤

**定位优先级**:
1. `step_id` (最优先,最精确)
2. `current_step_index` (默认定位当前步骤)

#### 2.2.3 CheckPlan
**功能**: 读取当前active plan的完整状态

**实现位置**: `runtime.py:1899-1940`

**关键逻辑**:
- 从`runs.current_step`读取计划
- 返回精简版本(lean_plan)避免上下文膨胀:
  - 包含plan_id、title、status、current_step_index、steps_total
  - 仅包含当前步骤详情,不包含所有步骤的完整信息
- 支持`plan_id`参数进行一致性校验

**返回结构**:
```json
{
  "ok": true,
  "tool_name": "CheckPlan",
  "plan": {
    "plan_id": "...",
    "title": "...",
    "status": "active",
    "current_step_index": 1,
    "steps_total": 11,
    "confirmed_at": "...",
    "current_step": { ... }  // 仅当前步骤
  }
}
```

#### 2.2.4 FinishPlan
**功能**: 结束并卸载当前计划

**实现位置**: `runtime.py:1942-1998`

**关键逻辑**:
- 更新计划状态为`finished`或`cancelled`
- 设置`finished_at`时间戳
- **清除active plan**: `runs.current_step = None`
- 发布`plan_finished`事件(包含完整计划快照)
- 历史记录通过events表可回放

**参数**:
- `plan_id` (可选): 计划ID
- `summary` (可选): 任务完成总结
- `cancel` (可选): 是否取消计划(true时status=cancelled)

### 2.3 事件系统

Plan状态变更通过EventBus发布SSE事件,前端实时同步:

**事件类型**:
1. `plan_created`: 计划创建时
2. `plan_updated`: 计划更新时
3. `plan_finished`: 计划完成/取消时

**事件发布位置**:
- `CreatePlan`: `runtime.py:1693-1698`
- `UpdatePlan`: `runtime.py:1877-1882`
- `FinishPlan`: `runtime.py:1978-1983`

**事件payload**: 包含完整plan_data + message_id

### 2.4 Runner集成

**实现位置**: `backend/app/agentbase/runner.py`

#### 2.4.1 Soft Gating机制
**位置**: `runner.py:550-581`

当模型在同一轮次中调用`CreatePlan`且`confirmed_at`为空时:
- **停止执行**: 不继续执行同轮次的其他工具调用
- **等待确认**: 发布`waiting_for_plan_confirm`事件
- **目的**: 防止模型在用户未确认前就开始执行大量操作

```python
# 软确认门: CreatePlan后如果confirmed_at为空,停止执行
if name == "CreatePlan" and isinstance(result, dict) and result.get("ok") is True:
    run_rec2 = db_store.get_run(project_id=project_id, run_id=run_id)
    cur2 = run_rec2.get("current_step")
    if cur2:
        try:
            plan_data2 = json.loads(cur2)
            if plan_data2.get("confirmed_at") is None:
                # 停止执行,等待用户确认
                event_bus.publish(
                    kind="chat_message_end",
                    finish_reason="waiting_for_plan_confirm",
                    ...
                )
                return
        except Exception:
            pass
```

#### 2.4.2 上下文注入
**位置**: `backend/app/context/assembler.py` (推测)

Plan状态会注入到LLM的system prompt中,引导模型行为:
- 检测到active plan时,提示优先使用`CheckPlan`确认状态
- 提示使用`UpdatePlan`推进进度
- 除非用户明确要求,否则不要调用`CreatePlan`

### 2.5 CompactContext集成

**实现位置**: `runtime.py:1103-1129`

在上下文压缩时,Plan状态会被包含在summary中:
- 提取active_plan_summary(plan_id、title、status、current_step_index、steps_total)
- 生成plan_pointer指向当前计划
- 确保压缩后的上下文仍能引导模型使用CheckPlan

---

## 三、前端实现

### 3.1 数据模型

**位置**: `frontend/src/components/PlanStrip.tsx`

```typescript
export interface PlanStep {
  step_id: string
  title: string
  status: 'pending' | 'running' | 'done'
  description?: string
  done_criteria?: string
  artifacts?: string[]
}

export interface Plan {
  plan_id: string
  title: string
  status: 'active' | 'finished' | 'cancelled'
  steps: PlanStep[]
  current_step_index: number
  confirmed_at?: string | null
  summary?: string
}
```

### 3.2 数据规范化

**位置**: `frontend/src/utils/planSignature.ts`

**功能**:
1. **normalizePlan**: 将后端payload规范化为前端Plan类型
   - 处理类型转换和默认值
   - 规范化步骤状态
   - 处理confirmed_at的null/string转换

2. **computePlanSignature**: 计算计划签名(用于检测变更)
   - 使用FNV-1a哈希算法
   - 包含plan_id、status、current_step_index、confirmed_at、title、summary、steps等字段
   - 格式: `{plan_id}:{hash}`

### 3.3 状态管理

**位置**: `frontend/src/pages/ChatPage.tsx`

#### 3.3.1 初始化加载
**位置**: `ChatPage.tsx:1168-1213`

- 从`run.current_step`字段hydrate active plan
- 解析JSON并规范化
- 设置到`activePlan` state

#### 3.3.2 事件监听
**位置**: `ChatPage.tsx:1413-1420`

监听SSE事件流中的plan相关事件:
```typescript
if (kind === 'plan_created' || kind === 'plan_updated' || kind === 'plan_finished') {
  const planId = payload?.plan_id
  // 更新activePlan state
  if (kind === 'plan_finished' && planId) {
    // 计划完成时清除active plan
    setActivePlan(null)
  } else {
    // 创建或更新时,从payload构建plan对象
    const plan = normalizePlan(payload, activePlan?.title)
    setActivePlan(plan)
  }
}
```

### 3.4 UI组件

#### 3.4.1 PlanStrip
**位置**: `frontend/src/components/PlanStrip.tsx`

**功能**: 计划条带组件,显示在聊天界面顶部

**两种模式**:
1. **胶囊态(collapsed)**: 显示最小信息
   - Plan标签 + 标题 + 进度(x/y)
   
2. **展开态(expanded)**: 显示完整信息
   - Plan标签 + 标题
   - 进度统计(done/total)
   - 当前步骤状态
   - 当前步骤标题
   - 进度条

#### 3.4.2 PlanPanel
**位置**: `frontend/src/components/PlanPanel.tsx`

**功能**: 计划面板组件,显示在侧边栏

**显示内容**:
- 计划标题和状态
- 进度统计和百分比
- 步骤列表(可展开查看详情):
  - 步骤序号和标题
  - 步骤状态指示器
  - 当前步骤高亮
  - 步骤详情(description、done_criteria、artifacts)

#### 3.4.3 ContextShelf集成
**位置**: `frontend/src/components/ContextShelf.tsx`

Plan信息也会显示在ContextShelf中:
- CollapsedPlanRail: 折叠状态下的计划轨道
- 点击可展开查看完整计划

### 3.5 事件处理流程

```
SSE事件流
  ↓
ChatPage事件处理器
  ↓
检测plan_created/plan_updated/plan_finished
  ↓
normalizePlan规范化
  ↓
更新activePlan state
  ↓
PlanStrip/PlanPanel自动重新渲染
```

---

## 四、Prompt协议

### 4.1 Plan Protocol

**位置**: `backend/app/context/prompt_modules.py:80-107`

**核心规则**:

#### 1. 计划锁定与重绘限制
- **锁定机制**: 一旦通过`CreatePlan`确立任务地图,Plan进入"锁定状态"
- **严禁重绘**: 严禁在未完成当前计划前,因局部挫折就盲目调用`CreatePlan`覆盖
- **重绘条件**: 仅在用户明确要求放弃当前路径,或目标文件/环境发生灾难性变更导致原计划彻底失效时,方可重绘

#### 2. 授权、确认与连贯执行
- **授权归属**: 识别用户的NL确认意图("开始"、"可以"、"没问题"、"Go"等)
- **引导确认**: 在`CreatePlan`之后,应以询问句结束,引导用户对计划进行NL确认
- **连贯执行**: 一旦`confirmed_at`已设置且收到执行指令,必须保持高频、连贯的执行节奏
- **证据驱动**: 物理证据(文件变更、脚本输出)是更新进度的唯一依据

#### 3. 技能引用协议
- **静态知识锁**: `atoms/skills/`下的SKILL.md属于项目静态知识
- **记忆检索优先**: 如果Thread历史中看到过该文件的tool_result,视为已永久掌握其内容
- **手册优先**: Skill的Workflow和Plan协议是历史最佳实践,推进计划时应强烈参考

#### 4. 进度同步
- **节点同步**: 仅在步骤完成或必须停下时,简述进度:当前任务、x/y步完成、已产出成果、下一步攻坚点

### 4.2 执行协议(Legacy)

**位置**: `backend/app/context/prompts_legacy_2026_01_05.py:61-119`

**关键规则**:

#### 不变量(必须遵守)
- 每个run同时最多只有**一个active plan**
- 如果上下文里已经存在active plan: **禁止再次CreatePlan**,必须使用`UpdatePlan`推进/调整
- 只有当任务完成(或用户明确取消)时,才`FinishPlan`并结束该plan

#### 何时创建Plan
当且仅当任务显然需要3+步、并且当前没有active plan时:
- 用`CreatePlan`创建3–8步的精炼计划

#### 如何更新与执行Plan(单步执行原则)
1. **原则上禁止跳步**: 一次对话轮次原则上只处理**一个**实质性步骤
2. **状态即时更新**:
   - **进入步骤**: 在开始执行当前步骤的工具调用前,**必须先**调用`UpdatePlan`将该步骤标记为`running`
   - **完成步骤**: 当该步骤的工作已完成且符合`done_criteria`后,**必须立即**调用`UpdatePlan`将其标记为`done`,并将`current_step_index`指向下一个步骤
3. **定位准则**: **强烈优先**用`step_id`定位步骤

#### 计划执行算法
1. **先看事实源**: 先调用`CheckPlan(plan_id?)`获取完整计划与每个步骤状态
2. **先修复再执行**: 如果发现已完成却仍为pending/running的步骤,必须先用`UpdatePlan`逐个补标
3. **只推进一步**: 进入要执行的步骤前,先`UpdatePlan(status='running')`,完成验证后优先用`UpdatePlan(advance=true)`原子推进到下一步
4. **完成即结束**: 所有步骤完成后调用`FinishPlan(summary=...)`

#### 软确认门(Soft Gating)
- 当刚刚`CreatePlan`完成并且`confirmed_at`为空时: **停止立即执行大量工具调用**,用自然语言提示用户"请确认开始执行",并等待用户输入

---

## 五、工具定义

**位置**: `backend/app/agentbase/tools/registry.py:121-233`

### 5.1 CreatePlan工具定义
```python
{
    "name": "CreatePlan",
    "description": "创建新计划或进行大规模重规划(Re-plan)。调用此工具会重置计划确认状态,触发人工审批。重规划时请在steps中包含已标记为done的步骤以继承进度。",
    "parameters": {
        "title": {"type": "string", "description": "计划标题"},
        "replan_reason": {"type": "string", "description": "重规划原因(仅在覆盖现有计划时提供)"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "status": {"type": "string", "enum": ["pending", "running", "done"]},
                    "description": {"type": "string"},
                    "done_criteria": {"type": "string"},
                    "artifacts": {"type": "array", "items": {"type": "string"}}
                },
                "required": ["title"]
            }
        }
    },
    "required": ["title", "steps"]
}
```

### 5.2 UpdatePlan工具定义
```python
{
    "name": "UpdatePlan",
    "description": "运营性更新:标记进度或精化当前步骤细节。禁止用于重构计划结构。",
    "parameters": {
        "plan_id": {"type": "string", "description": "计划ID(可选)"},
        "step_id": {"type": "string", "description": "要更新的步骤ID(可选)"},
        "status": {"type": "string", "enum": ["pending", "running", "done"]},
        "done_criteria": {"type": "string"},
        "artifacts": {"type": "array", "items": {"type": "string"}},
        "confirm": {"type": "boolean", "description": "确认开始执行(可选;仅在计划尚未确认时使用)"},
        "advance": {"type": "boolean", "description": "原子推进(可选):将当前步标记为done,并推进到下一步(标记为running)。"},
        "add_step": {"type": "object", "description": "追加一个新步骤(可选)"}
    },
    "required": []
}
```

### 5.3 CheckPlan工具定义
```python
{
    "name": "CheckPlan",
    "description": "读取当前active plan的完整状态(steps/status/current_step_index/confirmed_at等)。默认读取当前run的active plan;可选传plan_id校验一致性。",
    "parameters": {
        "plan_id": {"type": "string", "description": "计划ID(可选;提供时会校验与当前active plan一致)"}
    },
    "required": []
}
```

### 5.4 FinishPlan工具定义
```python
{
    "name": "FinishPlan",
    "description": "结束并卸载当前计划(默认完成;也可取消)。",
    "parameters": {
        "plan_id": {"type": "string", "description": "计划ID(可选;缺省则完成当前active plan)"},
        "summary": {"type": "string", "description": "任务完成总结(可选)"},
        "cancel": {"type": "boolean", "description": "是否取消计划(可选;true时将status置为cancelled,并卸载该plan)"}
    },
    "required": []
}
```

---

## 六、测试覆盖

**位置**: `backend/tests/test_plan_tools_llm_driven.py`

### 6.1 测试用例

1. **test_check_plan_tool**: 测试CreatePlan -> CheckPlan流程
2. **test_create_plan**: 测试CreatePlan基本功能
3. **test_update_plan**: 测试UpdatePlan更新步骤状态
4. **test_update_plan_extended_fields**: 测试UpdatePlan更新done_criteria/artifacts
5. **test_confirm_execute_flag**: 测试UpdatePlan(confirm=true)设置confirmed_at
6. **test_finish_plan**: 测试FinishPlan清除active plan
7. **test_plan_persistence_single_active_plan**: 测试计划持久化和单一活跃计划不变量
8. **test_update_plan_advance**: 测试UpdatePlan(advance=true)原子推进
9. **test_create_plan_soft_gating_stops_same_turn_tools**: 测试软确认门机制

### 6.2 测试方法

- 使用真实HTTP请求测试后端API
- 依赖LLM遵循指令(带重试机制)
- 轮询`runs.current_step`等待计划创建/更新
- 验证消息历史中的tool_result

---

## 七、已知问题和限制

### 7.1 当前实现限制

1. **Plan历史不可直接查询**: 
   - 完成后的plan只存在于events表中,没有专门的plans表
   - 无法直接查询历史计划列表

2. **Plan步骤详情在CheckPlan中不完整**:
   - CheckPlan返回精简版本,只包含当前步骤详情
   - 需要完整步骤信息时,需要从`runs.current_step`读取

3. **重规划时的进度继承依赖LLM**:
   - 系统不自动继承已完成步骤
   - 需要LLM在重规划时手动在steps中包含已done的步骤

### 7.2 潜在问题

1. **并发安全**: 
   - 虽然run有锁机制,但Plan更新可能存在竞态条件
   - 多个工具调用同时更新Plan时可能丢失更新

2. **Plan大小限制**:
   - Plan存储在`runs.current_step`(TEXT字段),理论上无限制
   - 但过大的Plan可能影响上下文长度

3. **事件顺序**:
   - SSE事件可能乱序到达前端
   - 前端依赖plan_id和signature进行去重和合并

---

## 八、设计亮点

### 8.1 DB-first架构
- Plan数据存储在数据库,而非仅依赖上下文
- 支持跨会话持久化
- 支持事件回放

### 8.2 原子操作
- `UpdatePlan(advance=true)`提供原子推进机制
- 确保状态一致性(最多一个running步骤)

### 8.3 软确认门
- CreatePlan后等待用户确认,防止模型过早执行
- 提供更好的用户体验和控制

### 8.4 精简CheckPlan
- 返回精简版本避免上下文膨胀
- 只包含当前步骤详情,其他步骤仅统计信息

### 8.5 事件驱动同步
- 通过SSE实时同步Plan状态到前端
- 前端自动更新UI,无需轮询

---

## 九、未来演进方向

根据`docs/atoms_core/09-产品交互与UI升级计划（Crystal Flow）.md`:

### Stage 2规划(部分已实现)
- ✅ Plan对象化(DB-first + SSE) - **已实现**
- ✅ PlanTool(系统工具) - **已实现**
- ⏳ Skills Router/Loader - **待实现**
- ✅ Plan/Trace融合式UI - **部分实现**(PlanStrip已实现,完整融合待完善)

### 潜在改进方向

1. **Plan历史管理**:
   - 添加plans表存储历史计划
   - 支持查询和回看历史计划

2. **自动进度继承**:
   - 重规划时自动识别并继承已完成步骤
   - 减少LLM手动操作

3. **Plan模板**:
   - 支持保存和复用常用计划模板
   - 根据任务类型自动选择模板

4. **Plan分析**:
   - 统计计划执行效率
   - 识别常见失败模式
   - 优化计划生成策略

---

## 十、总结

Plan功能是Atoms-next系统的核心特性之一,实现了:

1. **持久化任务规划**: 通过DB存储和事件系统,实现跨会话的任务规划
2. **实时状态同步**: 通过SSE事件实现前后端实时同步
3. **LLM驱动**: 由LLM自主决定何时创建、更新、完成计划
4. **用户控制**: 通过软确认门和HITL机制,确保用户对计划执行的控制

当前实现已经相当完善,主要限制在于历史管理和自动进度继承方面。未来可以在此基础上进一步优化用户体验和系统能力。
