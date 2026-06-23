# Workflow 02: Model Library Matching & Candidate Filtering

> 基于任务画像，从模型库中逐级过滤，筛选出 3-6 个候选模型。

## 前置依赖

- `lab/reports/task_profile.md`（Workflow 01 任务画像）
- 模型库参考（`references/model_zoo.md` 或内置知识）

## 执行步骤

### Step 1: 加载模型库

加载模型能力矩阵，获取每个模型的任务适配、数据模态、数据规模、计算资源需求：

| 模型 | 任务适配 | 数据模态 | 最小样本量 | GPU 需求 | 可解释性 | 推理延迟 |
|------|---------|---------|-----------|---------|---------|---------|
| ${MODEL1} | ${TASKS1} | ${MODALITIES1} | ${MIN_N1} | Yes/No | High/Med/Low | ${LATENCY1}ms |

### Step 2: 逐级过滤

执行四级过滤流水线：

#### 2.1 任务类型过滤

排除不适用于当前任务类型的模型：

| 模型 | 支持的任务类型 | 当前任务 | 是否保留 |
|------|-------------|---------|---------|
| ${MODEL1} | ${SUPPORTED1} | ${CURRENT_TASK} | Yes/No |

**任务类型适配表**：

| 当前任务类型 | 第一梯队（优先） | 第二梯队（备选） |
|-------------|---------------|----------------|
| 表格二分类 | XGBoost, LightGBM, CatBoost, LogisticRegression | MLP, TabNet |
| 表格多分类 | XGBoost, LightGBM, CatBoost, RandomForest | MLP, TabNet |
| 表格回归 | XGBoost, LightGBM, CatBoost, Ridge, RandomForest | MLP |
| 时序回归 | iTransformer, PatchTST, TCN, LSTM, N-BEATS | TimeMixer, Linear |
| 时序分类 | LSTM, TCN, Transformer | InceptionTime |
| 文本分类 | BERT, RoBERTa, DeBERTa, fastText | TextCNN, LSTM |
| 图分类 | GCN, GAT, GraphSAGE | GIN, SGC |

#### 2.2 数据模态过滤

| 数据模态 | 排除模型类别 | 理由 |
|---------|-------------|------|
| 表格 | RNN/Transformer（序列专用） | 无时间结构 |
| 文本 | 纯序列模型 | 无序列信息 |
| 图 | 非图结构模型 | 需要图拓扑 |

#### 2.3 数据规模过滤

| 样本量区间 | 排除模型 | 排除理由 |
|-----------|---------|---------|
| N < 1,000 | 大型 DL（Transformer） | 过拟合风险高 |
| 1K - 50K | 大型 Transformer（BERT-large） | 数据不足以训练 |
| 50K - 500K | 无 | 大部分模型可用 |
| > 500K | SVM/kNN | O(n²) 训练复杂度 |

#### 2.4 约束条件过滤

| 约束 | 排除/降权模型 | 理由 |
|------|-------------|------|
| 无 GPU | 大型 Transformer | 训练不可行 |
| 低延迟 < 10ms | 深度模型（层数 > 20） | 推理超时 |
| 强可解释性 | 深度学习黑盒 | 不满足业务需求 |
| 模型大小 < 100MB | 大型预训练模型 | 部署受限 |

### Step 3: 候选模型选择（3-6 个）

按三个角色分工选择候选模型：

#### 3.1 基线模型（1-2 个）

| 数据模态 | 分类基线 | 回归基线 | 选择理由 |
|---------|---------|---------|---------|
| 表格 | LogisticRegression / DummyClassifier | Ridge / DummyRegressor | 简单快速，性能下限 |
| 时序 | SeasonalNaive / ARIMA | Naive / ARIMA | 时序基准 |
| 文本 | TF-IDF + LogisticRegression | TF-IDF + Ridge | 文本基准 |
| 图 | 节点度+LR | 节点度+Ridge | 图结构基准 |

**基线模型记录表**：

| 模型 | 选择理由 | 预期表现 |
|------|---------|---------|
| ${BASELINE1} | ${REASON1} | ${EXPECTED1} |

#### 3.2 主力候选模型（2-3 个）

| 模型 | 选择理由 | 预期优势 | 预期风险 |
|------|---------|---------|---------|
| ${MAIN1} | ${REASON1} | ${ADVANTAGE1} | ${RISK1} |
| ${MAIN2} | ${REASON2} | ${ADVANTAGE2} | ${RISK2} |

**选择理由必须关联数据特征**：
- "XGBoost 选择: correlation_report 显示 MI > |Pearson|，数据含非线性信号，树模型天然适合"
- "LightGBM 选择: N=${N} > 50K，LightGBM 的直方图算法在大数据上训练快"

#### 3.3 探索性模型（1-2 个）

| 模型 | 选择理由 | 期望验证的假设 |
|------|---------|--------------|
| ${EXPLOR1} | ${REASON1} | ${HYPOTHESIS1} |

**探索方向示例**：
- "深度学习 vs 树模型"：MLP（表格）→ 验证非线性信号是否被 DL 更好捕捉
- "简单模型是否足够"：RandomForest → 验证是否需要复杂模型
- "预训练迁移有效性"：预训练 BERT 微调 → 验证迁移学习增益
- "图结构信号"：GNN → 验证图拓扑是否提供额外预测力

### Step 4: 排除模型记录

记录被排除的模型及其排除原因：

| 模型 | 排除原因 | 关联约束 |
|------|---------|---------|
| ${EXCLUDED1} | ${REASON1} | ${CONSTRAINT1} |

**排除原因模板**：
- "SVM 排除: N=${N}, 训练复杂度 O(n²) 过高，预计训练时间 > ${TIME}h"
- "BERT 排除: 文本平均长度 ${LEN} 词, BERT 需要更长上下文以发挥优势"
- "TabNet 排除: 可解释性要求高, TabNet 的注意力权重解释不如树模型 SHAP 直观"

### Step 5: 候选模型最终清单

| 角色 | 模型 | 匹配度 | 选择理由摘要 |
|------|------|--------|-------------|
| 基线 | ${MODEL1} | ${SCORE1} | ${REASON1} |
| 主力 | ${MODEL2} | ${SCORE2} | ${REASON2} |
| 主力 | ${MODEL3} | ${SCORE3} | ${REASON3} |
| 探索 | ${MODEL4} | ${SCORE4} | ${REASON4} |

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 候选模型清单 | `lab/reports/candidate_models.md` | lab |
| 排除模型清单 | 写入上述文件 | lab |

## 闸门确认 (Gate Check)
- [ ] `lab/reports/candidate_models.md` 已生成
- [ ] 四级过滤流水线全部执行并记录（任务类型过滤、数据模态过滤、数据规模过滤、约束条件过滤），每级有保留/排除数量和理由
- [ ] 候选模型 3-6 个，覆盖基线（1-2 个）、主力（2-3 个）、探索（1-2 个）三个角色
- [ ] 每个候选模型的选择理由关联了具体数据特征（如 correlation_report 的 MI/Pearson 对比、N 值、信号特性）
- [ ] 排除模型清单已记录，每个排除项关联了约束条件和数据特征
- [ ] 候选模型最终清单含匹配度评分和理由摘要
- [ ] 可进入下一 Workflow
