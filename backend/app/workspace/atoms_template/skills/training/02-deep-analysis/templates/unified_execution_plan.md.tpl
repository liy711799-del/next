# 统一执行计划（Unified Plan，深层分析版：Workflow01-03）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：3 份报告 + 3 份脚本 = 6 个产出文件

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **任务类型**：${TASK_TYPE}
- **数据模态**：${MODALITY}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 前置依赖

- `products/reports/data_profile_report.md`（Phase 1 画像）
- `products/reports/schema_report.md`（Phase 1 Schema）
- `products/reports/quality_report.md`（Phase 1 质量）
- `products/data/train.csv`、`val.csv`、`test.csv`（Phase 1 切分）

## 2. 产物分区

- **lab/**：过程文件/脚本
  - `lab/scripts/`：可独立运行的分析脚本
- **products/**：最终交付报告

## 3. 本次将执行的 Workflows

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物 |
|------|----------|------|----------|---------------|
| 01 | `workflows/01-advanced-correlation-analysis.md` | 高级相关性分析 | Phase 1 完成 | `products/reports/correlation_report.md`<br/>`lab/scripts/correlation_analysis.py` |
| 02 | `workflows/02-multivariate-patterns.md` | 多变量模式/漂移/泄漏 | wf01 | `products/reports/pattern_report.md`<br/>`lab/scripts/multivariate_analysis.py` |
| 03 | `workflows/03-baseline-definition.md` | 基线模型与可学性 | wf02 | `products/reports/baseline_report.md`<br/>`lab/scripts/baseline_models.py` |

## 4. 产出物对照表

### 4.1 Workflow 01

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 01-1 | `products/reports/correlation_report.md` | Yes | `products/reports/correlation_report.md` | 相关性分析报告 |
| 01-2 | `lab/scripts/correlation_analysis.py` | Yes | `lab/scripts/correlation_analysis.py` | 相关性分析脚本 |

### 4.2 Workflow 02

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 02-1 | `products/reports/pattern_report.md` | Yes | `products/reports/pattern_report.md` | 多变量模式与泄漏报告 |
| 02-2 | `lab/scripts/multivariate_analysis.py` | Yes | `lab/scripts/multivariate_analysis.py` | 多变量分析脚本 |

### 4.3 Workflow 03

| 条目 | 产出物 | 本次是否产出 | 最终落点 | 备注 |
|------|--------|-------------|---------|------|
| 03-1 | `products/reports/baseline_report.md` | Yes | `products/reports/baseline_report.md` | 基线模型与可学性报告 |
| 03-2 | `lab/scripts/baseline_models.py` | Yes | `lab/scripts/baseline_models.py` | 基线模型训练脚本 |

## 5. 计划确认

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
