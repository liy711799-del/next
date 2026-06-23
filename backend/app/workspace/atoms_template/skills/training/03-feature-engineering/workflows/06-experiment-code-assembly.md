# Workflow 06: 实验代码组装与报告生成 (Experiment Code Assembly & Report Generation)

> 将 Workflow 01-05 设计的策略组合成完整可执行的 Python 代码文件，输出 5 组实验代码（fe_e1.py ~ fe_e5.py）和详细的特征工程报告。**不执行代码、不产出数据集**。

## 前置依赖

- `lab/scripts/cleaning_snippets/`（Workflow 01 清洗代码片段，5 个）
- `lab/scripts/encoding_scaling_snippets/`（Workflow 02 编码/缩放代码片段，5 个）
- `lab/scripts/construction_snippets/`（Workflow 03 特征构造代码片段，5 个）
- `lab/scripts/dim_reduction_snippets/`（Workflow 04 降维代码片段，4 个）
- `lab/scripts/selection_snippets/`（Workflow 05 特征选择代码片段，5 个）
- 所有策略卡片（lab/strategies/*.md）

## 执行步骤

### Step 1: 实验策略组合确认

汇总所有 workflow 的策略设计，确认每组实验的完整策略组合：

| 实验组 | 清洗策略 | 编码/缩放 | 特征构造 | 降维 | 特征选择 | 整体定位 |
|--------|---------|----------|---------|------|---------|---------|
| e1 | 保守 | OneHot + 不缩放 | 最小构造 | 不降维 | 宽松选择 | **Baseline**：最小改动 |
| e2 | 标准 | Target(CV) + StandardScaler | 中度构造 | PCA(≥95%) | 标准选择 | **Standard**：平衡策略 |
| e3 | 激进 | Embedding + MinMax+Power | 最大构造 | SVD/UMAP | 严格选择 | **Aggressive**：充分工程化 |
| **e4** | **模态专属** | **模态专属** | **模态专属** | **模态专属降维** | **模态专属选择** | **Modality**：按数据模态定制 |
| **e5** | **抗异常** | **Robust 统一** | **最小构造** | **PCA→UMAP 两阶段** | **最严格选择** | **Heavy-DimRed**：重降维特化 |

### Step 2: 组装完整实验代码

为每组实验生成完整的可执行 Python 代码文件。代码结构：

```python
"""
特征工程实验 e{N}：{EXPERIMENT_NAME}
==========================================
策略概述：
  清洗：{CLEANING_STRATEGY}
  编码/缩放：{ENCODING_SCALING_STRATEGY}
  构造：{CONSTRUCTION_STRATEGY}
  降维：{DIM_REDUCTION_STRATEGY}
  选择：{SELECTION_STRATEGY}
预期效果：{EXPECTED_OUTCOME}

依据：
  - quality_report: {QUALITY_REF}
  - correlation_report: {CORRELATION_REF}
  - pattern_report: {PATTERN_REF}
  - baseline_report: {BASELINE_REF}
"""

# ... 完整代码模板同前，包含 run() 入口函数 ...
```

### Step 3: 生成实验代码文件

将组装后的代码写入文件：

- `lab/scripts/fe_e1.py`（实验 1：保守策略 / Baseline）
- `lab/scripts/fe_e2.py`（实验 2：标准策略 / Standard）
- `lab/scripts/fe_e3.py`（实验 3：激进策略 / Aggressive）
- `lab/scripts/fe_e4.py`（实验 4：模态特化 / Modality-Specific）
- `lab/scripts/fe_e5.py`（实验 5：降维特化 / Heavy-DimRed）

### Step 4: 生成特征工程报告

将所有实验组的策略、预期效果、差异对比汇总到 `products/reports/fe_report.md`。

**报告结构**：

1. 实验概览（5 组实验的策略卡片对比）
2. 每组实验的详细策略说明（5 个环节逐一说明）
3. 策略差异对比表（5×5 矩阵）
4. 预期效果分析
5. 代码使用说明（如何运行每组实验代码）
6. 可视化图表（策略对比图、预期特征数变化图等）

### Step 5: 代码语法验证

对生成的每组实验代码执行语法检查：

| 检查项 | e1 | e2 | e3 | e4 | e5 |
|--------|----|----|----|----|----|
| Python 语法正确 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| import 完整 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| run() 函数存在 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| argparse 参数完整 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| 种子固化 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| Pipeline 使用 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |
| fit/transform 分离 | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail | Pass/Fail |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 实验代码 e1 | `lab/scripts/fe_e1.py` | lab |
| 实验代码 e2 | `lab/scripts/fe_e2.py` | lab |
| 实验代码 e3 | `lab/scripts/fe_e3.py` | lab |
| 实验代码 e4 | `lab/scripts/fe_e4.py` | lab |
| 实验代码 e5 | `lab/scripts/fe_e5.py` | lab |
| 特征工程报告 | `products/reports/fe_report.md` | products |
| 策略对比图 | `lab/diagrams/03_strategy_comparison.png` | lab |
| 预期特征数变化图 | `lab/diagrams/03_feature_count_comparison.png` | lab |

## 闸门（Skill 完成确认）

本 workflow 完成后，Skill 03 全部 workflows 执行完毕：

- [ ] Workflow 01 (清洗策略设计): 完成 ✓
- [ ] Workflow 02 (编码/缩放策略设计): 完成 ✓
- [ ] Workflow 03 (特征构造策略设计): 完成 ✓
- [ ] Workflow 04 (降维策略设计): 完成或跳过 ✓
- [ ] Workflow 05 (特征选择策略设计): 完成 ✓
- [ ] Workflow 06 (实验代码组装): 完成 ✓
- [ ] 5 组实验代码已生成（fe_e1.py ~ fe_e5.py）
- [ ] 代码语法验证全部通过
- [ ] 特征工程报告已输出到 products/
- [ ] **确认：未执行任何代码、未产出数据集**
- [ ] 已核对 `checklists/readiness_check.md` 全部项目
