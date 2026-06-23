# 工艺流程图模板（Mermaid）

## 模板说明
建议输出两张图：
1. 主流程（只画物流）
2. 能量视角（补充蒸汽/冷却水/电）

---

# 1) 主流程（物流）

```mermaid
flowchart LR
  Feed["Feed"] --> UnitA["UnitA"]
  UnitA --> UnitB["UnitB"]
  UnitB --> Product["Product"]
  UnitB --> Recycle["Recycle"]
  Recycle --> UnitA
```

## 关键流股说明
- Feed：${FEED_DESC}（代表点位：${FEED_TAG}）
- Product：${PRODUCT_DESC}（代表点位：${PRODUCT_TAG}）
- Recycle：${RECYCLE_DESC}（是否计入净输出：${RECYCLE_POLICY}）

---

# 2) 能量视角（公用工程）

```mermaid
flowchart LR
  Steam["Steam"] --> Reboiler["Reboiler"]
  Reboiler --> UnitB["UnitB"]
  UnitB --> Condenser["Condenser"]
  Condenser --> CW["CoolingWater"]
  Vacuum["VacuumSystem"] --> UnitB
```

## 能量口径说明
- 蒸汽计量点：${STEAM_TAGS}（单位：${STEAM_UNIT}）
- 电耗计量点：${POWER_TAGS}（单位：kW）
