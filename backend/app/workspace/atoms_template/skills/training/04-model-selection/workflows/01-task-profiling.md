# Workflow 01: Task Profiling & Constraint Analysis

> 综合前置报告的信息，构建完整的任务画像，为模型选型提供决策维度。

## 前置依赖

- `products/reports/fe_report.md`（Phase 3 特征工程报告，含 5 组实验策略卡片、预期特征数、模态信息）
- `products/data/train.csv`（Phase 1 切分的原始训练数据，用于浅层特征分析）
- `products/reports/baseline_report.md`（Phase 2 基线/可学性）
- `products/reports/correlation_report.md`（Phase 2 相关性）
- `products/reports/pattern_report.md`（Phase 2 多变量模式/泄漏）
- `products/reports/data_profile_report.md`（Phase 1 数据画像）

## 执行步骤

### Step 1: 读取前置报告并提取关键信息

从各报告中提取以下维度的信息：

| 维度 | 来源报告 | 提取内容 |
|------|---------|---------|
| 任务类型 | schema_report / baseline_report | 二分类/多分类/回归/聚类/异常检测 |
| 数据规模 | data_profile_report | 样本数 N、原始特征数 p_raw |
| 信号特性 | correlation_report + baseline_report | 线性主导/非线性主导/时序依赖/空间依赖 |
| 可学性评分 | baseline_report | 综合评分 + 5 个分项分数 |
| 类别平衡 | baseline_report + quality_report | 各类别样本占比 |
| 分布稳定性 | pattern_report | PSI 结果、漂移特征 |
| 实验组策略 | fe_report.md | 5 组实验的预期特征数、策略卡片、模态信息 |
| 预期特征数范围 | fe_report.md 策略卡片 | e1~e5 各组预计最终特征数 |

### Step 2: 任务画像构建

填写任务画像表：

| 维度 | 值 | 来源 | 对选型的影响 |
|------|----|------|-------------|
| 任务类型 | ${TASK_TYPE} | schema_report | 决定模型类别过滤 |
| 数据模态 | ${MODALITY} | data_profile_report | 决定模型类别过滤 |
| 样本数 N | ${N} | data_profile_report | 决定数据规模适配 |
| 原始特征数 p_raw | ${P_RAW} | data_profile_report | 高维时排除距离模型 |
| 预期特征数范围 | [${P_MIN}, ${P_MAX}] | fe_report.md 策略卡片 | 参考 e1~e5 预期特征数 |
| 信号特性 | ${SIGNAL} | correlation_report | 线性→偏好线性模型 |
| 可解释性需求 | ${EXPLAINABLE} | 用户要求/默认 | 高→排除黑盒 DL |
| 计算资源 | ${COMPUTE} | 用户提供/默认 | 无 GPU→排除大型 DL |
| 推理延迟要求 | ${LATENCY} | 用户要求/默认 | 低延迟→排除大模型 |
| 可学性综合评分 | ${SCORE} | baseline_report | < 40→简化模型集合 |

### Step 3: 约束条件分类

将约束分为硬性和软性两类：

| 约束 | 类型 | 描述 | 影响的模型 |
|------|------|------|-----------|
| ${CONSTRAINT1} | Hard/Soft | ${DESC1} | ${AFFECTED_MODELS1} |

**Hard 约束示例**：
- 无 GPU → 排除大型 Transformer
- 推理延迟 < 10ms → 排除深度模型
- 强可解释性要求 → 排除深度学习黑盒

**Soft 约束示例**：
- 偏好 CPU 友好 → 优先树模型
- 训练时间 < 1h → 限制实验规模
- 模型大小 < 100MB → 排除超大模型

### Step 4: 信号特性分析

根据 correlation_report 和 baseline_report 的结论，判断信号特性：

| 信号类型 | 判断依据 | 偏好模型类别 |
|---------|---------|-------------|
| 线性主导 | Pearson |MI| 差值小，基线 LR 表现好 | 线性模型（LR/Ridge/ElasticNet） |
| 非线性主导 | MI > |Pearson|，基线 LR 表现差 | 树模型/神经网络 |
| 时序依赖 | ACF/PACF 显著，滞后特征有效 | RNN/TCN/Transformer |
| 空间依赖 | 图结构特征有效 | GNN |
| 混合信号 | 多种信号并存 | 多模型类别对比 |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 任务画像 | `lab/reports/task_profile.md`（或写入统一报告） | lab |

## 闸门确认 (Gate Check)
- [ ] `lab/reports/task_profile.md` 已生成
- [ ] 任务画像表全部 10 个维度已填写（任务类型、数据模态、样本数 N、原始特征数 p_raw、预期特征数范围、信号特性、可解释性需求、计算资源、推理延迟要求、可学性综合评分）
- [ ] 约束条件已分类为 Hard/Soft 两类，每项关联了受影响的模型
- [ ] 信号特性分析已完成（线性主导/非线性主导/时序依赖/空间依赖/混合信号 已判定并关联了偏好模型类别）
- [ ] 可进入下一 Workflow
