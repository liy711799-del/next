# AutoML 编排器元知识 (AutoML Orchestrator Meta-Knowledge)

> 本文档提炼全流程自动化编排的专家级方法论，适用于任何从数据到模型的端到端 ML/DL 项目。

---

## 1. 核心理念

**"自动化不是跳过步骤，而是让每一步都可靠地自动执行"** — 编排器的价值不是"快"，而是"可靠地、可复现地、可中断恢复地完成全流程"。

### 三个基本原则
1. **严格顺序**：Phase 1-9 有严格的前后依赖，不能跳步
2. **断点续跑**：任何 Phase 中断后都能从断点恢复，不重跑已完成部分
3. **100% 可复现**：全流程的产物必须支持 100% 复现

---

## 2. Phase 依赖链思维

### 2.1 完整的 Phase 链路
```
Phase 1: 数据理解        →  确定任务类型、基线策略、数据质量
    ↓
Phase 2: 深层分析        →  量化可学性、排查泄漏、检测分布偏移
    ↓
Phase 3: 特征工程        →  多组 FE 策略代码生成（不执行代码）
    ↓
Phase 4: 模型选型        →  3-6 个候选模型 + DL 架构设计
    ↓
Phase 5: 实验计划        →  分层策略蓝图、超参空间、决策闸门
    ↓
Phase 6: 训练代码生成    →  按层生成 train.py + config.json
    ↓
Phase 7: 评估代码生成    →  按层生成 evaluate.py + shap_analysis.py
    ↓
Phase 8: Workflow 打包    →  按层打包为 LaunchPad package → 提交执行 → 收集产物
    ↓
Phase 9: 交付产物        →  训练报告 + 测试报告 + 模型卡片
```

### 2.2 为什么 Phase 6 和 Phase 7 可以逐层并行？
- 训练代码生成依赖：实验计划 + 特征工程报告
- 评估代码生成依赖：实验计划 + 训练代码
- 两者按层交替执行，同一层内先生成训练代码，再生成评估代码

### 2.3 为什么其他 Phase 不能并行？
- Phase 2 需要 Phase 1 的任务类型判定
- Phase 3 需要 Phase 2 的特征质量建议
- Phase 4 需要 Phase 2 的信号特性分析
- Phase 5 需要 Phase 3 的 FE 报告和 Phase 4 的模型选型报告
- Phase 8 需要 Phase 5 的实验计划 + Phase 6/7 的代码
- Phase 9 需要 Phase 8 的执行结果

---

## 3. 断点续跑思维

### 3.1 状态管理机制
- `lab/.orchestrator_state.json` 记录：
  - `completed_phases`: [1, 2, 3, ...]
  - `current_phase`: N
  - `current_layer`: N（当前执行层号）
  - `layers_completed`: [1, 2, ...]（已执行层号列表）
  - `status`: "running" / "completed" / "failed"
  - `started_at`: 时间戳
  - `completed_at`: 时间戳（完成时写入）

### 3.2 恢复逻辑
```
启动 → 检查状态文件
├── 不存在 → 从头开始（Phase 1）
├── 存在且 status=completed → 提示已完成，可选重跑
├── 存在且 status=running → 从下一个未完成 Phase 继续
└── 存在且 status=failed → 从失败 Phase 重试
```

### 3.3 层间循环的断点恢复
Phase 8（Workflow 打包提交）逐层执行时，`current_layer` 和 `layers_completed` 记录当前进度。中断后从 `current_layer + 1` 继续。

---

## 4. 全流程质量控制思维

### 4.1 每个 Phase 的退出条件
每个 Phase 完成后，编排器检查该 Phase 的退出条件：
- Phase 1：`data_profile_report.md`、`schema_report.md`、`quality_report.md`、`data_split_plan.md` 已生成
- Phase 2：`correlation_report.md`、`pattern_report.md`、`baseline_report.md` 已生成
- Phase 3：`fe_e1.py`~`fe_e5.py` 已生成，`fe_report.md` 已生成，未执行任何代码
- Phase 4：`task_profile.md`、`candidate_models.md`、`model_selection_report.md` 已生成
- Phase 5：`experiment_plan.json` + `experiment_plan.md` 已生成
- Phase 6：当前层所有 `train.py` + `config.json` 已生成
- Phase 7：当前层所有 `evaluate.py` + `shap_analysis.py` 已生成
- Phase 8：当前层 package 已提交，Job 终态，产物回写，`decision_result.json` 已读取
- Phase 9：训练报告、测试报告、模型卡片已生成，可复现性验证通过

### 4.2 失败处理策略
- 当前 Phase 失败 → 记录错误到状态文件
- **不停止全流程**：记录失败信息，通知用户
- **可选策略**：跳过失败 Phase（有风险）、重试、或等待用户干预

### 4.3 最终验证
- 验证数据 SHA256、代码 SHA256 一致性
- 验证复现命令可执行性
- 验证所有交付物存在且内容完整

---

## 5. 全流程总结报告思维

### 5.1 pipeline_execution_summary.md 的核心价值
- **全局视角**：一眼看完全流程执行情况
- **关键结论**：每个 Phase 的核心产出
- **问题追踪**：哪个 Phase 出了问题、什么原因
- **后续参考**：为下一次运行提供经验

### 5.2 必须包含的内容
- Phase 1-9 完成状态表（状态 + 耗时 + 关键产出）
- 各阶段关键结论
- 最终模型信息（类型 + 指标 + 可解释性）
- 产出物清单（逐项核对）
- 可复现性验证记录
- 局限性与后续建议

---

## 6. 专家级分析视角总结

### 6.1 可靠性意识
"自动化编排的价值不在于'跑得快'，而在于'跑得可靠' — 中断恢复比一次性跑完更重要"

### 6.2 全局意识
"编排器是全局视角 — 它不关心某个 Phase 的内部细节，只关心'这个 Phase 完成了吗？退出条件满足了吗？'"

### 6.3 容错意识
"任何一步都可能失败 — 编排器必须能优雅地处理失败，而不是崩溃"

### 6.4 复现意识
"全流程的最终产出必须支持 100% 复现 — 这是所有 Phase 的共同目标"

### 6.5 透明度意识
"状态文件是编排器的'黑匣子' — 任何时候用户都能知道'跑到哪了、哪一步失败了、为什么失败'"
