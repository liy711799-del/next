# 特征工程实验报告 (Feature Engineering Experiment Report)

> 本报告基于上游分析报告（数据画像/质量/相关性/基线）设计，包含 5 组特征工程实验策略对比。所有实验代码作为资产输出到 `lab/scripts/` 目录，由后端工程执行。

**项目名称**: ${PROJECT_NAME}
**任务类型**: ${TASK_TYPE}
**数据模态**: ${MODALITY}
**报告日期**: ${DATE}
**负责人**: ${OWNER}

---

## 1. 实验概览

### 1.1 实验组策略卡片

| 策略环节 | e1 保守 | e2 标准 | e3 激进 | e4 模态特化 | e5 降维特化 |
|---------|---------|---------|---------|------------|------------|
| **清洗** | ${E1_CLEAN} | ${E2_CLEAN} | ${E3_CLEAN} | ${E4_CLEAN} | ${E5_CLEAN} |
| **编码/缩放** | ${E1_ENC} | ${E2_ENC} | ${E3_ENC} | ${E4_ENC} | ${E5_ENC} |
| **特征构造** | ${E1_CONST} | ${E2_CONST} | ${E3_CONST} | ${E4_CONST} | ${E5_CONST} |
| **降维** | ${E1_DIM} | ${E2_DIM} | ${E3_DIM} | ${E4_DIM} | ${E5_DIM} |
| **特征选择** | ${E1_SEL} | ${E2_SEL} | ${E3_SEL} | ${E4_SEL} | ${E5_SEL} |
| **整体定位** | Baseline | Standard | Aggressive | Modality | Heavy-DimRed |
| **预期特征数** | ${E1_N} | ${E2_N} | ${E3_N} | ${E4_N} | ${E5_N} |

### 1.2 实验设计依据

| 上游报告 | 引用发现 | 影响的实验组 |
|---------|---------|-------------|
| quality_report | ${QUALITY_FINDING} | e1/e2/e3/e4/e5 |
| correlation_report | ${CORR_FINDING} | e2/e3/e4/e5 |
| pattern_report | ${PATTERN_FINDING} | e2/e3/e4/e5 |
| baseline_report | ${BASELINE_FINDING} | e1/e2/e3/e4/e5 |

## 2. 各组实验详细策略

### 2.1 实验 e1：保守策略（Baseline）

**定位**：最小化数据修改，保留原始信息，适合鲁棒模型（如树模型）。

| 环节 | 策略 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 清洗 | ${E1_CLEAN_DETAIL} | ${E1_CLEAN_PARAM} | ${E1_CLEAN_EFFECT} | ${E1_CLEAN_REF} |
| 编码/缩放 | ${E1_ENC_DETAIL} | ${E1_ENC_PARAM} | ${E1_ENC_EFFECT} | ${E1_ENC_REF} |
| 构造 | ${E1_CONST_DETAIL} | ${E1_CONST_PARAM} | ${E1_CONST_EFFECT} | ${E1_CONST_REF} |
| 降维 | 不降维 | - | 保留全部信息 | 保守策略 |
| 选择 | ${E1_SEL_DETAIL} | ${E1_SEL_PARAM} | ${E1_SEL_EFFECT} | ${E1_SEL_REF} |

### 2.2 实验 e2：标准策略（Standard）

**定位**：平衡修复与保留，适合大多数模型。

| 环节 | 策略 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 清洗 | ${E2_CLEAN_DETAIL} | ${E2_CLEAN_PARAM} | ${E2_CLEAN_EFFECT} | ${E2_CLEAN_REF} |
| 编码/缩放 | ${E2_ENC_DETAIL} | ${E2_ENC_PARAM} | ${E2_ENC_EFFECT} | ${E2_ENC_REF} |
| 构造 | ${E2_CONST_DETAIL} | ${E2_CONST_PARAM} | ${E2_CONST_EFFECT} | ${E2_CONST_REF} |
| 降维 | ${E2_DIM_DETAIL} | ${E2_DIM_PARAM} | ${E2_DIM_EFFECT} | ${E2_DIM_REF} |
| 选择 | ${E2_SEL_DETAIL} | ${E2_SEL_PARAM} | ${E2_SEL_EFFECT} | ${E2_SEL_REF} |

### 2.3 实验 e3：激进策略（Aggressive）

**定位**：充分工程化，最大化信息提取，适合线性/距离模型。

| 环节 | 策略 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 清洗 | ${E3_CLEAN_DETAIL} | ${E3_CLEAN_PARAM} | ${E3_CLEAN_EFFECT} | ${E3_CLEAN_REF} |
| 编码/缩放 | ${E3_ENC_DETAIL} | ${E3_ENC_PARAM} | ${E3_ENC_EFFECT} | ${E3_ENC_REF} |
| 构造 | ${E3_CONST_DETAIL} | ${E3_CONST_PARAM} | ${E3_CONST_EFFECT} | ${E3_CONST_REF} |
| 降维 | ${E3_DIM_DETAIL} | ${E3_DIM_PARAM} | ${E3_DIM_EFFECT} | ${E3_DIM_REF} |
| 选择 | ${E3_SEL_DETAIL} | ${E3_SEL_PARAM} | ${E3_SEL_EFFECT} | ${E3_SEL_REF} |

### 2.4 实验 e4：模态特化（Modality-Specific）

**定位**：按数据模态（文本/时序/图）定制完整特征工程策略。

**数据模态**: ${MODALITY_TYPE}（文本 / 时序 / 图）

| 环节 | 策略 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 清洗 | ${E4_CLEAN_DETAIL} | ${E4_CLEAN_PARAM} | ${E4_CLEAN_EFFECT} | ${E4_CLEAN_REF} |
| 编码/缩放 | ${E4_ENC_DETAIL} | ${E4_ENC_PARAM} | ${E4_ENC_EFFECT} | ${E4_ENC_REF} |
| 构造 | ${E4_CONST_DETAIL} | ${E4_CONST_PARAM} | ${E4_CONST_EFFECT} | ${E4_CONST_REF} |
| 降维 | ${E4_DIM_DETAIL} | ${E4_DIM_PARAM} | ${E4_DIM_EFFECT} | ${E4_DIM_REF} |
| 选择 | ${E4_SEL_DETAIL} | ${E4_SEL_PARAM} | ${E4_SEL_EFFECT} | ${E4_SEL_REF} |

### 2.5 实验 e5：降维特化（Heavy-DimRed）

**定位**：针对超高维（p > 500, N/p < 5）场景，以重降维为核心的策略组合。

| 环节 | 策略 | 参数 | 预期效果 | 依据 |
|------|------|------|---------|------|
| 清洗 | ${E5_CLEAN_DETAIL} | ${E5_CLEAN_PARAM} | ${E5_CLEAN_EFFECT} | ${E5_CLEAN_REF} |
| 编码/缩放 | ${E5_ENC_DETAIL} | ${E5_ENC_PARAM} | ${E5_ENC_EFFECT} | ${E5_ENC_REF} |
| 构造 | ${E5_CONST_DETAIL} | ${E5_CONST_PARAM} | ${E5_CONST_EFFECT} | ${E5_CONST_REF} |
| 降维 | PCA(95%) → UMAP(10-20) 两阶段 | PCA → UMAP | 从高维降至 10-20 维 | 重降维特化 |
| 选择 | 最严格（VIF > 5 + \|r\|>0.8 + 3/4 投票） | ${E5_SEL_PARAM} | 保留最核心特征 | ${E5_SEL_REF} |

## 3. 策略差异对比

### 3.1 各环节差异矩阵

| 环节 | e1 vs e2 | e2 vs e3 | e1 vs e3 | e3 vs e4 | e4 vs e5 |
|------|---------|---------|---------|---------|---------|
| 清洗 | ${DIFF_CLEAN_12} | ${DIFF_CLEAN_23} | ${DIFF_CLEAN_13} | ${DIFF_CLEAN_34} | ${DIFF_CLEAN_45} |
| 编码/缩放 | ${DIFF_ENC_12} | ${DIFF_ENC_23} | ${DIFF_ENC_13} | ${DIFF_ENC_34} | ${DIFF_ENC_45} |
| 构造 | ${DIFF_CONST_12} | ${DIFF_CONST_23} | ${DIFF_CONST_13} | ${DIFF_CONST_34} | ${DIFF_CONST_45} |
| 降维 | ${DIFF_DIM_12} | ${DIFF_DIM_23} | ${DIFF_DIM_13} | ${DIFF_DIM_34} | ${DIFF_DIM_45} |
| 选择 | ${DIFF_SEL_12} | ${DIFF_SEL_23} | ${DIFF_SEL_13} | ${DIFF_SEL_34} | ${DIFF_SEL_45} |

### 3.2 预期效果对比

| 指标 | e1 | e2 | e3 | e4 | e5 | 说明 |
|------|----|----|----|----|----|------|
| 最终特征数 | ${E1_N} | ${E2_N} | ${E3_N} | ${E4_N} | ${E5_N} | 选择后特征数 |
| 代码执行时间（预计） | ${E1_TIME} | ${E2_TIME} | ${E3_TIME} | ${E4_TIME} | ${E5_TIME} | 估计运行时间 |
| 预期模型性能 | ${E1_PERF} | ${E2_PERF} | ${E3_PERF} | ${E4_PERF} | ${E5_PERF} | 基于策略复杂度估计 |
| 过拟合风险 | 低 | 中 | 高 | 中 | 低 | e5 降维后风险最低 |
| 适用场景 | 树模型 | 大多数模型 | 线性/距离模型 | ${MODALITY_TYPE} | 超高维数据 | - |

## 4. 可视化图表

| 图表名称 | 文件路径 | 说明 |
|---------|---------|------|
| 策略对比图 | `lab/diagrams/03_strategy_comparison.png` | 5 个环节的策略差异雷达图（5 组对比） |
| 预期特征数变化图 | `lab/diagrams/03_feature_count_comparison.png` | 从原始到最终各环节特征数变化堆叠图（5 组） |

## 5. 代码使用说明

### 5.1 文件位置

| 实验组 | 代码文件 | 说明 | 触发条件 |
|--------|---------|------|---------|
| e1（保守） | `lab/scripts/fe_e1.py` | 最小改动策略 | 始终执行 |
| e2（标准） | `lab/scripts/fe_e2.py` | 平衡策略 | 始终执行 |
| e3（激进） | `lab/scripts/fe_e3.py` | 充分工程化策略 | 始终执行 |
| e4（模态特化） | `lab/scripts/fe_e4.py` | 按数据模态定制 | 非表格模态时执行 |
| e5（降维特化） | `lab/scripts/fe_e5.py` | 重降维特化 | p > 500 或 N/p < 5 时执行 |

### 5.2 运行方式

```bash
# 基础实验组（e1-e3）：始终执行
python lab/scripts/fe_e1.py --data-dir products/data --output-dir lab/data/fe_e1 --seed 42
python lab/scripts/fe_e2.py --data-dir products/data --output-dir lab/data/fe_e2 --seed 42
python lab/scripts/fe_e3.py --data-dir products/data --output-dir lab/data/fe_e3 --seed 42

# 模态特化组（e4）：非表格模态时执行
python lab/scripts/fe_e4.py --data-dir products/data --output-dir lab/data/fe_e4 --seed 42

# 降维特化组（e5）：超高维时执行
python lab/scripts/fe_e5.py --data-dir products/data --output-dir lab/data/fe_e5 --seed 42
```

### 5.3 输出文件

每组实验运行后输出：
- `{output_dir}/fe_e{N}_train.csv`：处理后的训练数据
- `{output_dir}/fe_e{N}_val.csv`：处理后的验证数据
- `{output_dir}/fe_e{N}_test.csv`：处理后的测试数据
- `{output_dir}/fe_e{N}_features.json`：最终特征名列表
- `{output_dir}/fe_e{N}_pipeline.pkl`：完整特征工程 pipeline
- `{output_dir}/fe_e{N}_log.txt`：运行日志

### 5.4 代码质量验证

| 检查项 | e1 | e2 | e3 | e4 | e5 |
|--------|----|----|----|----|----|
| Python 语法正确 | ${E1_SYNTAX} | ${E2_SYNTAX} | ${E3_SYNTAX} | ${E4_SYNTAX} | ${E5_SYNTAX} |
| import 完整 | ${E1_IMPORT} | ${E2_IMPORT} | ${E3_IMPORT} | ${E4_IMPORT} | ${E5_IMPORT} |
| run() 函数存在 | ${E1_RUN} | ${E2_RUN} | ${E3_RUN} | ${E4_RUN} | ${E5_RUN} |
| 种子固化 | ${E1_SEED} | ${E2_SEED} | ${E3_SEED} | ${E4_SEED} | ${E5_SEED} |
| Pipeline 使用 | ${E1_PIPE} | ${E2_PIPE} | ${E3_PIPE} | ${E4_PIPE} | ${E5_PIPE} |
| fit/transform 分离 | ${E1_FIT} | ${E2_FIT} | ${E3_FIT} | ${E4_FIT} | ${E5_FIT} |

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${DATE} | ${CONFIRMER} | 通过/需返工 | ${NOTES} |
