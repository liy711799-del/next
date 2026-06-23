# 数据切分计划 (Data Split Plan)

> 本计划固化 train/val/test 切分策略。后续所有实验必须基于同一份切分。

**项目名称**: ${PROJECT_NAME}
**切分日期**: ${DATE}
**负责人**: ${OWNER}

---

## 1. 切分策略

| 策略项 | 值 |
|--------|---|
| **切分策略** | ${SPLIT_STRATEGY} |
| 任务类型 | ${TASK_TYPE} |
| 数据模态 | ${MODALITY} |
| **切分比例** | Train: ${TRAIN_PCT}% / Val: ${VAL_PCT}% / Test: ${TEST_PCT}% |
| **随机种子** | ${RANDOM_SEED} |
| 分层变量 | ${STRATIFY_VAR}（无则为"无"） |
| 分组变量（若适用） | ${GROUP_VAR} |

### 切分策略说明

${STRATEGY_DESCRIPTION}

## 2. 切分后验证

### 2.1 样本量

| 数据集 | 样本数 | 占比 |
|--------|--------|------|
| Train | ${TRAIN_N} | ${TRAIN_PCT}% |
| Val | ${VAL_N} | ${VAL_PCT}% |
| Test | ${TEST_N} | ${TEST_PCT}% |
| **总计** | ${TOTAL_N} | 100% |

### 2.2 Y 分布一致性

| 数据集 | Y 分布 | KS 统计量（vs Train） | P 值 |
|--------|--------|---------------------|------|
| Train | ${TRAIN_DIST} | - | - |
| Val | ${VAL_DIST} | ${KS_VAL} | ${P_VAL} |
| Test | ${TEST_DIST} | ${KS_TEST} | ${P_TEST} |

### 2.3 关键特征分布

| 特征 | 范围 | Train 均值 | Val 均值 | Test 均值 | 一致 |
|------|------|-----------|---------|----------|------|
| ${FEAT1} | ... | ${MEAN1} | ${MEAN2} | ${MEAN3} | Yes/No |

### 2.4 时序检查（若为时序数据）

| 数据集 | 时间范围 | 覆盖天数 |
|--------|---------|---------|
| Train | ${TRAIN_TIME} | ${TRAIN_DAYS} |
| Val | ${VAL_TIME} | ${VAL_DAYS} |
| Test | ${TEST_TIME} | ${TEST_DAYS} |

时间顺序验证：Train 早于 Val，Val 早于 Test：Yes/No

## 3. 数据文件路径

| 数据集 | 文件路径 | 行数 | 大小 |
|--------|---------|------|------|
| Train | ${TRAIN_PATH} | ${TRAIN_N} | ${TRAIN_SIZE} |
| Val | ${VAL_PATH} | ${VAL_N} | ${VAL_SIZE} |
| Test | ${TEST_PATH} | ${TEST_N} | ${TEST_SIZE} |

### 索引文件（若适用）

| 数据集 | 索引文件路径 |
|--------|-------------|
| Train | ${TRAIN_IDX_PATH} |
| Val | ${VAL_IDX_PATH} |
| Test | ${TEST_IDX_PATH} |

## 4. 切分脚本信息

- 脚本路径：`lab/scripts/data_split.py`
- 随机种子：${RANDOM_SEED}
- 可复现：Yes（相同种子下产出相同切分）

## 5. 风险提示

| 风险 | 级别 | 描述 | 建议 |
|------|------|------|------|
| ${RISK1} | 高/中/低 | ${DESC1} | ${SUGGESTION1} |

## 6. 可视化图表

| 图表名称 | 文件路径 | 说明 |
|---------|---------|------|
| train/val/test Y 分布对比图 | `lab/diagrams/04_target_distribution_split.png` | 各类别在三个集合中的占比对比 |
| 关键特征分布叠加图 | `lab/diagrams/04_feature_distribution_overlay.png` | Top-5 特征在 train/val/test 中的 KDE 叠加 |
| 样本量分布饼图 | `lab/diagrams/04_sample_size_split.png` | 三个集合的样本量占比 |

## 7. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${DATE} | ${CONFIRMER} | 通过/需返工 | ${NOTES} |
