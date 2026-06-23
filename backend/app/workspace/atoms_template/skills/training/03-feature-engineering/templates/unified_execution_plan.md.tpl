# 统一执行计划（Unified Plan，特征工程代码工厂版：Workflow01-03）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：5 份代码文件 + 1 份报告 + 策略卡片/配置文件 = **12+ 个产出文件**
> **注意**：本 Skill 不执行代码、不产出数据集，所有产出为代码资产（.py）和报告（.md）。

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **数据模态**：${MODALITY}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 输入数据

| 输入 | 路径 | 说明 |
|------|------|------|
| 数据画像报告 | `products/reports/data_profile_report.md` | Phase 1 产出 |
| Schema 审计报告 | `products/reports/schema_report.md` | Phase 1 产出 |
| 质量评估报告 | `products/reports/quality_report.md` | Phase 1 产出 |
| 切分计划 | `products/reports/data_split_plan.md` | Phase 1 产出 |
| 相关性报告 | `products/reports/correlation_report.md` | Phase 2 产出 |
| 模式/泄漏报告 | `products/reports/pattern_report.md` | Phase 2 产出 |
| 基线报告 | `products/reports/baseline_report.md` | Phase 2 产出 |

## 2. 产物分区（必须）

- **lab/**：过程文件/代码资产
  - `lab/scripts/`：特征工程实验代码（fe_e1.py, fe_e2.py, fe_e3.py）
  - `lab/strategies/`：策略卡片（cleaning_strategy.md, encoding_strategy.md, ...）
  - `lab/configs/`：策略配置表（YAML）
- **products/**：最终交付
  - `products/reports/fe_report.md`：特征工程实验报告

## 3. 本次将执行的 Workflows（顺序与原因）

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物 |
|------|----------|------|----------|---------------|
| 01 | `workflows/01-fe-strategy-design.md` | 设计清洗+编码+构造策略 + 生成代码片段 | 上游报告 | `lab/strategies/cleaning_strategy.md` + `encoding_scaling_strategy.md` + `construction_strategy.md`<br/>`lab/scripts/cleaning_snippets/` (5 个) + `encoding_scaling_snippets/` (5 个) + `construction_snippets/` (5 个) |
| 02 | `workflows/02-dim-reduction-and-selection.md` | 降维策略（可选）+ 特征选择策略 + 生成代码片段 | wf01 | `lab/strategies/dim_reduction_strategy.md` + `selection_strategy.md`<br/>`lab/scripts/dim_reduction_snippets/` (4 个) + `selection_snippets/` (5 个) |
| 03 | `workflows/03-code-assembly-and-report.md` | 组装 5 组完整实验代码 + 生成报告 | wf01-02 | `lab/scripts/fe_e1.py`~`fe_e5.py` (5 个)<br/>`products/reports/fe_report.md` |

## 4. 产出物对照表

### 4.1 Workflow 01（FE策略设计：清洗+编码+构造）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 01-1 | `lab/strategies/cleaning_strategy.md` | Yes | `lab/strategies/cleaning_strategy.md` | 5 组清洗策略卡片 |
| 01-2 | `lab/strategies/encoding_scaling_strategy.md` | Yes | `lab/strategies/encoding_scaling_strategy.md` | 5 组编码策略卡片 |
| 01-3 | `lab/strategies/construction_strategy.md` | Yes | `lab/strategies/construction_strategy.md` | 5 组构造策略卡片 |
| 01-4 | `lab/scripts/cleaning_snippets/` (5 个) | Yes | `lab/scripts/cleaning_snippets/` | e1~e5 清洗代码片段 |
| 01-5 | `lab/scripts/encoding_scaling_snippets/` (5 个) | Yes | `lab/scripts/encoding_scaling_snippets/` | e1~e5 编码/缩放代码片段 |
| 01-6 | `lab/scripts/construction_snippets/` (5 个) | Yes | `lab/scripts/construction_snippets/` | e1~e5 特征构造代码片段 |
| 01-7 | `lab/configs/cleaning_strategies.yaml` | Yes | `lab/configs/cleaning_strategies.yaml` | 清洗策略配置表 |
| 01-8 | `lab/configs/encoding_scaling_strategies.yaml` | Yes | `lab/configs/encoding_scaling_strategies.yaml` | 编码/缩放策略配置表 |
| 01-9 | `lab/configs/construction_strategies.yaml` | Yes | `lab/configs/construction_strategies.yaml` | 构造策略配置表 |

### 4.2 Workflow 02（降维与特征选择）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 02-1 | `lab/strategies/dim_reduction_strategy.md` | Yes/Skip | `lab/strategies/dim_reduction_strategy.md` | 降维策略卡片（可选） |
| 02-2 | `lab/strategies/selection_strategy.md` | Yes | `lab/strategies/selection_strategy.md` | 5 组选择策略卡片 |
| 02-3 | `lab/scripts/dim_reduction_snippets/` (4 个) | Yes/Skip | `lab/scripts/dim_reduction_snippets/` | e2~e5 降维代码片段 |
| 02-4 | `lab/scripts/selection_snippets/` (5 个) | Yes | `lab/scripts/selection_snippets/` | e1~e5 特征选择代码片段 |
| 02-5 | `lab/configs/dim_reduction_strategies.yaml` | Yes/Skip | `lab/configs/dim_reduction_strategies.yaml` | 降维策略配置表 |
| 02-6 | `lab/configs/selection_strategies.yaml` | Yes | `lab/configs/selection_strategies.yaml` | 选择策略配置表 |

### 4.3 Workflow 03（代码组装与报告）

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 03-1 | `lab/scripts/fe_e1.py` | Yes | `lab/scripts/fe_e1.py` | 实验 1 完整代码 |
| 03-2 | `lab/scripts/fe_e2.py` | Yes | `lab/scripts/fe_e2.py` | 实验 2 完整代码 |
| 03-3 | `lab/scripts/fe_e3.py` | Yes | `lab/scripts/fe_e3.py` | 实验 3 完整代码 |
| 03-4 | `lab/scripts/fe_e4.py` | Yes | `lab/scripts/fe_e4.py` | 实验 4 完整代码（模态特化） |
| 03-5 | `lab/scripts/fe_e5.py` | Yes | `lab/scripts/fe_e5.py` | 实验 5 完整代码（降维特化） |
| 03-6 | `products/reports/fe_report.md` | Yes | `products/reports/fe_report.md` | 特征工程报告（5 组对比） |

## 5. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
