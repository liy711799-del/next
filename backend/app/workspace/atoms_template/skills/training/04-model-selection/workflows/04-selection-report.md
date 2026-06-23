# Workflow 04: Selection Report Generation

> 汇总所有选型决策，生成完整的模型选型报告。

## 前置依赖

- `lab/reports/task_profile.md`（Workflow 01 任务画像）
- `lab/reports/candidate_models.md`（Workflow 02 候选模型清单）
- `products/configs/layer1_experiments.json`（Workflow 03 实验矩阵）

## 执行步骤

### Step 1: 报告内容组装

按以下结构生成 `products/reports/model_selection_report.md`：

#### 1. 任务判定

| 维度 | 值 | 对选型的影响 |
|------|----|-------------|
| 任务类型 | ${TASK_TYPE} | ${IMPACT1} |
| 数据模态 | ${MODALITY} | ${IMPACT2} |
| 样本数 N | ${N} | ${IMPACT3} |
| 原始特征数 p_raw | ${P_RAW} | ${IMPACT4} |
| 预期特征数范围 | [${P_MIN}, ${P_MAX}]（来自 fe_report.md） | 参考各实验组预期特征数 |
| 信号特性 | ${SIGNAL} | ${IMPACT5} |
| 可解释性需求 | ${EXPLAINABLE} | ${IMPACT6} |
| 计算资源 | ${COMPUTE} | ${IMPACT7} |
| 推理延迟 | ${LATENCY} | ${IMPACT8} |

#### 2. 候选模型及理由

**2.1 基线模型**

| 模型 | 选择理由 | 预期表现 |
|------|---------|---------|
| ${BASELINE1} | ${REASON1} | ${EXPECTED1} |

**2.2 主力候选模型**

| 模型 | 选择理由 | 预期优势 | 预期风险 |
|------|---------|---------|---------|
| ${MAIN1} | ${REASON1} | ${ADVANTAGE1} | ${RISK1} |

**2.3 探索性模型**

| 模型 | 选择理由 | 期望验证的假设 |
|------|---------|--------------|
| ${EXPLOR1} | ${REASON1} | ${HYPOTHESIS1} |

#### 3. 实验矩阵（Layer 1）

| 实验编号 | 模型 | 角色 | 关键超参 | 目的 | 通过条件 |
|---------|------|------|---------|------|---------|
| exp_001 | ${MODEL1} | 基线 | ${HPARAMS1} | ${PURPOSE1} | ${THRESHOLD1} |

#### 4. 排除模型及原因

| 模型 | 排除原因 | 关联约束 |
|------|---------|---------|
| ${EXCLUDED1} | ${REASON1} | ${CONSTRAINT1} |

### Step 2: 下一步规划

| 项目 | 值 |
|------|----|
| 候选模型数量 | ${N_CANDIDATES} |
| Layer 1 实验数 | ${N_L1_EXPS} |
| 预计总实验数（Layer 1-5） | ${N_TOTAL_EXPS} |
| 预计总计算时间 | ${EST_TIME} |
| 下一步 | 进入实验计划 skill（Skill 5） |

### Step 3: 报告输出

输出 `products/reports/model_selection_report.md`，包含以上全部内容。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 模型选型报告 | `products/reports/model_selection_report.md` | products |

## 闸门（Skill 完成确认）

本 workflow 完成后，Skill 04 全部 workflows 执行完毕：

- [ ] Workflow 01 (Task Profiling): 完成 ✓
- [ ] Workflow 02 (Model Matching): 完成 ✓
- [ ] Workflow 03 (Experiment Matrix): 完成 ✓
- [ ] Workflow 04 (Selection Report): 完成 ✓
- [ ] 候选模型数量在 3-6 个范围内
- [ ] 每个候选模型有选择理由（关联数据特征）
- [ ] 每个排除模型有排除原因（关联约束条件）
- [ ] Layer 1 实验矩阵已设计
- [ ] 选型报告已输出到 products/
- [ ] 已核对 `checklists/readiness_check.md` 全部项目
