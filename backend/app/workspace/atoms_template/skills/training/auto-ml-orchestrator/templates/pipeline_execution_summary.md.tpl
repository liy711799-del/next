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
| 1 | 数据理解 | ${PHASE1_STATUS} | ${PHASE1_TIME} | 任务类型: ${TASK_TYPE} |
| 2 | 深层分析 | ${PHASE2_STATUS} | ${PHASE2_TIME} | 可学性评分: ${LEARNABILITY_SCORE}/100 |
| 3 | 特征工程 | ${PHASE3_STATUS} | ${PHASE3_TIME} | 生成 ${FE_CODE_COUNT} 组代码 |
| 4 | 模型选型 | ${PHASE4_STATUS} | ${PHASE4_TIME} | 候选模型: ${CANDIDATE_COUNT} 个 |
| 5 | 实验计划 | ${PHASE5_STATUS} | ${PHASE5_TIME} | ${TOTAL_LAYERS} 层，${TOTAL_EXPS} 个实验 |
| 6 | 训练代码生成 | ${PHASE6_STATUS} | ${PHASE6_TIME} | 当前层代码已生成 |
| 7 | 评估代码生成 | ${PHASE7_STATUS} | ${PHASE7_TIME} | 当前层代码已生成 |
| 8 | Workflow 打包提交 | ${PHASE8_STATUS} | ${PHASE8_TIME} | 完成 ${COMPLETED_LAYERS}/${TOTAL_LAYERS} 层 |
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
- 任务类型: ${TASK_TYPE}
- 数据切分: ${SPLIT_RATIO}，随机种子 ${SPLIT_SEED}

### Phase 2: 深层分析
- 可学性评分: ${LEARNABILITY_SCORE}/100
- 关键信号: ${KEY_SIGNALS}
- 分布偏移特征: ${DRIFT_FEATURES}
- 潜在泄露特征: ${LEAKAGE_FEATURES}
- 基线模型: ${BASELINE_MODEL}，${BASELINE_METRIC}: ${BASELINE_VALUE}

### Phase 3: 特征工程
- 生成代码组数: ${FE_CODE_COUNT}（e1~e5）
- e1 策略（保守）: ${E1_SUMMARY}
- e2 策略（标准）: ${E2_SUMMARY}
- e3 策略（激进）: ${E3_SUMMARY}
- e4 策略（模态特化）: ${E4_SUMMARY}
- e5 策略（降维特化）: ${E5_SUMMARY}

### Phase 4: 模型选型
- 候选模型: ${CANDIDATE_MODELS}
- 排除模型: ${EXCLUDED_MODELS}
- 选型依据: ${SELECTION_RATIONALE}
- DL 架构: ${DL_ARCHITECTURES}（若无则"无"）

### Phase 5: 实验计划
- 分层数: ${TOTAL_LAYERS}
- 总实验数估计: ${TOTAL_EXPS}
- 主指标: ${PRIMARY_METRIC}
- 通过门槛: ${PASS_THRESHOLD}

### Phase 6-8: 实验执行（逐层）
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
- **随机种子**: ${SEED}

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
- [ ] 质量评估报告: `products/reports/quality_report.md`
- [ ] 数据切分策略: `products/reports/data_split_plan.md`
- [ ] 相关性报告: `products/reports/correlation_report.md`
- [ ] 多变量模式报告: `products/reports/pattern_report.md`
- [ ] 基线报告: `products/reports/baseline_report.md`
- [ ] 特征工程报告: `products/reports/fe_report.md`
- [ ] 模型选型报告: `products/reports/model_selection_report.md`
- [ ] 实验计划: `products/experiments/experiment_plan.md`
- [ ] 训练报告: `products/reports/training_report.md`
- [ ] 测试报告: `products/reports/test_report.md`

### 代码
- [ ] 特征工程代码: `lab/scripts/fe_e1.py` ~ `fe_e5.py`
- [ ] 训练脚本: `lab/scripts/exp_*/train.py`
- [ ] 评估脚本: `lab/scripts/exp_*/evaluate.py`

### 模型与配置
- [ ] 模型权重: `products/models/model_v1/best_model.{pth,pkl}`
- [ ] 特征管道: `products/models/model_v1/feature_pipeline.pkl`
- [ ] 模型卡片: `products/models/model_v1/model_card.json`
- [ ] 推理脚本: `products/models/model_v1/inference.py`
- [ ] 实验计划 JSON: `products/experiments/experiment_plan.json`

### 实验产物
- [ ] 训练 metrics: `lab/experiments/exp_*/metrics.json`
- [ ] 评估结果: `lab/experiments/exp_*/eval/test_metrics.json`
- [ ] 层间决策: `lab/experiments/layer_*_decision.json`

---

## 5. 可复现性验证

- [ ] 随机种子已记录: ${SEED}
- [ ] 数据 SHA256（train）: ${TRAIN_SHA256}
- [ ] 数据 SHA256（val）: ${VAL_SHA256}
- [ ] 数据 SHA256（test）: ${TEST_SHA256}
- [ ] 代码 SHA256（最优 train.py）: ${CODE_SHA256}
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
