# ATOMS-Core 神经反射 (Hooks) 设计

## 1. 设计理念：系统级潜意识

Hooks 是 ATOMS-Core 的“神经反射系统”。就像人类不需要思考就能缩手避开火焰一样，ATOMS Agent 也应该具备不依赖 LLM 显式思考的自动化反应能力。

**Hooks 的三大价值**：
1.  **Safety (安全)**: 拦截危险操作，不依赖 LLM 的自觉。
2.  **Consistency (一致性)**: 强制执行 Lint、Format、Test，保证输出质量。
3.  **Automation (自动化)**: 自动维护副作用（如更新血缘、记录日志），减轻 LLM 负担。
4.  **Memory Distillation (记忆蒸馏)**: (New) 实时从操作流中提取 Insight，实现“边做边学”。

---

## 2. Hooks 生命周期 (Lifecycle)

我们定义了四个关键的 Hook 触发点：

### 2.1 `SessionStart` (会话启动)
*   **触发时机**: 用户开启新会话或重置上下文时。
*   **用途**:
    *   加载 `atoms.md` 到 System Prompt。
    *   读取 `git status` 告知 Agent 当前代码库状态。
    *   读取 `active_plan.json` 恢复未完成的任务。

### 2.2 `PreToolExecution` (工具执行前)
*   **触发时机**: LLM 发起 Tool Call，但 Tool 尚未执行时。
*   **用途**:
    *   **拦截**: 检查 `Bash` 命令是否包含 `rm -rf` 或敏感路径。
    *   **修正**: 自动修正错误的文件路径（如拼写错误）。
    *   **鉴权**: 检查是否具备操作该资源的权限。

### 2.3 `PostToolExecution` (工具执行后)
*   **触发时机**: Tool 执行完成，结果返回给 LLM 之前。
*   **用途**:
    *   **副作用处理**: 如果 `WriteFile` 修改了 Entity，自动运行 `lineage_tracker.py`。
    *   **记忆蒸馏**: (New) 分析 Tool 执行的 Input/Output，提取微观 Insight。
    *   **自动修正**: 如果 `Bash` 执行失败，尝试分析 stderr 并提供修复建议。
    *   **结果增强**: 对 JSON 输出进行格式化或摘要，节省 Token。

### 2.4 `StopSequence` (任务结束前)
*   **触发时机**: LLM 决定结束当前 Turn 或标记任务完成时。
*   **用途**:
    *   **质量门禁**: 强制运行 `lint` 或 `test`。
    *   **会话结晶**: (New) 触发记忆整理，将缓存的 Insight 归档为 Knowledge。

---

## 3. 配置化机制

Hooks 通过配置文件 (`.atoms/hooks.json`) 与 Python 脚本配合实现。

### 配置示例 (`.atoms/hooks.json`)

```json
{
  "hooks": {
    "PostToolExecution": [
      {
        "matcher": {
          "tool": "RunEngine",
          "status": "success"
        },
        "action": {
          "type": "run_script",
          "script": ".atoms/hooks/distill_insight.py"
        }
      }
    ],
    "StopSequence": [
      {
        "action": {
          "type": "run_script",
          "script": ".atoms/hooks/crystallize_session.py"
        }
      }
    ]
  }
}
```

---

## 4. 关键案例设计

### 案例 1: 自动化血缘追踪 (Auto Lineage)
*   **场景**: 开发者让 Agent "修改 AluminumIngot 实体的熔点属性"。
*   **流程**:
    1.  Agent 调用 `WriteFile` 修改 `models.py`。
    2.  `PostToolExecution` 匹配到 `.py` 修改。
    3.  触发 `.atoms/hooks/update_lineage.py`。
    4.  脚本解析 AST，发现 `AluminumIngot` 类变动，自动在 `lineage.db` 中插入一条 `Version change` 记录。
    5.  Agent 无需感知此过程，但资产库已自动更新。

### 案例 2: 严格质量门禁 (Quality Gate)
*   **场景**: Agent 完成代码修改，准备交付。
*   **流程**:
    1.  Agent 输出 "Task Completed".
    2.  `StopSequence` Hook 拦截。
    3.  运行 `ruff check .`。
    4.  发现未使用的 import。
    5.  Hook 返回: "Check failed: Unused import in `main.py`. Please fix before completing."
    6.  Agent 收到反馈，调用 `EditFile` 修复，再次尝试结束。

### 案例 3: 实时记忆蒸馏 (Real-time Distillation)
*   **场景**: Agent 执行了一次模型训练 `RunEngine(config="train_v1.yaml")` 并成功。
*   **流程**:
    1.  `PostToolExecution` 捕获到工具成功执行。
    2.  触发 `distill_insight.py`。
    3.  Hook 脚本提取配置中的关键超参（如 `lr=0.001`）和结果（`loss=0.15`）。
    4.  Hook 将一条 Insight 追加到 `.atoms/memory/stream/active_insight.md`:
        > "训练记录 [Time]: 使用配置 train_v1 (lr=0.001) 达到 loss=0.15。状态: 成功。"
    5.  这为 Agent 的短期记忆增加了一条“经验”。

### 案例 4: 会话结晶 (Session Crystallization)
*   **场景**: 用户说“这次任务完成了，效果不错”。
*   **流程**:
    1.  Agent 准备结束会话。
    2.  `StopSequence` 触发 `crystallize_session.py`。
    3.  Hook 读取 `active_insight.md`，并调用 LLM (Cheap Model) 进行总结。
    4.  LLM 生成一条结构化知识：“对于此类数据集，lr=0.001 优于 0.01。”
    5.  Hook 将此知识写入 `.atoms/memory/knowledge/system/hyperparams.md`。
    6.  清空 `active_insight.md`，准备下一次会话。
