# 交付物自检报告 (Deliverables Readiness Report)

**项目**: ${PROJECT_NAME}
**检查日期**: ${DATE}
**模型版本**: ${MODEL_VERSION}

---

## 1. 执行总览 (Executive Summary)

### 自检结论
- **综合通过率**: ${PASS_RATE}%（${PASS_COUNT}/${TOTAL_COUNT} 项通过）
- **判定**: ${VERDICT}（通过 / 需返工）
- **最大风险项**: ${BIGGEST_RISK}

### 关键发现 (Top 3 Findings)
1. ${FINDING_1}
2. ${FINDING_2}
3. ${FINDING_3}

---

## 2. 交付物清单核对

### 2.1 报告类
| 产物 | 路径 | 存在 | 内容完整 | 问题 |
|:---|:---|:---:|:---:|:---|
| 训练报告 | `products/reports/training_report.md` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 测试报告 | `products/reports/test_report.md` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |

### 2.2 模型类
| 产物 | 路径 | 存在 | 可用 | 问题 |
|:---|:---|:---:|:---:|:---|
| 模型权重 | `products/models/model_v1/model.{pth,pkl}` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 模型卡片 | `products/models/model_v1/model_card.json` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 特征管道 | `products/models/model_v1/feature_pipeline.pkl` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 实验计划 | `products/experiments/experiment_plan.json` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 实验日志 | `products/experiments/experiment_log.csv` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |

### 2.3 脚本类
| 产物 | 路径 | 存在 | 可运行 | 问题 |
|:---|:---|:---:|:---:|:---|
| 推理脚本 | `products/models/model_v1/inference.py` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 训练脚本 | `lab/scripts/train.py` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |
| 评估脚本 | `lab/scripts/evaluate.py` | ✅ / ❌ | ✅ / ❌ | ${ISSUE} |

---

## 3. 训练报告完整性检查

### 3.1 必填内容
| 检查项 | 状态 | 备注 |
|:---|:---|:---|
| 基本信息完整 | ✅ / ❌ | ${NOTE} |
| 数据概况（train/val/test 拆分） | ✅ / ❌ | ${NOTE} |
| 预处理摘要 | ✅ / ❌ | ${NOTE} |
| 模型配置 + 超参数 | ✅ / ❌ | ${NOTE} |
| Loss 曲线图 | ✅ / ❌ | ${NOTE} |
| 验证集表现 | ✅ / ❌ | ${NOTE} |
| 实验路径回顾 (Layer 1-5) | ✅ / ❌ | ${NOTE} |

### 3.2 训练报告质量判定
- **Bad**: "训练了 XGBoost，R²=0.82"
- **Good**: "XGBoost: 100 轮训练，early stopping at epoch 73 (val_loss 未改善 15 轮), 最佳 val_R²=0.82, train_R²=0.87 (gap=0.05，轻微过拟合)"
- **当前质量**: ${QUALITY_LEVEL}（Bad / Good）

---

## 4. 测试报告完整性检查

### 4.1 三列对比
| 检查项 | 状态 | 值 |
|:---|:---|:---|
| 训练集指标 | ✅ / ❌ | ${TRAIN_METRICS} |
| 验证集指标 | ✅ / ❌ | ${VAL_METRICS} |
| 测试集指标 | ✅ / ❌ | ${TEST_METRICS} |
| Train-Val gap | — | ${TRAIN_VAL_GAP} |
| Val-Test gap | — | ${VAL_TEST_GAP} |

### 4.2 测试报告质量判定
- **Bad**: "测试集 R²=0.79"
- **Good**: "Train R²=0.87 | Val R²=0.82 | Test R²=0.79 | Val-Test gap=0.03 (< 0.05 阈值，泛化良好)"
- **当前质量**: ${QUALITY_LEVEL}（Bad / Good）

### 4.3 其他检查项
| 检查项 | 状态 |
|:---|:---|
| 基线对比表 | ✅ / ❌ |
| Top-5 最大误差样本 + 原因推测 | ✅ / ❌ |
| Bootstrap 置信区间 | ✅ / ❌ |
| 可部署性结论 | ✅ / ❌ |

---

## 5. 模型卡片完整性检查

### 5.1 五大区块
| 区块 | 必填字段 | 状态 | 备注 |
|:---|:---|:---:|:---|
| data | sha256, n_samples, n_features, split | ✅ / ❌ | ${NOTE} |
| preprocessing | missing, scaling, encoding | ✅ / ❌ | ${NOTE} |
| model | architecture, hyperparameters, training_config | ✅ / ❌ | ${NOTE} |
| performance | val, test, baseline 指标 | ✅ / ❌ | ${NOTE} |
| reproducibility | seed, data_sha256, code_sha256, command | ✅ / ❌ | ${NOTE} |

### 5.2 limitations 描述
- **状态**: ✅ / ❌
- **内容质量**: ${LIMITATIONS_QUALITY}

### 5.3 reproduction_command 可执行性
- **状态**: ✅ / ❌
- **验证结果**: ${REPRO_VERIFICATION}

---

## 6. 可复现性验证

### 6.1 哈希校验
| 哈希 | 记录值 | 当前值 | 一致 |
|:---|:---|:---|:---|
| 数据 SHA256 | ${RECORDED_DATA_SHA} | ${CURRENT_DATA_SHA} | ✅ / ❌ |
| train.py SHA256 | ${RECORDED_TRAIN_SHA} | ${CURRENT_TRAIN_SHA} | ✅ / ❌ |
| evaluate.py SHA256 | ${RECORDED_EVAL_SHA} | ${CURRENT_EVAL_SHA} | ✅ / ❌ |

### 6.2 复现命令验证
- **命令**: `${REPRODUCTION_COMMAND}`
- **验证结果**: ${REPRO_RESULT}（成功复现 / 未能复现 / 未验证）
- **复现误差**: ${REPRO_GAP}（如适用）

---

## 7. 最优模型一致性检查

- **实验日志中的最优模型**: ${LOG_BEST_MODEL}（exp_${LOG_BEST_EXP}）
- **模型卡片中的模型**: ${CARD_MODEL}（exp_${CARD_EXP}）
- **一致性**: ✅ / ❌（如不一致，需重点排查）

---

## 8. 自检结论

### 通过项
${PASS_ITEMS}

### 需返工项
| 序号 | 问题 | 严重程度 | 修复建议 |
|:---|:---|:---|:---|
| 1 | ${ISSUE_1} | 高/中/低 | ${FIX_1} |
| 2 | ${ISSUE_2} | 高/中/低 | ${FIX_2} |

### 最终判定
- [ ] ✅ 通过 (All Deliverables Ready)
- [ ] ❌ 需返工 (Needs Rework) — 原因: ${REWORK_REASON}
