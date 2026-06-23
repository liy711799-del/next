# 特征工程决策报告 (Feature Engineering Decision Report)

**项目**: ${PROJECT_NAME}
**决策日期**: ${DATE}
**原始特征数**: ${RAW_FEATURE_COUNT}
**最终特征数**: ${FINAL_FEATURE_COUNT}

---

## 1. 执行总览 (Executive Summary)

### 核心结论
- **原始特征**: ${RAW_COUNT} → **筛选后**: ${SELECTED_COUNT} → **构造后**: ${ENGINEERED_COUNT} → **最终**: ${FINAL_COUNT}
- **特征筛选淘汰率**: ${ELIMINATION_RATE}%
- **信息保留率**: ${RETENTION_RATE}%（基于累积解释方差 / 互信息占比）

### 关键发现 (Top 3 Findings)
1. ${FINDING_1}
2. ${FINDING_2}
3. ${FINDING_3}

---

## 2. 预处理决策

### 2.1 缺失值处理决策
| 特征 | 缺失率 | 选择策略 | 理由 | 替代方案（已否决） |
|:---|:---|:---|:---|:---|
| ${COL_1} | ${MISSING_1}% | ${STRATEGY_1} | ${REASON_1} | ${ALT_1} |

### 2.2 离群值处理决策
| 特征 | 异常值比例 | 选择方法 | 截断/缩尾阈值 | 理由 |
|:---|:---|:---|:---|:---|
| ${COL_1} | ${OUTLIER_1}% | ${METHOD_1} | ${THRESHOLD_1} | ${REASON_1} |

### 2.3 分布变换决策
| 特征 | 原始偏度 | 变换方法 | 变换后偏度 | 效果 |
|:---|:---|:---|:---|:---|
| ${COL_1} | ${SKEW_BEFORE} | ${TRANSFORM} | ${SKEW_AFTER} | ${EFFECT} |

### 2.4 标准化/归一化决策
- **选择方法**: ${SCALER_METHOD}（Standard / Robust / MinMax / None）
- **理由**: ${SCALER_REASON}
- **应用范围**: 仅 fit 训练集，transform 验证/测试集（防泄漏）

### 2.5 编码策略决策
| 特征 | 类别数 | 编码方法 | 理由 | 防泄漏措施 |
|:---|:---|:---|:---|:---|
| ${CAT_1} | ${N_CATS} | ${ENCODING} | ${REASON} | ${LEAKAGE_PROTECTION} |

---

## 3. 特征构造决策

### 3.1 已构造特征清单
| 构造特征名 | 类型 | 来源特征 | 构造公式 | 预期信号增益 |
|:---|:---|:---|:---|:---|
| ${FEAT_1} | ${TYPE_1} | ${SOURCES_1} | ${FORMULA_1} | ${GAIN_1} |

### 3.2 时序特征（如适用）
| 特征名 | 类型 | 参数 | 防泄漏措施 |
|:---|:---|:---|:---|
| ${LAG_1} | lag | lag=${N} | 仅用 t 之前数据 |
| ${ROLL_1} | rolling | window=${W}, stat=${S} | 仅用 t 之前数据 |

### 3.3 被否决的构造方案
| 方案 | 否决原因 | 验证结果 |
|:---|:---|:---|
| ${REJECTED_1} | ${REJECT_REASON_1} | ${EVIDENCE_1} |

---

## 4. 特征选择决策

### 4.1 多方法投票结果
| 特征 | 方差过滤 | 相关性过滤 | 互信息 | LGBM 重要性 | 递归消除 | 总票数 | 最终判定 |
|:---|:---|:---|:---|:---|:---|:---|:---|
| ${F_1} | ${VOTE_1} | ${VOTE_2} | ${VOTE_3} | ${VOTE_4} | ${VOTE_5} | ${TOTAL} | ${DECISION} |

### 4.2 选择阈值
- **投票阈值**: ≥ ${VOTE_THRESHOLD} 票保留
- **方差阈值**: var > ${VAR_THRESHOLD}
- **相关性阈值**: |r| < ${CORR_THRESHOLD}（特征间去冗余）
- **互信息阈值**: MI > ${MI_THRESHOLD}

### 4.3 保留/淘汰汇总
- **保留**: ${KEPT_COUNT} 个（原始 ${RAW_KEPT} + 构造 ${ENG_KEPT}）
- **淘汰**: ${DROPPED_COUNT} 个（低方差 ${LOW_VAR} + 高相关 ${HIGH_CORR} + 低 MI ${LOW_MI} + 低投票 ${LOW_VOTE}）

---

## 5. 泄露防护验证

### 5.1 防护措施清单
| 措施 | 状态 | 验证结果 |
|:---|:---|:---|
| Target Encoding 用 CV fold | ✅ / ❌ | ${CV_LEAKAGE_CHECK} |
| 时序特征前向保护 | ✅ / ❌ | ${FORWARD_LEAKAGE_CHECK} |
| 所有预处理仅 fit 训练集 | ✅ / ❌ | ${FIT_TRAIN_ONLY_CHECK} |
| SMOTE/重采样仅在训练集 | ✅ / ❌ | ${SMOTE_CHECK} |

### 5.2 构造前后信号对比
| 阶段 | 特征数 | Top-1 与 Y 的 |r| | 累积解释方差 |
|:---|:---|:---|:---|
| 原始特征 | ${RAW_COUNT} | ${RAW_TOP_CORR} | ${RAW_CUM_VAR} |
| 构造后特征 | ${FINAL_COUNT} | ${ENG_TOP_CORR} | ${ENG_CUM_VAR} |
| 变化 | ${CHANGE_COUNT} | ${CORR_CHANGE} | ${VAR_CHANGE} |

---

## 6. 类别不平衡处理（如适用）

- **检测到不平衡**: ${IMBALANCE_DETECTED}（最小类别占比 ${MIN_RATIO}%）
- **选择策略**: ${IMBALANCE_STRATEGY}（SMOTE / class_weight / undersample / none）
- **应用范围**: 仅训练集（验证/测试集保持原始分布）
- **处理后最小类别占比**: ${POST_IMBALANCE_RATIO}%

---

## 7. 结论与下一步

### 特征工程输出
- **特征配置文件**: `products/configs/feature_config.yaml`
- **特征管道**: `lab/artifacts/feature_pipeline.pkl`
- **最终特征列表**: ${FINAL_FEATURE_LIST}

### 进入下一阶段判定
- [ ] ✅ 特征信号充足 → 进入 Phase 4: Model Selection
- [ ] ❌ 特征信号不足 → 返回深层分析重新排查（原因: ${REJECT_REASON}）
