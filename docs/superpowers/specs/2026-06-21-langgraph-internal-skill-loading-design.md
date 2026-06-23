# LangGraph 内部 Skill 加载优化设计

## 背景与问题

小模型训练由前端“端到端训练”按钮启动，后端使用 LangGraph 按 Phase 1–9 推进。每个 Phase 已由 `PHASE_SKILL_MAP` 指定唯一 Skill，例如 Phase 2 对应 `deep-analysis`。

当前实现只把 `UseSkill('deep-analysis')` 写进一条自然语言消息，再交给通用聊天 Agent。模型会根据 Tier-0 外脑索引重新判断 Skill；由于训练子 Skill 不在该索引中，模型可能把 `deep-analysis` 替换成顶层 `data-analysis`。这使代码化编排退化为非确定性的模型路由。

## 目标

- LangGraph 节点确定性加载其配置的 Phase Skill，不允许模型重选 Skill。
- 继续复用现有 `UseSkill` 的解析和 SOP 加载语义。
- `UseSkill` 返回的 `SKILL.md` 内容进入该 Phase 的模型上下文。
- LangGraph 内部 Skill 加载和编排消息不显示为聊天工具卡；前端只展示当前阶段、功能说明、Layer 和等待状态。
- Phase 失败时停止推进并给出可诊断错误。
- 手动聊天的 Skill 索引、Skill Picker 和 `UseSkill` 使用方式保持不变。

## 非目标

- 不把 `training/*` 子 Skill 加入 Tier-0 外脑索引。
- 不改变手动聊天中的 Skill 自动匹配规则。
- 不重写 Phase Skill 的 SOP 内容。
- 不改变 Phase 6–8 的 LangGraph 分层循环和 LaunchPad interrupt/resume 协议。

## 核心设计

### 1. 共享 Skill 加载能力

从 `UseSkill` 现有运行时代码中提取无 UI 副作用的加载函数。输入为 `project_id`、`name` 和可选 `resource`，输出保持现有结构：

- `skill`
- `content`
- `resources`
- `plan_hint` / `plan_trigger`（手动聊天继续使用）

手动聊天的 `UseSkill` 工具继续调用该函数，并保留现有事件与工具卡。LangGraph 也调用同一函数，但使用内部执行模式，不发布普通工具事件。

### 2. Phase 节点确定参数

`PHASE_SKILL_MAP` 是 LangGraph 的内部事实源。节点进入时执行以下步骤：

1. 读取当前 Phase 对应的 Skill 名称。
2. 内部调用 `UseSkill` 加载该 Skill。
3. 加载失败时返回 `phase_skill_load_failed`，图进入 `handle_fail`。
4. 加载成功后，把 SOP 内容作为受信任的阶段上下文交给 Agent。
5. 不再向模型发送“请调用 `UseSkill(...)`”的自然语言请求。

模型接收到的是“已加载的 SOP + 阶段任务 + LangGraph state”，没有 Skill 选择权。

### 3. 上下文注入

内部加载结果作为隐藏的工具结果语义注入本阶段模型上下文。上下文必须明确包含：

- Phase ID、阶段名称和功能说明。
- 固定 Skill 名称。
- `SKILL.md` 正文。
- 可用子资源清单。
- 当前 Layer、上游产物指针和任务描述。

后续加载 workflow/template/checklist/reference 时，调用被限定在当前 Phase Skill 下：模型只提供 `resource`，不能更换 `name`。这样既保留渐进式加载，也不会重新发生 Skill 路由。

### 4. 内部可见性

LangGraph 内部 Skill 加载使用 `visibility=internal` 语义：

- 不发布普通 `tool_call_started`、`tool_call_result` 和 Skill 卡片事件。
- 不创建用户可见的“执行 Phase：UseSkill(...)”聊天气泡。
- 内部错误仍写入日志和 LangGraph state，便于诊断。
- 流水线只发布 `pipeline_*` 进度事件。

### 5. 阶段进度事件

`pipeline_phase_started` 和 `pipeline_phase_finished` 使用统一载荷：

```json
{
  "phase": "phase2_deep",
  "label": "深层分析",
  "description": "分析特征关系、数据泄漏、分布漂移并定义基线模型",
  "layer": 1,
  "status": "running"
}
```

前端进度区域展示阶段名称和功能说明。Phase 6–8 继续展示 Layer；Phase 8 等待期间继续展示 LaunchPad 等待状态。

## 数据流

```text
前端端到端训练按钮
  -> POST /pipeline/start
  -> LangGraph 进入 phaseN
  -> PHASE_SKILL_MAP 取得固定 Skill
  -> 内部 UseSkill 加载 SOP（不发 UI 工具事件）
  -> SOP 注入 Phase Agent 上下文
  -> Agent 执行当前 Phase
  -> 验证结果并更新 LangGraph state
  -> 发布 pipeline_phase_finished
  -> 进入下一节点或 handle_fail
```

## 错误处理

- Skill 不存在或不可读：阶段失败，错误码 `phase_skill_load_failed:<phase>:<skill>`。
- resource 越界或不存在：当前阶段失败，不回退到其他 Skill。
- Agent 尝试更换 Skill：内部 Phase 资源接口不接受 `name`，从接口层阻止。
- 阶段执行异常：沿用现有 `handle_fail` 分支和 termination reason。
- UI 事件发送失败：不影响 Skill 加载和阶段执行。

## 兼容性

- `UseSkill` 的公开工具 schema 和返回字段保持兼容。
- `resolve_skill_dir()` 继续支持顶层 Skill 和 `training/*` 嵌套 Skill。
- Tier-0 索引继续只展示顶层 Skill。
- 现有 LangGraph checkpoint state 保持 JSON 可序列化，不保存完整 SOP；恢复时重新确定性加载当前 Phase Skill。

## 测试设计

### 单元测试

- 共享加载函数能加载顶层与嵌套训练 Skill。
- Phase 1–9 映射的所有 Skill 均可解析。
- 内部模式不发布普通工具事件。
- 手动 `UseSkill` 仍发布原有事件并返回兼容结构。
- Phase resource loader 只能加载当前 Skill 的资源，不能传入其他 Skill 名称。

### 编排测试

- Phase 2 固定加载 `deep-analysis`，不会触发 `data-analysis`。
- Skill 加载失败时进入 `handle_fail`，不调用 Agent。
- Agent 收到的上下文包含正确 SOP、阶段说明和 Layer。
- checkpoint 恢复后重新加载相同 Phase Skill。

### 前端测试

- `pipeline_phase_started` 展示阶段名称和功能说明。
- LangGraph 内部加载不产生 Skill 卡片或编排聊天气泡。
- Layer 与 LaunchPad 等待状态保持现有行为。

## 验收标准

- 点击“端到端训练”后，Phase 1–9 均由图配置加载对应 Skill。
- Phase 2 的模型上下文包含 `deep-analysis` SOP，且运行记录中不出现替代的 `data-analysis`。
- 聊天界面只显示流水线阶段进度，不显示内部 `UseSkill` 工具卡。
- 手动聊天中的 Skill 选择与 `UseSkill` 行为无回归。
- 定向测试、编排测试和前端测试通过。
