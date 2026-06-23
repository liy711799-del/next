# 神经网络架构模式参考

> 参考文件，被 `@model-selection` Workflow 05 引用。

## 架构规模选择指南

### 基于数据规模

| 样本数 N | 推荐架构 | 最大参数 | 过拟合风险 | 训练时间预估 |
|---------|---------|---------|-----------|-------------|
| N < 1,000 | 浅层 DNN (2 层, ≤ 64 维) | ≤ 5K | 高 | < 1 min |
| 1K - 5K | 浅-中层 DNN (2-3 层, ≤ 128 维) | ≤ 50K | 中 | 1-5 min |
| 5K - 50K | 中等 DNN (3-5 层, ≤ 256 维) | ≤ 500K | 低 | 5-30 min |
| 50K - 500K | 中等-深层 (5-8 层, ≤ 512 维) | ≤ 5M | 低 | 30 min - 2h |
| > 500K | 深层 (8+ 层, ≤ 1024 维) | ≤ 50M | 低 | 2h+ |

### 基于任务类型

| 任务类型 | 推荐架构 | 理由 |
|---------|---------|------|
| 表格分类/回归 | MLP (2-5 层) | 表格数据无空间/时序结构，全连接足够 |
| 短序列时序 (< 50 步) | LSTM (1-2 层) 或 GRU | 短序列 RNN 效果好，TCN 并行更快 |
| 中长序列 (50-500 步) | TCN (3-5 残差块) 或 LSTM (2-3 层) | TCN 并行训练快，LSTM 长依赖更强 |
| 长序列多变量 (> 500 步) | 轻量 Transformer (2-4 层, d_model=64-256) | 自注意力捕获全局依赖 |
| 文本分类 | TextCNN 或轻量 LSTM | 文本局部模式为主，无需完整 BERT |
| 图分类/回归 | GCN (2-3 层) 或 GAT (2 层, 4 头) | 图结构需要消息传递 |

## 正则化选择指南

| 场景 | 推荐正则化 | 参数建议 |
|------|-----------|---------|
| N < 5K, 高过拟合风险 | Dropout 0.3-0.5 + Weight Decay 1e-3 | 强正则化 |
| 5K - 50K | Dropout 0.2 + BatchNorm | 中等正则化 |
| > 50K | Dropout 0.1 + BatchNorm/LayerNorm | 弱正则化 |
| 时序模型 | 时序 Dropout + LayerNorm | 保持序列信息 |
| Transformer | Dropout + LayerNorm + 残差连接 | 标准配置 |
| GCN | Graph Dropout + 权重衰减 | 防止邻居爆炸 |

## 激活函数选择

| 场景 | 推荐 | 理由 |
|------|------|------|
| 标准 MLP | ReLU | 计算快、梯度稳定 |
| 深层网络 (> 5 层) | GELU 或 LeakyReLU | 减少死神经元 |
| 时序 (LSTM/GRU) | Tanh (内置) + ReLU (FC 层) | 标准配置 |
| Transformer | GELU | 原始论文推荐 |
| 回归输出层 | Linear (无激活) | 允许任意范围 |
| 二分类输出层 | Sigmoid 或 Linear + BCEWithLogits | 数值稳定性 |
| 多分类输出层 | Softmax 或 Linear + CrossEntropy | 概率归一化 |

## 优化器选择

| 场景 | 推荐 | 学习率 |
|------|------|--------|
| MLP (表格) | AdamW | 1e-3 ~ 3e-4 |
| LSTM/TCN | Adam | 1e-3 ~ 5e-4 |
| Transformer | AdamW + Warmup | 1e-4 ~ 5e-5 |
| GCN/GAT | Adam | 1e-2 ~ 5e-3 |
| 小样本微调 | SGD + Momentum | 1e-2 ~ 1e-3 |

## 损失函数选择

| 任务 | 损失函数 | 适用场景 |
|------|---------|---------|
| 二分类 | BCEWithLogitsLoss | 数值稳定，推荐 |
| 多分类 | CrossEntropyLoss | 标准配置 |
| 回归 | MSELoss | 标准回归 |
| 回归（鲁棒） | SmoothL1Loss | 对离群值鲁棒 |
| 类别不平衡 | FocalLoss / WeightedCrossEntropy | 不平衡场景 |
| 时序 | MSELoss + 方向损失 | 同时优化值和方向 |
