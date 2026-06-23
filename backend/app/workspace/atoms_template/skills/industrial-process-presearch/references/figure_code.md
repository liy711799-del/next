# 工艺预研可视化 — 完整代码与图示（按需加载）

通过 `Bash` 跑 python 生成；图表统一落盘 `lab/diagrams/{product_slug}_*.png`（**禁止**写入 `products/reports/` 或报告同目录）。将下方示例中的 `{product_slug}` 替换为实际 slug（如 `ethylene-glycol`）。

## ASCII PFD 兜底示例（无图像生成 API 时）
```
=== [产品名] 工艺流程图 ===
[CO]──┐
      ├→ [羰化 120-150C] → [加氢 180-220C] → [精馏 多级] → [成品]
[H2]──┘   Pd催化剂            Cu催化剂           回流比3-5
             │                   │
         [MN循环]           [甲醇回收]
```

## matplotlib 图表代码（可直接套用，按需改数据）
```python
import sys
sys.path.insert(0, "lab/scripts")
from matplotlib_cjk import setup_cjk
setup_cjk()
import matplotlib.pyplot as plt
import numpy as np

# === 催化剂活性衰减曲线 ===
hours = np.arange(0, 8760, 100)
activity_high = 100 * np.exp(-hours / 2000)
activity_low = 100 * np.exp(-hours / 5000)

fig, ax = plt.subplots(figsize=(10, 5))
ax.plot(hours, activity_high, 'r-', linewidth=2, label='High Temp(250C) half-life~1400h')
ax.plot(hours, activity_low, 'b-', linewidth=2, label='Low Temp(230C) half-life~3500h')
ax.axhline(y=70, color='gray', linestyle='--', alpha=0.5, label='Replacement threshold')
ax.set_xlabel('Operating Hours', fontsize=12)
ax.set_ylabel('Catalyst Activity (%)', fontsize=12)
ax.set_title('Catalyst Deactivation Curve Comparison', fontsize=14, fontweight='bold')
ax.legend(frameon=False)
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
plt.savefig('lab/diagrams/{product_slug}_catalyst_deactivation.png', dpi=150, bbox_inches='tight')
plt.close()

# === 收率 vs 温度关系图（双 Y 轴） ===
temperature = np.linspace(110, 160, 50)
yield_main = 95 - 0.05 * (temperature - 135)**2
byproduct = 2 + 0.02 * (temperature - 135)**2

fig, ax1 = plt.subplots(figsize=(10, 5))
ax1.plot(temperature, yield_main, 'b-', linewidth=2, label='Main Product Yield(%)')
ax1.set_xlabel('Reaction Temperature (C)', fontsize=12)
ax1.set_ylabel('Yield (%)', color='b', fontsize=12)
ax1.tick_params(axis='y', labelcolor='b')
ax2 = ax1.twinx()
ax2.plot(temperature, byproduct, 'r-', linewidth=2, label='Byproduct Formation(%)')
ax2.set_ylabel('Byproduct (%)', color='r', fontsize=12)
ax2.tick_params(axis='y', labelcolor='r')
ax1.axvline(x=135, color='gray', linestyle='--', alpha=0.5, label='Optimal Temp 135C')
ax1.set_title('Temperature vs Yield and Byproduct', fontsize=14, fontweight='bold')
lines1, labels1 = ax1.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', frameon=False)
plt.savefig('lab/diagrams/{product_slug}_yield_vs_temp.png', dpi=150, bbox_inches='tight')
plt.close()

# === 能耗分布图 ===
stages = ['Pretreatment', 'Reformer', 'Synthesis', 'Distillation', 'Utilities']
energy = [8, 22, 18, 40, 12]
colors = ['#003366', '#336699', '#6699CC', '#99CCFF', '#E69F00']

fig, ax = plt.subplots(figsize=(10, 5))
bars = ax.barh(stages, energy, color=colors)
for bar, val in zip(bars, energy):
    ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height()/2, f'{val}%', va='center', fontsize=11)
ax.set_xlabel('Energy Share (%)', fontsize=12)
ax.set_title('Energy Distribution by Unit', fontsize=14, fontweight='bold')
ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
plt.savefig('lab/diagrams/{product_slug}_energy_distribution.png', dpi=150, bbox_inches='tight')
plt.close()

# === 多维雷达对比图 ===
N = 6
angles = [n / float(N) * 2 * np.pi for n in range(N)]
angles += angles[:1]
categories = ['Raw Material', 'Energy', 'Maintenance', 'Labor', 'Compliance', 'Catalyst']
values_a = [4, 5, 3, 4, 3, 5]; values_a += values_a[:1]
values_b = [3, 3, 4, 5, 4, 3]; values_b += values_b[:1]

fig, ax = plt.subplots(figsize=(8, 8), subplot_kw=dict(polar=True))
ax.fill(angles, values_a, alpha=0.25, color='#003366', label='Route A')
ax.plot(angles, values_a, 'o-', color='#003366', linewidth=2)
ax.fill(angles, values_b, alpha=0.25, color='#E69F00', label='Route B')
ax.plot(angles, values_b, 'o-', color='#E69F00', linewidth=2)
ax.set_xticks(angles[:-1]); ax.set_xticklabels(categories, fontsize=11)
ax.set_title('Multi-Dimensional Route Comparison', fontsize=14, fontweight='bold', pad=20)
ax.legend(loc='upper right', bbox_to_anchor=(1.3, 1.0))
plt.savefig('lab/diagrams/{product_slug}_radar_comparison.png', dpi=150, bbox_inches='tight')
plt.close()
```

## 报告中引用图表

报告位于 `products/reports/{product_slug}_process_report.md` 时，引用 `lab/diagrams/` 下图表须使用 `../../lab/diagrams/` 前缀：

```
![Catalyst Deactivation](../../lab/diagrams/ethylene-glycol_catalyst_deactivation.png)
*图：高/低温工况催化剂活性对比[推断]*
```

**禁止**使用 `../diagrams/`（会误指向 `products/diagrams/` 或报告子目录旁的 diagrams）。
