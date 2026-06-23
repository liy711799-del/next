# AutoML 编排器元知识 (AutoML Orchestrator Meta-Knowledge)

> 本文档提炼全流程自动化编排的专家级方法论，适用于任何从数据到模型的端到端 ML/DL 项目。

---

## 1. 核心理念

**"自动化不是跳过步骤，而是让每一步都可靠地自动执行"** — 编排器的价值不是"快"，而是"可靠地、可复现地、可中断恢复地完成全流程"。

### 三个基本原则
1. **严格顺序**：Phase 1-9 有严格的前后依赖，不能跳步。Phase 6-7-8 按层交错循环执行，下一层依赖上一层的执行结果。
2. **断点续跑**：任何 Phase 中断后都能从断点恢复，不重跑已完成部分（层间循环可从最后未通过的 layer 继续）
3. **100% 可复现**：全流程的产物必须支持 100% 复现

---

## 2. Phase 依赖链思维

### 2.1 完整的 Phase 链路
```
Phase 0: 依赖验证         →  平台预装 import 验证（禁止 pip install）
    ↓
Phase 1: 数据理解        →  确定任务类型、基线策略、数据质量
    ↓
Phase 2: 深层分析        →  量化可学性、排查泄漏、检测分布偏移
    ↓
Phase 3: 特征工程        →  多组策略设计 + 代码生成（fe_e*.py + fe_report.md，不执行）
    ↓
Phase 4: 模型选型        →  3-6 个候选模型 + Layer 1 实验矩阵 +（DL）架构代码
    ↓
Phase 5: 实验计划        →  分层策略蓝图 experiment_plan.json（不执行）
    ↓
┌─ Phase 6-7-8 层间循环（for each layer）──────────────────────┐
│  Phase 6: 训练代码     →  本层 train.py + config.json          │
│  Phase 7: 评估代码     →  本层 evaluate/shap/uncertainty.py    │
│  Phase 8: 打包提交执行 →  提交 LaunchPad 执行 → 收集 → 层间决策 │
│  decision pass → 下一层；fail_retry → 重试；terminate → 终止   │
└──────────────────────────────────────────────────────────────┘
    ↓
Phase 9: 交付物生成      →  训练报告 + 测试报告 + 模型卡片 + 复现验证
```

### 2.2 为什么 Phase 6-7-8 必须按层交错、不能并行、不能一次性生成？
- 采用"逐步缩小搜索空间"的分层策略：下一层的固定配置来自上一层选出的最优结果
- 因此 Layer N+1 的训练/评估代码必须在 Layer N 执行完并做出决策后才能生成
- Phase 6（训练码）→ Phase 7（评估码）→ Phase 8（打包提交执行 + 决策）三者在同一层内严格串行，跨层也严格串行

### 2.3 为什么其他 Phase 不能并行？
- Phase 2 需要 Phase 1 的任务类型判定
- Phase 3 需要 Phase 2 的特征质量建议
- Phase 4 需要 Phase 2 的信号特性分析与 Phase 3 的预期特征数
- Phase 5 需要 Phase 3 的 FE 策略与 Phase 4 的候选模型/架构
- Phase 6/7 需要 Phase 5 的实验计划；Phase 8 需要 Phase 6/7 的代码
- Phase 9 需要 Phase 8 的实验执行结果

---

## 3. 环境准备思维

### 3.1 依赖验证策略
- **平台已全量预装**：Agent 镜像含组 A–F 全部 22 个包，Phase 0 仅做 import 验证
- **禁止 pip install**：缺包时记录到 `dependencies.md` 并提示运维重建镜像
- **分组覆盖**：核心基础 → 树模型 → 深度学习 → 时序 → 可解释性 → 聚类（均已预装）

### 3.2 环境就绪检查
- 数据文件存在且可读
- 目录结构正确（lab/ + products/）
- Python 版本兼容
- 随机种子策略已定义

---

## 4. 断点续跑思维

### 4.1 状态管理机制
- `lab/.orchestrator_state.json` 记录：
  - `completed_phases`: [0, 1, 2, ...]
  - `current_phase`: N
  - `status`: "running" / "completed" / "failed"
  - `started_at`: 时间戳
  - `completed_at`: 时间戳（完成时写入）

### 4.2 恢复逻辑
```
启动 → 检查状态文件
├── 不存在 → 从头开始（Phase 0）
├── 存在且 status=completed → 提示已完成，可选重跑
├── 存在且 status=running → 从下一个未完成 Phase 继续
└── 存在且 status=failed → 从失败 Phase 重试
```

### 4.3 依赖验证的例外
- Phase 0（依赖验证）如已完成，**不重复验证**
- 理由：重复验证浪费时间；平台预装版本稳定

---

## 5. 全流程质量控制思维

### 5.1 每个 Phase 的退出条件
每个 Phase 完成后，编排器检查该 Phase 的退出条件：
- Phase 1：`products/reports/data_profile_report.md` / `products/reports/schema_report.md` / `products/reports/quality_report.md` / `products/reports/data_split_plan.md` + `products/data/train|val|test.csv` 已生成，任务类型已判定
- Phase 2：`products/reports/correlation_report.md` / `products/reports/pattern_report.md` / `products/reports/baseline_report.md` 已生成，可学性评分已完成
- Phase 3：`lab/scripts/fe_e*.py`（3-5 组）+ `products/reports/fe_report.md` 已生成（不产出数据集/pkl）
- Phase 4：`task_profile.md` / `candidate_models.md` / `layer1_experiments.json` / `model_selection_report.md` 已生成，候选已确定；（DL）`architecture_spec.json` + `architecture_code_*.py` 已生成
- Phase 5：`experiment_plan.json` + `experiment_plan.md` 已生成，分层策略 + 决策闸门完整
- Phase 6（逐层）：本层 `exp_l*_*/train.py` + `config.json` 已生成
- Phase 7（逐层）：本层 `exp_l*_*/evaluate.py` + `shap_analysis.py` + `uncertainty_analysis.py` 已生成
- Phase 8（逐层）：本层已提交 LaunchPad 执行，`lab/experiments/{exp_id}/`（含 eval/）+ `layer_*_decision.json` 已回写，层间决策已产出
- Phase 9：所有交付物已生成 + 可复现性验证通过

### 5.2 失败处理策略
- 当前 Phase 失败 → 记录错误到状态文件
- **不停止全流程**：记录失败信息，通知用户
- **可选策略**：跳过失败 Phase（有风险）、重试、或等待用户干预

### 5.3 最终验证
- 读取 `references/reproducibility_check.md`
- 验证数据 SHA256、代码 SHA256 一致性
- 验证复现命令可执行性
- 验证所有交付物存在且内容完整

---

## 6. 全流程总结报告思维

### 6.1 pipeline_execution_summary.md 的核心价值
- **全局视角**：一眼看完全流程执行情况
- **关键结论**：每个 Phase 的核心产出
- **问题追踪**：哪个 Phase 出了问题、什么原因
- **后续参考**：为下一次运行提供经验

### 6.2 必须包含的内容
- Phase 0-9 完成状态表（状态 + 耗时 + 关键产出）
- 各阶段关键结论
- 最终模型信息（类型 + 指标 + 可解释性）
- 产出物清单（逐项核对）
- 可复现性验证记录
- 局限性与后续建议

---

## 7. 专家级分析视角总结

### 7.1 可靠性意识
"自动化编排的价值不在于'跑得快'，而在于'跑得可靠' — 中断恢复比一次性跑完更重要"

### 7.2 全局意识
"编排器是全局视角 — 它不关心某个 Phase 的内部细节，只关心'这个 Phase 完成了吗？退出条件满足了吗？'"

### 7.3 容错意识
"任何一步都可能失败 — 编排器必须能优雅地处理失败，而不是崩溃"

### 7.4 复现意识
"全流程的最终产出必须支持 100% 复现 — 这是所有 Phase 的共同目标"

### 7.5 透明度意识
"状态文件是编排器的'黑匣子' — 任何时候用户都能知道'跑到哪了、哪一步失败了、为什么失败'"
