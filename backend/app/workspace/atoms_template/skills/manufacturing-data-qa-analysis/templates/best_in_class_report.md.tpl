# Best-in-Class (BiC/P20) 与优化空间报告模板

**对象系统**: ${SYSTEM_NAME}
**分析周期**: ${DATE_RANGE}
**数据集**: ${DATASET_DESC}（稳态口径：${STEADY_STATE_DESC}）

---

## 1. 口径与定义

### 1.1 系统边界
${BOUNDARY_SUMMARY}

### 1.2 KPI 定义
- 系统负荷：${LOAD_DEF}
- 系统消耗：${CONS_DEF}
- 系统单耗：${SSC_DEF}

### 1.3 标杆定义（P20）
${BIC_DEF}

---

## 2. 分负荷段标杆（系统级）

| 负荷段 | 样本数 | 平均负荷 | 系统单耗P20 | 系统单耗P50 | 备注 |
|---|---:|---:|---:|---:|---|
| ${BIN_1} | ${N_1} | ${LOAD_AVG_1} | ${P20_1} | ${P50_1} | - |

---

## 3. 系统最优小时集合（System_BiC Hours）
- 定义：系统单耗(t) ≤ P20(负荷段(t))
- 样本占比：${BIC_HOUR_RATE}

---

## 4. 单元/塔器归因（在 System_BiC Hours 内）

| 单元 | 当前均值消耗 | BiC集合内均值消耗 | 绝对差 | 年化节省(物理量) | 年化节省(¥) | 备注 |
|---|---:|---:|---:|---:|---:|---|
| ${UNIT_1} | ${CUR_1} | ${BIC_1} | ${DIFF_1} | ${SAVE_Q_1} | ${SAVE_Y_1} | - |

---

## 5. 年化假设
- 年运行小时：${HOURS_PER_YEAR} h/y
- 能源单价：${UNIT_PRICE}

---

## 6. Pitfalls（必读反例）
- 系统级 vs 单元级：${PITFALL_COUPLING}
- 比值平均陷阱：`avg(A/B) * avg(B) != avg(A)`（需使用绝对差/逐段累计）
- 负荷段过宽：${PITFALL_BINNING}
- 并联设备未合并：${PITFALL_PARALLEL}

