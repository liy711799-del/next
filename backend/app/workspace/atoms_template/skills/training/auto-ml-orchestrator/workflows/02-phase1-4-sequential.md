# Workflow 2: Phase 1-4 顺序执行（数据 → 分析 → 特征 → 选型）

## 1. 目标
按顺序执行数据理解、深层分析、特征工程、模型选型四个 Phase。

## 2. 详细步骤

### Step 1: Phase 1 数据理解
1. 触发 data-understanding skill
2. 执行 Workflow 1-4（数据读取与画像 → Schema 审计与任务定义 → 质量评估 → 数据切分）
3. 退出条件检查：
   - [ ] `products/reports/data_profile_report.md` 已生成
   - [ ] `products/reports/schema_report.md` 已生成（含任务类型判定 + 基线策略）
   - [ ] `products/reports/quality_report.md` 已生成（含通过/不通过结论）
   - [ ] `products/reports/data_split_plan.md` 已生成
   - [ ] `products/data/train.csv`、`val.csv`、`test.csv` 已生成
4. 写入 checkpoint 到 `lab/.orchestrator_state.json`

### Step 2: Phase 2 深层分析
1. 触发 deep-analysis skill
2. 执行 Workflow 1-3（相关性分析 → 多变量模式 → 基线定义与可学性评分）
3. 退出条件检查：
   - [ ] `products/reports/correlation_report.md` 已生成
   - [ ] `products/reports/pattern_report.md` 已生成（含泄漏检测 + 分布偏移）
   - [ ] `products/reports/baseline_report.md` 已生成（含可学性评分）
   - [ ] 所有分析图已生成到 `lab/diagrams/`
4. 写入 checkpoint

### Step 3: Phase 3 特征工程（代码工厂，不执行代码）
1. 触发 feature-engineering skill
2. 执行 Workflow 1-6（清洗 → 编码缩放 → 特征构造 → 降维[可选] → 特征选择 → 实验代码组装）
3. 退出条件检查（注意：本 Phase 只产出策略代码 + 报告，**不产出 final_features_*.csv、不产出 pkl 管道**，最终特征数据集由 Phase 8 后端执行代码后才生成）：
   - [ ] `lab/scripts/fe_e1.py`、`fe_e2.py`…（3-5 组特征工程策略代码）已生成
   - [ ] `products/reports/fe_report.md` 已生成（含 3-5 组策略卡片、预期特征数、各组与上游报告的引用）
4. 写入 checkpoint

### Step 4: Phase 4 模型选型（含 DL 网络架构设计）
1. 触发 model-selection skill
2. 执行 Workflow 1-4（任务画像 → 模型匹配 → 实验矩阵 → 选型报告）；**Workflow 05（神经网络架构设计）为条件执行：当候选模型含 DL 模型（MLP/LSTM/TCN/Transformer/GCN/GAT 等）时必须执行**
3. 退出条件检查：
   - [ ] `lab/reports/task_profile.md` 已生成
   - [ ] `lab/reports/candidate_models.md` 已生成（3-6 个候选）
   - [ ] `products/configs/layer1_experiments.json` 已生成（Layer 1 实验矩阵）
   - [ ] `products/reports/model_selection_report.md` 已生成
   - [ ] **（条件，候选含 DL 时）** `lab/reports/architecture_spec.json` 已生成
   - [ ] **（条件，候选含 DL 时）** `lab/scripts/architecture_code_*.py` 已生成（每个 DL 模型一份），且模型选型报告已追加「深度学习架构详情」章节
4. 写入 checkpoint

## 3. 产出物
- Phase 1-4 的所有报告和配置
- 编排状态文件更新（completed_phases: [0,1,2,3,4]）

## 闸门（确认后进入下一 Workflow）
在进入 `workflows/03-phase5-experiment-planning.md` 前，必须确认本 workflow 产出无误。最少确认：
- **Phase 1 退出条件**：`products/reports/data_profile_report.md`、`products/reports/schema_report.md`、`products/reports/quality_report.md`、`products/reports/data_split_plan.md`、`products/data/train/val/test.csv` 均已生成，质量报告含通过/不通过结论。
- **Phase 2 退出条件**：`correlation_report.md`、`pattern_report.md`、`baseline_report.md` 均已生成，所有分析图已输出到 `lab/diagrams/`，可学性评分已完成。
- **Phase 3 退出条件**：`lab/scripts/fe_e1.py`…（3-5 组策略代码）、`products/reports/fe_report.md` 均已生成（不产出 final_features_*.csv / pkl 管道）。
- **Phase 4 退出条件**：`task_profile.md`、`candidate_models.md`（3-6 个候选）、`layer1_experiments.json`、`model_selection_report.md` 均已生成；若候选含 DL 模型，`architecture_spec.json` 与 `architecture_code_*.py` 也已生成。
- 编排状态文件已更新：`completed_phases: [0,1,2,3,4]`。
