# 年化与ROI测算模板 (Annualization & ROI)

**对象系统**: ${SYSTEM_NAME}
**分析日期**: ${DATE}

---

## 1. 输入假设（必须显式声明）
- 年运行小时：${HOURS_PER_YEAR} h/y
- 能源单价：${ENERGY_PRICE}（例如：150 元/吨蒸汽）
- 负荷权重口径：${WEIGHT_POLICY}（按小时占比/按负荷加权）

---

## 2. 物理量节省（推荐口径）

### 2.1 分负荷段绝对差
对每个负荷段 \(b\)：

- \(\\Delta Q_b = \\overline{Q}_{all,b} - \\overline{Q}_{bic,b}\\)
- 年化节省量：\(Saving = \\sum_b (\\Delta Q_b \\times Hours_{year} \\times Weight_b)\\)

其中 \(Q\) 可为蒸汽(t/h)、电(kW)、燃料等。

---

## 3. 金额换算
- 年化节省金额：`¥Saving = Saving * UnitPrice`

---

## 4. 百分比节省速查表（0%~10%）
> 用于管理层快速测算不同改善幅度下的收益。

| 改善幅度 | 年化节省(¥) |
|---:|---:|
| 0% | ${SAVE_0} |
| 1% | ${SAVE_1} |
| 2% | ${SAVE_2} |
| 3% | ${SAVE_3} |
| 4% | ${SAVE_4} |
| 5% | ${SAVE_5} |
| 6% | ${SAVE_6} |
| 7% | ${SAVE_7} |
| 8% | ${SAVE_8} |
| 9% | ${SAVE_9} |
| 10% | ${SAVE_10} |

---

## 5. ROI 计算（如有投资项）
- 投资额 CAPEX：${CAPEX}
- 年度运维 OPEX：${OPEX}
- 回收期：`Payback = CAPEX / (¥Saving - OPEX)`

