# 统一执行计划（Unified Plan，数据理解版：Workflow01-04）

> **强制**：本 plan 覆盖本次任务将执行的**所有 workflows（仅限本 skill）**。执行第一个 workflow 前必须先让用户确认本 plan。
> **产物总数**：4 份报告 + 4 份脚本 + 3 份数据文件 = 11 个产出文件

## 0. 基本信息

- **项目名称**：${PROJECT_NAME}
- **数据描述**：${DATA_DESCRIPTION}
- **业务背景**：${BUSINESS_CONTEXT}
- **计划日期**：${DATE}
- **负责人**：${OWNER}

## 1. 输入数据

| 输入 | 路径 | 格式 | 大小 | 行数 | 列数 |
|------|------|------|------|------|------|
| 原始数据 | ${DATA_PATH} | ${FORMAT} | ${SIZE} | ${N_ROWS} | ${N_COLS} |
| X 字段描述 | ${X_DESC} | - | - | - | - |
| Y 字段描述 | ${Y_DESC} | - | - | - | - |

## 2. 产物分区（必须）

- **lab/**：过程文件/中间产物（脚本、探索性分析）
  - `lab/scripts/`：可独立运行的分析脚本
  - `lab/data_inventory.md`：数据源盘点清单
- **products/**：最终交付（报告、切分数据文件）

> **规则**：任何 workflow 的"强制产出物"必须在 plan 中写清楚最终落点。

## 3. 本次将执行的 Workflows（顺序与原因）

| 顺序 | workflow | 目的 | 前置依赖 | 主要强制产出物（文件） |
|------|----------|------|----------|------------------------|
| 01 | `workflows/01-data-loading-and-profiling.md` | 完成数据加载与统计画像 | 原始数据 | `lab/data_inventory.md`<br/>`lab/scripts/data_profiling.py`<br/>`products/reports/data_profile_report.md` |
| 02 | `workflows/02-schema-and-task-definition.md` | Schema 审计与任务类型判定 | wf01 | `products/reports/schema_report.md`<br/>`lab/scripts/schema_audit.py` |
| 03 | `workflows/03-quality-assessment.md` | 质量评估与异常检测 | wf02 | `products/reports/quality_report.md`<br/>`lab/scripts/quality_check.py` |
| 04 | `workflows/04-data-split.md` | 确定数据切分策略 | wf03 | `products/reports/data_split_plan.md`<br/>`products/data/train.csv`<br/>`products/data/val.csv`<br/>`products/data/test.csv`<br/>`lab/scripts/data_split.py` |

## 4. 产出物对照表

### 4.1 Workflow 01

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 01-1 | `lab/data_inventory.md` | Yes | `lab/data_inventory.md` | 数据源盘点清单 |
| 01-2 | `lab/scripts/data_profiling.py` | Yes | `lab/scripts/data_profiling.py` | 画像分析脚本 |
| 01-3 | `products/reports/data_profile_report.md` | Yes | `products/reports/data_profile_report.md` | 统计画像报告 |

### 4.2 Workflow 02

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 02-1 | `products/reports/schema_report.md` | Yes | `products/reports/schema_report.md` | Schema 审计报告 |
| 02-2 | `lab/scripts/schema_audit.py` | Yes | `lab/scripts/schema_audit.py` | Schema 审计脚本 |

### 4.3 Workflow 03

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 03-1 | `products/reports/quality_report.md` | Yes | `products/reports/quality_report.md` | 质量评估报告 |
| 03-2 | `lab/scripts/quality_check.py` | Yes | `lab/scripts/quality_check.py` | 质量检查脚本 |

### 4.4 Workflow 04

| 条目 | 来自 workflow 的产出物条目 | 本次是否产出 | 最终落点 | 备注 |
|------|---------------------------|--------------|---------|------|
| 04-1 | `products/reports/data_split_plan.md` | Yes | `products/reports/data_split_plan.md` | 切分策略报告 |
| 04-2 | `products/data/train.csv` | Yes | `products/data/train.csv` | 训练集 |
| 04-3 | `products/data/val.csv` | Yes | `products/data/val.csv` | 验证集 |
| 04-4 | `products/data/test.csv` | Yes | `products/data/test.csv` | 测试集 |
| 04-5 | `lab/scripts/data_split.py` | Yes | `lab/scripts/data_split.py` | 切分脚本 |

## 5. 计划确认（用户确认后才允许执行）

- [ ] 用户确认 plan（日期/确认人/备注）：${PLAN_APPROVAL}
