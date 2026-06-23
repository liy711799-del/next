---
name: what-if-oracle
description: |
  【情景推演·方案比选】多分支 What-If 分析（最好/最可能/最坏/二阶效应）。适用：工艺参数变更、产线改造、供应商切换、产能决策前的情景压力测试。不适用：已有数据的统计验证（用 statistical-analysis）；系统诊断与 ROI 量化（用 diagnosis）。
license: CC BY-NC-SA 4.0
metadata:
  version: "1.1-atoms"
  upstream: https://github.com/ashrafkahoush-ux/claude-consciousness-skills
---

# What-If Oracle Skill（工业情景版）

> 许可：CC BY-NC-SA 4.0，详见本目录 `LICENSE.txt`（若已复制）。

## 使用边界

- **适用**：决策分叉、不确定性高、需映射可能性空间而非单点预测。
- **不适用**：可凭历史数据直接检验的假设 → `statistical-analysis`；正式预研报告 → enterprise/process presearch。

## ATOMS 工具与路径映射

- 背景事实 → `WebSearch` / `ReadFile` 已有报告
- 情景文档 → `WriteFile` 到 `lab/knowledge/scenarios.md`
- 示意图 → `GenerateImage` 或 mermaid → `lab/diagrams/`
- 经验回写 → `atoms/memory/what_if_lessons.md`

## 核心原则：精确 IF

模糊「如果出问题怎么办」无效。须量化：
- **变量**：什么变？（如 Primary supplier +30% 价格）
- **幅度**：变多少？
- **时间窗**：Q3 / 6 个月？
- **当前态**：变更前基线？

## 工作流

### Phase 1：框定问题

分解为 Variable / Magnitude / Timeframe / Context。参见 `references/scenario-templates.md` 工业段落。

### Phase 2：分支探索（4–6 条）

| 分支 | 说明 |
|------|------|
| Best | 乐观但需说明条件 |
| Likely | 基准情景 |
| Worst | 下行风险 |
| Wildcard | 低概率高影响 |
| Contrarian | 与共识相反 |
| Second-order | 一阶后果的连锁 |

### Phase 3：每条分支的逻辑链

- 触发条件 → 一阶影响（产能/质量/成本/OEE）→ 二阶影响 → 可观测指标

### Phase 4：决策建议

- 不需替用户决策；列出「需监测的信号」与「建议的验证动作」（可链到 `hypothesis-generation`）

## 工业场景模板

- **工艺参数变更**：温度/压力/配方调整对良率与能耗
- **产线改造**：新设备投产、停机窗口、产能爬坡
- **供应链**：原料切换、物流中断
- **AI 策略部署**：模型上线失败回退、人机协同边界

## 交付物 `lab/knowledge/scenarios.md`

含分支表、概率区间（定性高/中/低即可）、监测指标、下一步验证建议。
