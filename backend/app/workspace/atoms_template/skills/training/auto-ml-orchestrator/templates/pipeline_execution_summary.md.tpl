# 全流程执行总结 (Pipeline Execution Summary)

**项目名称**: ${PROJECT_NAME}
**执行日期**: ${DATE}
**任务类型**: ${TASK_TYPE}
**目标变量**: ${TARGET_COLUMN}

---

## 1. 执行总览

### Phase 完成状态
| Phase | 名称 | 状态 | 耗时 | 关键产出 |
|:---|:---|:---|:---|:---|
| 0 | 依赖验证 | ${PHASE0_STATUS} | ${PHASE0_TIME} | 已验证 ${LIB_COUNT} 个库 |
| 1 | 数据理解 | ${PHASE1_STATUS} | ${PHASE1_TIME} | 任务类型: ${TASK_TYPE} |
| 2 | 深层分析 | ${PHASE2_STATUS} | ${PHASE2_TIME} | 可学性评分: ${LEARNABILITY_SCORE}/100 |
| 3 | 特征工程（代码工厂） | ${PHASE3_STATUS} | ${PHASE3_TIME} | FE 策略组: ${FE_STRATEGY_COUNT} 组 |
| 4 | 模型选型 | ${PHASE4_STATUS} | ${PHASE4_TIME} | 候选模型: ${CANDIDATE_COUNT} 个 |
| 5 | 实验计划 | ${PHASE5_STATUS} | ${PHASE5_TIME} | 分层策略: ${LAYER_COUNT} 层 |
| 6 | 训练代码（逐层） | ${PHASE6_STATUS} | ${PHASE6_TIME} | 训练脚本已生成 |
| 7 | 评估代码（逐层） | ${PHASE7_STATUS} | ${PHASE7_TIME} | 评估脚本已生成 |
| 8 | 打包提交执行（逐层） | ${PHASE8_STATUS} | ${PHASE8_TIME} | 完成 ${COMPLETED_EXPS}/${TOTAL_EXPS} 个实验 |
| 9 | 交付产物 | ${PHASE9_STATUS} | ${PHASE9_TIME} | 最优模型: ${BEST_MODEL} |

### 总体指标
- **总耗时**: ${TOTAL_TIME}
- **最优模型**: ${BEST_MODEL}
- **最优 ${PRIMARY_METRIC}**: ${BEST_METRIC_VALUE}
- **基线 ${PRIMARY_METRIC}**: ${BASELINE_METRIC_VALUE}
- **相对提升**: ${IMPROVEMENT_PCT}%

---

## 2. 各阶段关键结论

### Phase 1: 数据理解
- 数据概况: ${ROW_COUNT} 行 × ${COL_COUNT} 列
- 数据质量: 缺失率 ${MISSING_RATE}%, 重复率 ${DUPLICATE_RATE}%
- 基线策略: ${BASELINE_STRATEGY}

### Phase 2: 深层分析
- 可学性评分: ${LEARNABILITY_SCORE}/100
- 关键信号: ${KEY_SIGNALS}
- 分布偏移特征: ${DRIFT_FEATURES}
- 潜在泄露特征: ${LEAKAGE_FEATURES}

### Phase 3: 特征工程
- 原始特征: ${RAW_FEATURE_COUNT}
- 构造特征: ${ENGINEERED_COUNT}
- 选择后特征: ${SELECTED_COUNT}
- 选择方法: ${SELECTION_METHOD}

### Phase 4: 模型选型
- 候选模型: ${CANDIDATE_MODELS}
- 排除模型: ${EXCLUDED_MODELS}
- 选型依据: ${SELECTION_RATIONALE}

### Phase 8: 实验执行（层间循环）
- Layer 1 (信号验证): ${LAYER1_RESULT}
- Layer 2 (预处理): ${LAYER2_RESULT}
- Layer 3 (特征工程): ${LAYER3_RESULT}
- Layer 4 (模型架构): ${LAYER4_RESULT}
- Layer 5 (超参精调): ${LAYER5_RESULT}

---

## 3. 最终模型信息

### 模型卡片
- **版本**: ${MODEL_VERSION}
- **类型**: ${MODEL_TYPE}
- **框架**: ${FRAMEWORK}
- **参数量**: ${PARAM_COUNT}
- **训练耗时**: ${TRAIN_TIME}s

### 性能表现
| 数据集 | ${METRIC_1} | ${METRIC_2} | ${METRIC_3} |
|:---|:---|:---|:---|
| 训练集 | ${TRAIN_M1} | ${TRAIN_M2} | ${TRAIN_M3} |
| 验证集 | ${VAL_M1} | ${VAL_M2} | ${VAL_M3} |
| 测试集 | ${TEST_M1} | ${TEST_M2} | ${TEST_M3} |
| 基线 | ${BASE_M1} | ${BASE_M2} | ${BASE_M3} |

### 可解释性
- Top-3 特征: ${TOP_3_FEATURES}
- 高不确定性样本: ${HIGH_UNCERTAINTY_COUNT}
- 校准状态: ${CALIBRATION_STATUS}

---

## 4. 产出物清单

### 报告
- [ ] 数据画像报告: `products/reports/data_profile_report.md`
- [ ] 深层分析报告: `products/reports/correlation_report.md` / `products/reports/pattern_report.md` / `products/reports/baseline_report.md`
- [ ] 特征工程报告: `products/reports/fe_report.md`
- [ ] 模型选型报告: `products/reports/model_selection_report.md`
- [ ] 实验计划: `products/experiments/experiment_plan.md`
- [ ] 训练报告: `products/reports/training_report.md`
- [ ] 测试报告: `products/reports/test_report.md`

### 脚本
- [ ] 特征工程策略代码: `lab/scripts/fe_e*.py`
- [ ] 训练脚本（逐层）: `lab/scripts/exp_l*_*/train.py`
- [ ] 评估脚本（逐层）: `lab/scripts/exp_l*_*/evaluate.py`
- [ ] SHAP/不确定性脚本（逐层）: `lab/scripts/exp_l*_*/shap_analysis.py` / `uncertainty_analysis.py`
- [ ] 推理脚本: `products/models/model_v1/inference.py`

### 模型与配置
- [ ] 模型权重: `products/models/model_v1/model.{pth,pkl}`
- [ ] 特征管道: `products/models/model_v1/feature_pipeline.pkl`
- [ ] 模型卡片: `products/models/model_v1/model_card.json`
- [ ] 实验计划: `products/experiments/experiment_plan.json`
- [ ] 实验日志: `lab/experiments/experiment_log.csv`

---

## 5. 可复现性验证

- [ ] 随机种子已记录: ${SEED}
- [ ] 数据 SHA256: ${DATA_SHA256}
- [ ] 代码 SHA256: ${CODE_SHA256}
- [ ] 依赖版本已锁定: `lab/reports/dependencies.md`
- [ ] 复现命令: `${REPRODUCTION_COMMAND}`

---

## 6. 局限性与后续建议

### 当前限制
1. ${LIMITATION_1}
2. ${LIMITATION_2}

### 后续优化方向
1. **短期**: ${SHORT_TERM_1}
2. **中期**: ${MID_TERM_1}
3. **长期**: ${LONG_TERM_1}
