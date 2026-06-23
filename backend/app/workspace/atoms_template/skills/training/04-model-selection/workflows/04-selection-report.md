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

### Step 3: 报告输出（需处理与 WF05 的衔接）

> **WF04/WF05 衔接规则**：`products/reports/model_selection_report.md` 是 WF04 和 WF05 的共享文件。WF05 需要向该文件追加"DL 架构详情"章节。为避免竞态，按以下规则处理：

**情况 A：候选模型中不含 DL 模型（WF05 不执行）**
- WF04 直接输出完整的 `products/reports/model_selection_report.md`，包含 Step 1.1-1.4 全部内容。

**情况 B：候选模型中包含 DL 模型（WF05 需执行）**
- WF04 输出 `products/reports/model_selection_report.md` 时，在报告末尾追加占位标记：
  ```markdown
  ---
  ## 7. 深度学习架构详情
  
  > ⏳ 等待 WF05（neural-architecture-design）完成后追加。
  ```
- WF05 执行时读取该文件，替换占位标记为实际 DL 架构内容。
- WF05 完成后，报告中包含完整的 Step 1.1-1.4 + DL 架构章节。

**执行顺序强制**：WF04 必须在 WF05 之前执行（若 WF05 需要执行）。禁止 WF05 先于 WF04 输出报告。

输出 `products/reports/model_selection_report.md`，包含以上全部内容。

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 模型选型报告 | `products/reports/model_selection_report.md` | products |

## 闸门确认 (Gate Check)
- [ ] `products/reports/model_selection_report.md` 已生成
- [ ] 报告包含 4 个必需章节：任务判定（9 个维度+选型影响）、候选模型及理由（基线/主力/探索分组）、实验矩阵 Layer 1（含通过条件）、排除模型及原因
- [ ] 下一步规划已填写（候选模型数、Layer 1 实验数、预计总实验数、预计总计算时间、下一步指向 Skill 5）
- [ ] 若候选含 DL 模型：已追加 WF05 占位标记 `## 7. 深度学习架构详情`；若不含 DL：报告直接完结
- [ ] WF04/WF05 衔接规则已遵守（WF04 在 WF05 之前执行，禁止 WF05 先输出报告）
- [ ] 可进入下一 Workflow
