# Workflow 02: SHAP 可解释性分析代码生成 (Interpretability Code Generation)

> 为每个实验组生成 SHAP 可解释性分析脚本（shap_analysis.py），实现全局和局部特征重要性分析，回答"模型为什么做出这个预测"。

## 前置依赖

- `lab/scripts/exp_*/`（Phase 6 生成的所有代码包目录）
- `lab/scripts/exp_*/config.json`（Phase 6 生成的配置文件）
- `lab/scripts/exp_*/evaluate.py`（Workflow 01 生成的评估脚本）
- `products/experiments/experiment_plan.json`（Phase 5 实验计划 JSON，含任务类型和评估指标）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含特征列表）

## 执行步骤

### Step 1: 确定 SHAP Explainer 类型

根据每个实验的模型类型选择正确的 SHAP explainer，选错会导致错误结果或极慢计算：

（详见 references/interpretability_guide.md「SHAP Explainer 选择」）

**选择规则**（嵌入每个 shap_analysis.py 中的逻辑）：
1. 优先检测树模型（XGBoost/LightGBM/CatBoost/RF）→ TreeExplainer
2. 其次检测线性模型 → LinearExplainer
3. DL 模型优先用 DeepExplainer（利用梯度加速）
4. 不可用时用 KernelExplainer（限制背景样本 ≤ 100，否则计算时间过长）
5. KernelExplainer 仅限小样本场景，否则计算时间 O(n·M²) 过长

### Step 2: 生成 SHAP Summary Plot（全局解释）

蜂群图（Beeswarm plot），展示每个特征对预测的影响：
- X 轴：SHAP 值（正 = 推高预测值，负 = 推低预测值）
- Y 轴：特征按 mean|SHAP| 排序（最重要的在最上方）
- 颜色：特征值（红色 = 高特征值，蓝色 = 低特征值）
- 标注 Top-3 最强特征的均值 SHAP 值和影响方向（正向/负向）

### Step 3: 生成 SHAP Waterfall Plot（局部解释）

对至少 4 个典型样本生成 Waterfall 图，展示从基线值到最终预测的逐步贡献：

| 样本类型 | 选择标准 | 目的 |
|:---|:---|:---|
| 典型正样本 | 预测值 > 均值 + 1 std | 展示模型如何推高预测 |
| 典型负样本 | 预测值 < 均值 - 1 std | 展示模型如何推低预测 |
| 最大误差样本 | |y_true - y_pred| 最大 | 分析模型犯错原因 |
| 边界样本（分类） | 预测概率 ∈ [0.45, 0.55] | 展示模型为何犹豫不决 |

### Step 4: 生成 SHAP Dependence Plot（特征效应）

对 Top-5 特征生成 Dependence plot，可视化特征值与 SHAP 值的非线性关系：

- X 轴：特征值
- Y 轴：该特征的 SHAP 值
- 颜色：第二个最强交互特征的值（用于检测交互效应）
- 目的：识别非线性关系和特征交互

### Step 5: 排列重要性 (Permutation Importance)

计算排列重要性，与 SHAP 重要性交叉验证：

| 对比项 | 方法 | 何时一致 | 何时不一致 | 不一致时处理 |
|:---|:---|:---|:---|:---|
| 特征排名 | SHAP mean\|value\| vs Permutation mean drop | 特征独立时 | 特征共线性高时 | 进一步调查共线性，两者都报告 |
| 重要性方向 | SHAP 符号 vs Permutation drop | 单调关系时 | 非线性交互时 | 两者都报告，标注"需调查" |

**参数**：`n_repeats=10, random_state=42, scoring=主指标`，在测试集上计算。

### Step 6: 生成 shap_analysis.py 文件

为每个实验组生成完整的 `shap_analysis.py`，输出到 `lab/scripts/exp_l{LAYER}_{FE}_{MODEL}/shap_analysis.py`。

**脚本结构**：
- 文件头：实验标识、模型类型、explainer 类型
- Explainer 选择函数（自动匹配模型类型）
- SHAP 值计算函数
- SHAP 值求和验证函数
- 排列重要性计算函数
- SHAP vs Permutation 对比函数
- 主分析函数 `run()`（加载模型 → 加载数据 → 计算 SHAP → 保存分析报告）
- CLI 入口（argparse）

### Step 7: 防错检查逻辑

在每个 shap_analysis.py 中嵌入防错检查：

| 检查项 | 要求 | 验证结果 |
|:---|:---|:---|
| Explainer 类型 | 与模型类型匹配（参考 Step 1 表格） | Pass/Fail + 日志记录 |
| 背景样本数 | DL 模型 ≥ 100，KernelExplainer ≤ 100 | Pass/Fail |
| SHAP 值求和验证 | sum(SHAP) ≈ prediction - base_value（误差 < 0.01） | Pass/Fail，超阈值则告警 |
| 特征名对齐 | SHAP 计算使用的特征名与 config.json 中的 feature_list 一致 | Pass/Fail |
| 数据集 | SHAP 在测试集上计算，非训练集 | Pass/Fail |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| SHAP 分析脚本（每个实验一个） | `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/shap_analysis.py` | lab |

## 闸门确认 (Gate Check)
- [ ] 每个实验的 `lab/scripts/exp_l{LAYER}_{FE_ID}_{MODEL_ID}/shap_analysis.py` 已生成（对照实验列表逐项确认）
- [ ] SHAP Explainer 选择逻辑内嵌（TreeExplainer > LinearExplainer > DeepExplainer > KernelExplainer），根据模型类型自动匹配
- [ ] Summary Plot / Waterfall Plot（4 个典型样本）/ Dependence Plot（Top-5 特征）/ 排列重要性 四个分析模块齐全
- [ ] 防错检查逻辑齐全：Explainer 类型匹配、背景样本数合规（DL >= 100, Kernel <= 100）、SHAP 值求和验证（误差 < 0.01）、特征名对齐、数据集为测试集
- [ ] SHAP vs Permutation Importance 交叉对比逻辑存在（一致性判定 + 不一致时"两者都报告，标注需调查"）
- [ ] 可进入下一 Workflow
