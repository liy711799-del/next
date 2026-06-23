# 系统诊断分析报告 (Diagnosis Report)

**报告日期**: ${DATE}
**分析对象**: ${TARGET_SYSTEM}
**数据范围**: ${DATA_RANGE}

---

## 1. 执行总览 (Executive Summary)

### 核心结论
- **系统健康度评分**: ${SCORE}/100
- **最大瓶颈**: ${BIGGEST_BOTTLENECK}
- **潜在年化损失**: ${TOTAL_LOSS_VALUE}

### 关键发现 (Top 3 Findings)
1. ${FINDING_1}
2. ${FINDING_2}
3. ${FINDING_3}

---

## 2. 数据现状扫描

- **数据完整性**: 总行数 ${ROW_COUNT}, 缺失率 ${MISSING_RATE}%
- **关键实体识别**: 
  - 时间维度: ${TIME_DIMENSION}
  - 物理实体: ${ENTITIES}

---

## 3. 四大框架深度诊断

### 3.1 成本框架 (Cost)
- **直接成本**: ${DIRECT_COST}
- **隐性成本估算**: ${HIDDEN_COST}
- **异常点**: ${COST_ANOMALIES}

### 3.2 质量框架 (Quality)
- **FPY (直通率)**: ${FPY_VALUE}%
- **主要缺陷类型**:
  - 1. ${DEFECT_1} (${DEFECT_1_RATE}%)
  - 2. ${DEFECT_2} (${DEFECT_2_RATE}%)
- **质量成本 (COQ)**: ${COQ_VALUE}

### 3.3 效能框架 (Effectiveness/OEE)
- **OEE**: ${OEE_VALUE}%
- **六大损失分解**:
  | 损失类别 | 损失时间/数量 | 损失金额估算 | 占比 |
  | :--- | :--- | :--- | :--- |
  | 故障 | ... | ... | ... |
  | 换型 | ... | ... | ... |
  | ... | ... | ... | ... |

### 3.4 工艺框架 (Process)
- **关键参数 Cpk**: ${CPK_VALUE}
- **稳定性评价**: ${STABILITY_COMMENT}

---

## 4. 根因分析 (Root Cause Analysis)

针对 Top 1 问题 **${TOP_ISSUE}** 的深度挖掘：

### 5-Why 分析
1. Why? ${WHY_1}
2. Why? ${WHY_2}
3. Why? ${WHY_3}
4. Why? ${WHY_4}
5. Why? ${WHY_5} -> **根本原因**: ${ROOT_CAUSE}

### 跨框架关联
- 该问题在其他框架中的表现：
  - Quality: ...
  - Cost: ...

---

## 5. 建议与下一步
详细规划请见 `products/reports/optimization_roadmap.md`。

1. 立即行动: ...
2. 进一步调研: ...
