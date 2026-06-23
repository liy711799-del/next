# Schema 审计报告 (Schema Audit Report)

> 本报告基于逐列审计生成。每一列都有完整的审计行。

**项目名称**: ${PROJECT_NAME}
**数据文件**: ${DATA_FILE}
**审计日期**: ${DATE}
**负责人**: ${OWNER}

---

## 1. 列级审计

| 列名 | 原始类型 | 规范化名 | 业务角色 | 单位 | 缺失率 | 约束范围 | 可疑项 | 备注 |
|------|---------|---------|---------|------|--------|---------|--------|------|
| ${COL1} | float | ${CANON1} | X/Y/Metadata/Exclude | ${UNIT1} | ${MISS1}% | [${MIN1}, ${MAX1}] | ${SUSPECT1} | ${NOTE1} |

**业务角色说明**：
- X：输入特征
- Y：目标变量
- Metadata：元数据（ID/时间戳/权重等），不参与建模
- Exclude：排除列（如未来信息泄漏列、完全缺失列）

## 2. 任务类型判定

| 判定项 | 值 |
|--------|---|
| **任务类型** | ${TASK_TYPE} |
| 判定依据 | ${REASONING} |
| Y 列名称 | ${Y_COLUMN} |
| Y 列类型 | ${Y_TYPE} |
| Y 列唯一值数 | ${Y_NUNIQUE} |
| Y 列分布 | ${Y_DISTRIBUTION} |
| 数据模态 | ${MODALITY} |
| 模态判定依据 | ${MODALITY_REASONING} |

**若判定可疑**：
- 可疑原因：${SUSPECT_REASON}
- 建议用户确认/修正：${SUGGESTED_ACTION}

## 3. 基线策略

| 策略项 | 值 |
|--------|---|
| **基线模型** | ${BASELINE_MODEL} |
| 适用场景 | ${BASELINE_SCENARIO} |
| 预期指标 | ${EXPECTED_METRIC} |
| 预期值 | ${EXPECTED_VALUE} |
| 备注 | ${BASELINE_NOTES} |

## 4. 可疑列清单

| 列名 | 可疑类型 | 描述 | 建议操作 |
|------|---------|------|---------|
| ${SUS_COL1} | 未来信息/完全一致/逻辑冲突 | ${DESC1} | 排除/保留但标记 |

## 5. 可视化图表

| 图表名称 | 文件路径 | 说明 |
|---------|---------|------|
| 数据类型分布饼图 | `lab/diagrams/02_data_type_distribution.png` | 各数据类型的占比饼图 |
| 列角色分布条形图 | `lab/diagrams/02_column_role_distribution.png` | X/Y/Metadata/Exclude 列数量分布 |
| 缺失率分布条形图 | `lab/diagrams/02_missing_rate_by_column.png` | 按列展示缺失率，按严重程度排序 |

## 6. 确认记录

| 日期 | 确认人 | 结论 | 备注 |
|------|--------|------|------|
| ${DATE} | ${CONFIRMER} | 通过/需返工 | ${NOTES} |
