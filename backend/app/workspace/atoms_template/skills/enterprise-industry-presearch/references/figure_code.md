# 企业行业预研可视化 — 完整代码与图示（按需加载）

通过 `Bash` 跑 python 生成；图表统一落盘 `lab/diagrams/{company_slug}_*.png`（**禁止**写入 `products/reports/` 或报告同目录），有数据才生成、不强求。将下方示例中的 `{company_slug}` 替换为实际 slug（如 `weiqiao-alumina`）。

## ASCII 流程图兜底示例（无图像生成 API 时）
```
=== 工艺流程图 (ASCII) ===
[原料A]──┐
         ├─→ [预处理] ──→ [核心反应] ──→ [分离] ──→ [精馏] ──→ [成品]
[原料B]──┘
```

## matplotlib 图表代码（可直接套用，按需改数据）
```python
import sys
sys.path.insert(0, "lab/scripts")
from matplotlib_cjk import setup_cjk
setup_cjk()
import matplotlib.pyplot as plt

# === 市场份额饼图 ===
labels = ['Company A', 'Company B', 'Company C', 'Company D', 'Others']
sizes = [23, 18, 15, 12, 32]
colors = ['#003366', '#336699', '#6699CC', '#99CCFF', '#CCCCCC']
fig, ax = plt.subplots(figsize=(8, 6))
ax.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%', startangle=90)
ax.set_title('Market Share (2025)', fontsize=14, fontweight='bold')
plt.savefig('lab/diagrams/{company_slug}_market_share.png', dpi=150, bbox_inches='tight')
plt.close()

# === 营收趋势柱状图 ===
years = ['2020', '2021', '2022', '2023', '2024', '2025']
revenue = [12.1, 14.5, 16.3, 16.6, 18.7, 21.0]
fig, ax = plt.subplots(figsize=(10, 5))
bars = ax.bar(years, revenue, color=['#003366','#003366','#003366','#336699','#6699CC','#99CCFF'])
for bar, val in zip(bars, revenue):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2, f'{val:.1f} bn', ha='center')
ax.set_ylabel('Revenue (Bn CNY)', fontsize=12)
ax.set_title('Revenue Trend', fontsize=14, fontweight='bold')
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
plt.savefig('lab/diagrams/{company_slug}_revenue_trend.png', dpi=150, bbox_inches='tight')
plt.close()

# === 成本结构饼图 ===
cost_labels = ['Depreciation', 'Raw Materials', 'Labor', 'Environmental', 'Finance', 'Other']
cost_sizes = [42.8, 15.5, 18.0, 12.0, 5.5, 6.2]
fig, ax = plt.subplots(figsize=(8, 6))
ax.pie(cost_sizes, labels=cost_labels, colors=['#E69F00','#56B4E9','#009E73','#F0E442','#0072B2','#D55E00'], autopct='%1.1f%%')
ax.set_title('Cost Structure', fontsize=14, fontweight='bold')
plt.savefig('lab/diagrams/{company_slug}_cost_structure.png', dpi=150, bbox_inches='tight')
plt.close()

# === 利润率趋势 ===
fig, ax = plt.subplots(figsize=(10, 5))
ax.plot(years, [42.0,41.5,40.8,40.5,40.2,40.2], 'o-', color='#003366', linewidth=2, label='Gross Margin(%)')
ax.plot(years, [15.0,18.2,20.5,21.5,22.4,22.4], 's-', color='#009E73', linewidth=2, label='Net Margin(%)')
ax.set_ylabel('Percentage (%)', fontsize=12)
ax.set_title('Profitability Trend', fontsize=14, fontweight='bold')
ax.legend(frameon=False)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
plt.savefig('lab/diagrams/{company_slug}_profitability.png', dpi=150, bbox_inches='tight')
plt.close()
```

**生成规则**：有对应数据就生成对应图表，不强求。图表存入 `lab/diagrams/{company_slug}_*.png`。

## 报告中引用图表

报告位于 `products/reports/{company_slug}_presearch_report.md` 时，引用 `lab/diagrams/` 下图表须使用 `../../lab/diagrams/` 前缀：

```
如图，公司营收从12.1亿元增长至21.0亿元[1]。
![Revenue Trend](../../lab/diagrams/weiqiao-alumina_revenue_trend.png)
*图：公司营收趋势（2020-2025）[1]*
```

**禁止**使用 `../diagrams/`（会误指向 `products/diagrams/` 或报告子目录旁的 diagrams）。
