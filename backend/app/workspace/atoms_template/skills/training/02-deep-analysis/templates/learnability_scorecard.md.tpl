# 数据可学性评分卡 (Learnability Scorecard)

**项目**: ${PROJECT_NAME}
**评分日期**: ${DATE}
**评分版本**: v${VERSION}

---

## 1. 评分总览

- **综合可学性评分**: ${TOTAL_SCORE}/100
- **评级**: ${RATING} (A: ≥80 优 / B: 60-79 良 / C: 40-59 中 / D: <40 差)
- **建模建议**: ${RECOMMENDATION}

---

## 2. 分项评分明细

### 2.1 信号强度 (Signal Strength) — 满分 25

| 指标 | 值 | 阈值 | 得分 |
|:---|:---|:---|:---|
| Top-1 特征与 Y 的 |r| | ${TOP_CORR} | > 0.15 为有信号 | ${CORR_SCORE}/5 |
| Top-3 特征平均 |r| | ${TOP3_AVG_CORR} | > 0.20 为中等信号 | ${TOP3_SCORE}/5 |
| 互信息 (Top-1) | ${TOP_MI} | > 0.1 为有信号 | ${MI_SCORE}/5 |
| 单变量模型表现 | ${UNIVARIATE_METRIC} | ${UNIVARIATE_THRESHOLD} | ${UNI_SCORE}/5 |
| 信号一致性 (train/val 信号稳定) | ${SIGNAL_CONSISTENCY} | gap < 20% | ${CONSIST_SCORE}/5 |

**小计**: ${SIGNAL_SUBTOTAL}/25

### 2.2 数据质量 (Data Quality) — 满分 25

| 指标 | 值 | 阈值 | 得分 |
|:---|:---|:---|:---|
| 缺失率 | ${MISSING_RATE}% | < 5% 优, < 20% 可接受 | ${MISSING_SCORE}/5 |
| 异常值比例 | ${OUTLIER_RATE}% | < 2% 优, < 5% 可接受 | ${OUTLIER_SCORE}/5 |
| 重复率 | ${DUPLICATE_RATE}% | < 1% 优 | ${DUP_SCORE}/5 |
| 数据一致性（逻辑冲突行占比）| ${CONSISTENCY_RATE}% | < 1% 优 | ${LOGIC_SCORE}/5 |
| 时间连续性（时序任务） | ${TEMPORAL_CONTINUITY} | 无断裂 优 | ${TEMPORAL_SCORE}/5 |

**小计**: ${QUALITY_SUBTOTAL}/25

### 2.3 样本充足度 (Sample Sufficiency) — 满分 20

| 指标 | 值 | 阈值 | 得分 |
|:---|:---|:---|:---|
| 样本数/特征数比 | ${SAMPLE_FEATURE_RATIO} | > 10:1 可接受, > 50:1 优 | ${RATIO_SCORE}/5 |
| 最小类别样本数（分类任务） | ${MIN_CLASS_COUNT} | > 50 可接受, > 200 优 | ${CLASS_SCORE}/5 |
| 训练集样本数 | ${TRAIN_COUNT} | > 1000 优 | ${TRAIN_SCORE}/5 |
| 时间覆盖周期数（时序任务） | ${CYCLE_COUNT} | > 3 个完整周期 优 | ${CYCLE_SCORE}/5 |

**小计**: ${SAMPLE_SUBTOTAL}/20

### 2.4 泄漏风险 (Leakage Risk) — 满分 15

| 指标 | 值 | 阈值 | 得分 |
|:---|:---|:---|:---|
| 疑似泄露特征数 | ${LEAK_COUNT} | 0 优 | ${LEAK_SCORE}/5 |
| 训练/测试 MI 差异 | ${MI_GAP} | < 10% 优 | ${MIGAP_SCORE}/5 |
| 时间穿越检查 | ${TIME_TRAVEL_STATUS} | 无穿越 优 | ${TT_SCORE}/5 |

**小计**: ${LEAKAGE_SUBTOTAL}/15

### 2.5 分布稳定性 (Distribution Stability) — 满分 15

| 指标 | 值 | 阈值 | 得分 |
|:---|:---|:---|:---|
| PSI > 0.25 的特征数 | ${HIGH_PSI_COUNT} | 0 优, ≤2 可接受 | ${PSI_SCORE}/5 |
| 最大 PSI 值 | ${MAX_PSI} | < 0.1 优 | ${MAXPSI_SCORE}/5 |
| 平均 PSI | ${AVG_PSI} | < 0.05 优 | ${AVGPSI_SCORE}/5 |

**小计**: ${STABILITY_SUBTOTAL}/15

---

## 3. 评分判定

### 综合判定
| 评分区间 | 判定 | 行动建议 |
|:---|:---|:---|
| 80-100 | A 优 | 数据质量高，可直接建模 |
| 60-79 | B 良 | 需轻度预处理，建议进入建模 |
| 40-59 | C 中 | 需显著数据工程，建模有风险 |
| < 40 | D 差 | 数据质量不足，建议重采或重定义目标 |

**当前评级**: ${RATING}
**判定**: ${VERDICT}

### 瓶颈维度
${BOTTLENECK_DIMENSION}（得分最低的维度，优先改善方向）

---

## 4. 改善建议

### 快速改善项（预计可提升 ${QUICK_WIN_SCORE} 分）
1. ${QUICK_WIN_1}
2. ${QUICK_WIN_2}

### 深度改善项（预计可再提升 ${DEEP_WIN_SCORE} 分）
1. ${DEEP_WIN_1}
2. ${DEEP_WIN_2}

---

## 5. 评分详情

- **评分规则版本**: v${RULE_VERSION}
- **评分人**: AutoML Pipeline (Phase 2: Deep Analysis)
- **评分依据**: Pearson/Spearman 相关性、互信息、PSI、IQR/Z-Score/IsolationForest 交叉检测
