# Workflow 3: 物理关联与因果发现 (Causal Discovery)

## 目标
挖掘变量间的物理因果关系，识别滞后效应，为 L1/L2 建模筛选特征。

## 步骤

### Step 1: 滞后相关性分析 (Lag Correlation)
**痛点**: 物料从入口流到出口需要时间，直接相关性可能为 0。
1. **互相关函数 (CCF)**: 计算 `X(t)` 与 `Y(t+k)` 的相关系数，寻找最佳滞后 `k`。
2. **物理验证**: 滞后时间 `k` 是否与物理停留时间 (Residence Time) 吻合？

### Step 2: 非线性关系探索
> **取证要求**：本步骤所有数值须先通过 ReadFile/Bash 从源数据取得，并标注 `来源: <path>`；无法取得则写「待确认」。
1. **散点图矩阵**: 观察 X-Y 是否呈现线性、指数、S形或无规律。
2. **互信息 (Mutual Information)**: 捕捉非线性依赖。

### Step 3: 影响因子排序
针对关键 KPI (如良率、能耗)：
1. 使用 **Random Forest** 或 **XGBoost** 计算特征重要性 (Feature Importance)。
2. 结合物理机理剔除"伪相关"（如：雨天导致产量低，是因为雨天限电，而非雨水进入设备）。

### Step 4: 产出落地
- 生成 `products/extracted/feature_candidates.json`。
- 更新 `products/extracted/domain_knowledge.md` 的「十、数据关联规则」（结构参考 `templates/domain_knowledge_template.md.tpl`）。
