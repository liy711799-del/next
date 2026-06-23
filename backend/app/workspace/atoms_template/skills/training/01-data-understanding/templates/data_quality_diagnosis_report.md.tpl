# 数据质量诊断报告 (Data Quality Diagnosis Report)

**项目**: ${PROJECT_NAME}
**数据文件**: ${DATA_FILE}
**分析日期**: ${DATE}
**数据范围**: ${DATA_RANGE}

---

## 1. 执行总览 (Executive Summary)

### 数据健康度评分
- **综合质量评分**: ${SCORE}/100
- **数据规模评级**: ${SCALE_RATING} (充足 / 勉强 / 不足)
- **建模就绪状态**: ${READINESS} (可直接建模 / 需清洗 / 需重采)

### 关键发现 (Top 3 Findings)
1. ${FINDING_1}
2. ${FINDING_2}
3. ${FINDING_3}

### 风险预警
- **致命问题**: ${FATAL_ISSUES} (阻止建模的问题)
- **严重问题**: ${SEVERE_ISSUES} (显著影响模型表现)
- **轻微问题**: ${MINOR_ISSUES} (可容忍但建议修复)

---

## 2. 数据现状扫描

### 2.1 基本概况
- **总行数**: ${ROW_COUNT}
- **总列数**: ${COL_COUNT}
- **内存占用**: ${MEMORY_USAGE}
- **缺失率**: ${MISSING_RATE}%
- **重复率**: ${DUPLICATE_RATE}%

### 2.2 关键实体识别
- **目标变量 (Y)**: ${TARGET_NAME}（类型: ${TARGET_TYPE}, 范围: ${TARGET_RANGE}）
- **特征变量 (X)**: ${FEATURE_COUNT} 个（数值 ${NUM_COUNT}, 类别 ${CAT_COUNT}, 时间 ${TIME_COUNT}）
- **时间维度**: ${TIME_DIMENSION}（起止: ${TIME_START} ~ ${TIME_END}, 频率: ${FREQUENCY}）
- **物理实体**: ${ENTITIES}

### 2.3 字段级诊断
| 字段 | 类型 | 缺失率 | 唯一值 | 偏度 | 异常值比例 | 质量判定 |
|:---|:---|:---|:---|:---|:---|:---|
| ${COL_1} | ${TYPE} | ${MISSING}% | ${UNIQUE} | ${SKEW} | ${OUTLIER}% | ${STATUS} |

---

## 3. 四维数据质量诊断

### 3.1 完整性框架 (Completeness)
- **缺失值模式**:
  - 完全随机缺失 (MCAR): ${MCAR_EVIDENCE}
  - 随机缺失 (MAR): ${MAR_EVIDENCE}
  - 非随机缺失 (MNAR): ${MNAR_EVIDENCE}
- **系统性缺失**: ${SYSTEMATIC_MISSING}
- **缺失热图**: 最高共缺失特征对 — `${COL_A}` + `${COL_B}` (${CO_MISSING_RATE}%)

### 3.2 一致性框架 (Consistency)
- **重复记录**: ${DUPLICATE_COUNT} 行（${DUPLICATE_RATE}%）
- **逻辑冲突**:
  - `${RULE_1}` 违反: ${VIOLATION_1_COUNT} 行
  - `${RULE_2}` 违反: ${VIOLATION_2_COUNT} 行
- **单位/量纲不一致**: ${UNIT_INCONSISTENCIES}
- **时间戳乱序**: ${OUT_OF_ORDER_COUNT} 行

### 3.3 准确性框架 (Accuracy)
- **离群值检测**（多方法交叉）:
  | 方法 | 检出异常数 | 占比 | 判定 |
  |:---|:---|:---|:---|
  | IQR (1.5×) | ${IQR_COUNT} | ${IQR_RATE}% | ${IQR_VERDICT} |
  | Z-Score (>3) | ${ZSCORE_COUNT} | ${ZSCORE_RATE}% | ${ZSCORE_VERDICT} |
  | IsolationForest | ${IFOREST_COUNT} | ${IFOREST_RATE}% | ${IFOREST_VERDICT} |
- **物理不可行值**: ${IMPOSSIBLE_VALUES}（如负数温度、>100% 的良率）
- **数据录入错误**: ${TYPO_COUNT}（如类别名拼写变异）

### 3.4 平衡性框架 (Balance)
- **分类任务类别分布**:
  | 类别 | 样本数 | 占比 | 判定 |
  |:---|:---|:---|:---|
  | ${CLASS_0} | ${N_0} | ${PCT_0}% | ${STATUS_0} |
  | ${CLASS_1} | ${N_1} | ${PCT_1}% | ${STATUS_1} |
- **不平衡比率**: ${IMBALANCE_RATIO}:1
- **时序数据覆盖度**: ${TEMPORAL_COVERAGE}（完整周期数: ${CYCLE_COUNT}）

---

## 4. 数据泄露排查 (Leakage Detection)

### 4.1 疑似泄露特征
| 特征 | 与 Y 的相关性 | 训练/测试 MI 差异 | 判定 |
|:---|:---|:---|:---|
| ${FEATURE_1} | r=${CORR_1} | MI_train=${MI_T1}, MI_test=${MI_S1} | ${VERDICT_1} |

### 4.2 排查逻辑
- **超高相关性**: |r| > 0.95 → 可能直接包含 Y 或 Y 的派生
- **训练/测试 MI 差异**: MI_train >> MI_test → 过拟合噪声而非真实信号
- **时间穿越**: 特征采集时间晚于目标采集时间 → ${TIME_TRAVEL_ISSUES}

---

## 5. 根因分析 (Root Cause Analysis)

针对 Top 1 数据质量问题 **${TOP_ISSUE}**：

### 5-Why 分析
1. Why? ${WHY_1}
2. Why? ${WHY_2}
3. Why? ${WHY_3}
4. Why? ${WHY_4}
5. Why? ${WHY_5} → **根本原因**: ${ROOT_CAUSE}

### 影响评估
- **影响范围**: ${AFFECTED_COLUMNS}（${AFFECTED_ROWS} 行，${AFFECTED_PCT}%）
- **对建模的影响**: ${MODELING_IMPACT}
- **修复成本估算**: ${FIX_EFFORT}

---

## 6. 基线策略定义

- **基线模型**: ${BASELINE_MODEL}
- **基线预期指标**:
  | 指标 | 预期值 | 依据 |
  |:---|:---|:---|
  | ${METRIC_1} | ${BASE_VAL_1} | ${BASE_REASON_1} |
  | ${METRIC_2} | ${BASE_VAL_2} | ${BASE_REASON_2} |

---

## 7. 业务约束记录

- **推理延迟要求**: ${INFERENCE_LATENCY}
- **可解释性要求**: ${INTERPRETABILITY}
- **模型大小/部署限制**: ${DEPLOYMENT_CONSTRAINTS}
- **合规/隐私要求**: ${COMPLIANCE_REQUIREMENTS}

---

## 8. 建议与下一步

### 立即处理（进入深层分析前必须完成）
1. ${IMMEDIATE_ACTION_1}
2. ${IMMEDIATE_ACTION_2}

### 建议处理（可在特征工程阶段完成）
1. ${SUGGESTED_ACTION_1}
2. ${SUGGESTED_ACTION_2}

### 可暂缓处理
1. ${DEFERRED_ACTION_1}

### 进入下一阶段判定
- [ ] ✅ 数据质量满足深层分析要求 → 进入 Phase 2: Deep Analysis
- [ ] ❌ 数据质量不达标 → 返回数据源重新采集/清洗（原因: ${REJECT_REASON}）
