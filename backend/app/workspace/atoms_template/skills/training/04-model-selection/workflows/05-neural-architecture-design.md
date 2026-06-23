# Workflow 05: Neural Architecture Design (DL 网络架构设计)

> 当候选模型中包含深度学习模型（需自定义 PyTorch `nn.Module` 的模型）时，为每个 DL 模型设计具体的网络架构代码。输出可嵌入训练脚本的 `.py` 网络定义文件和架构规格描述。本 Workflow 是条件执行的——如果候选模型中不包含 DL 模型，可跳过。

## 触发条件

本 Workflow 为**条件执行**。在 Workflow 02（模型匹配）完成后，检查候选模型清单：

| 检查项 | 判断标准 | 是否执行 |
|--------|---------|---------|
| 候选中是否含 DL 模型 | 包含 MLP（PyTorch）/ LSTM / TCN / Transformer / GCN / GAT / BERT / 等需要自定义网络类的模型 | 是 → 执行本 Workflow |
| 候选中仅含传统 ML 模型 | 仅 XGBoost / RF / SVM / Linear / Ridge / LogisticRegression 等 | 否 → 跳过本 Workflow，直接进入 Skill 完成确认 |

**DL 模型清单（需要本 Workflow）**：

| 模型类别 | 具体模型 | 网络类型 |
|---------|---------|---------|
| 表格 DNN | MLP / TabNet | 多层感知机 |
| 时序 DL | LSTM / GRU / TCN / iTransformer / N-BEATS / PatchTST | RNN/卷积/注意力 |
| 文本 DL | TextCNN / LSTM + Attention | 卷积/循环 |
| 图 DL | GCN / GAT / GraphSAGE / GIN | 图神经网络 |
| 通用 DL | 自定义 AutoML 发现的网络架构 | 自动搜索 |

## 前置依赖

- `lab/reports/task_profile.md`（Workflow 01 任务画像）
- `lab/reports/candidate_models.md`（Workflow 02 候选模型清单）
- `products/data/train.csv`（Phase 1 切分的原始训练数据，用于浅层特征分析）
- `products/reports/fe_report.md`（Phase 3 特征工程报告，含预期特征数范围）
- `products/reports/baseline_report.md`（Phase 2 基线/可学性评分）

## 执行步骤

### Step 1: 识别 DL 候选模型

从候选模型清单中提取所有需要自定义网络类的深度学习模型：

| 模型 ID | 模型名称 | 网络类别 | 任务类型 | 输入特征维度 | 输出维度 |
|---------|---------|---------|---------|-------------|---------|
| ${MODEL_ID_1} | MLP | DNN | 二分类/回归 | ${EXPECTED_FEATURES} | 1 / n_classes |
| ${MODEL_ID_2} | LSTM | RNN | 时序 | ${SEQ_LEN}, ${FEATURES_PER_STEP} | 1 |
| ${MODEL_ID_3} | TCN | Conv1D | 时序 | ${SEQ_LEN}, ${FEATURES_PER_STEP} | 1 |

**提取信息表**：

| 信息 | 来源 | 值 |
|------|------|----|
| 任务类型 | task_profile.md | 二分类/多分类/回归/时序 |
| 样本数 N | task_profile.md | ${N} |
| 预期特征数范围 | fe_report.md | [${P_MIN}, ${P_MAX}] |
| 可学性评分 | baseline_report.md | ${SCORE}/100 |
| 数据模态 | task_profile.md | 表格/时序/文本/图 |
| 时序序列长度 | data_profile.md（若有时序） | ${SEQ_LEN} |
| 类别数 | data_profile.md（若分类） | ${N_CLASSES} |
| GPU 可用性 | task_profile.md constraints | Yes/No |
| 推理延迟要求 | task_profile.md constraints | < ${LATENCY}ms |

### Step 2: 确定架构规模（Scale-Driven Architecture）

根据数据规模和任务类型，确定每个 DL 模型的架构规模上限：

#### 2.1 数据规模 → 架构规模映射

| 样本数 N | 最大层数 | 最大隐藏维度 | 最大参数总量 | 推荐正则化 |
|---------|---------|-------------|-------------|-----------|
| N < 1,000 | 2 层 | 64 | ≤ 5K | Dropout 0.3-0.5 + Weight Decay |
| 1K - 5K | 3 层 | 128 | ≤ 50K | Dropout 0.2-0.3 + BatchNorm |
| 5K - 50K | 5 层 | 256 | ≤ 500K | Dropout 0.1-0.2 + BatchNorm/LayerNorm |
| 50K - 500K | 8 层 | 512 | ≤ 5M | Dropout 0.1 + LayerNorm |
| > 500K | 12+ 层 | 1024 | ≤ 50M | Dropout 0.1 + LayerNorm + 残差连接 |

#### 2.2 任务类型 → 输出层设计

| 任务类型 | 输出层 | 激活函数 | 损失函数 |
|---------|--------|---------|---------|
| 二分类 | Linear(hidden, 1) | Sigmoid | BCELoss / BCEWithLogitsLoss |
| 多分类 (C 类) | Linear(hidden, C) | Softmax | CrossEntropyLoss |
| 回归 | Linear(hidden, 1) | None | MSELoss / SmoothL1Loss |
| 时序回归 (多步 H) | Linear(hidden, H) | None | MSELoss |
| 多标签分类 (L 标签) | Linear(hidden, L) | Sigmoid | BCEWithLogitsLoss |

#### 2.3 数据模态 → 网络类型选择

| 数据模态 | 网络类型 | 核心组件 | 适用场景 |
|---------|---------|---------|---------|
| 表格 | DNN (MLP) | Linear → BatchNorm → ReLU → Dropout | 非线性信号主导 |
| 时序 | LSTM / GRU | nn.LSTM + Linear | 长序列依赖 |
| 时序 | TCN | nn.Conv1d 残差块 | 中短期依赖、并行训练 |
| 时序 | Transformer | Multi-Head Self-Attention + FFN | 长序列多变量 |
| 文本 | TextCNN | nn.Conv1d + MaxPool | 短文本分类 |
| 图 | GCN / GAT | GraphConv / GATConv | 图结构数据 |

### Step 3: 为每个 DL 模型生成架构代码

#### 3.1 MLP / DNN 架构（表格数据）

**模板参考**: `templates/architecture_code.py.tpl`（MLP 分支）

根据 Step 2 的规模约束，生成 MLP 网络类：

```python
# architecture_code_mlp.py — 根据数据规模和任务类型自适应

class MLPModel(nn.Module):
    """
    多层感知机 (MLP) 网络架构
    ==========================================
    任务类型: ${TASK_TYPE}
    输入维度: ${INPUT_DIM}
    输出维度: ${OUTPUT_DIM}
    隐藏层结构: ${HIDDEN_LAYERS}
    激活函数: ReLU
    正则化: BatchNorm + Dropout(${DROPOUT_RATE})
    参数总量: ~${TOTAL_PARAMS}
    数据规模: N=${N} → ${ARCH_SCALE}
    
    设计依据:
    - 数据规模 N=${N}，可学性评分 ${SCORE}/100
    - correlation_report: 信号特性为 ${SIGNAL_TYPE}
    - fe_report: 预期特征数 [${P_MIN}, ${P_MAX}]
    """
    
    def __init__(self, input_dim=${INPUT_DIM}, output_dim=${OUTPUT_DIM},
                 hidden_dims=${HIDDEN_LAYERS}, dropout_rate=${DROPOUT_RATE}):
        super().__init__()
        layers = []
        prev_dim = input_dim
        for h_dim in hidden_dims:
            layers.extend([
                nn.Linear(prev_dim, h_dim),
                nn.BatchNorm1d(h_dim),
                nn.ReLU(),
                nn.Dropout(dropout_rate),
            ])
            prev_dim = h_dim
        layers.append(nn.Linear(prev_dim, output_dim))
        self.network = nn.Sequential(*layers)
    
    def forward(self, x):
        return self.network(x)
```

**参数确定表**：

| 参数 | N < 5K | 5K - 50K | > 50K |
|------|--------|----------|-------|
| hidden_dims | [64, 32] | [128, 64, 32] | [256, 128, 64] |
| dropout_rate | 0.3 | 0.2 | 0.1 |
| 初始化 | kaiming_normal | kaiming_normal | kaiming_normal |

#### 3.2 LSTM 架构（时序数据）

**模板参考**: `templates/architecture_code.py.tpl`（LSTM 分支）

```python
# architecture_code_lstm.py — LSTM 时序网络架构

class LSTMModel(nn.Module):
    """
    LSTM (Long Short-Term Memory) 网络架构
    ==========================================
    任务类型: ${TASK_TYPE}（时序${REGRESSION_OR_CLASSIFICATION}）
    输入维度: (batch, seq_len=${SEQ_LEN}, input_size=${FEATURES_PER_STEP})
    隐藏维度: ${HIDDEN_SIZE}
    LSTM 层数: ${NUM_LAYERS}
    Dropout: ${DROPOUT_RATE}
    双向: ${BIDIRECTIONAL}
    注意力层: ${HAS_ATTENTION}（是/否）
    输出维度: ${OUTPUT_DIM}
    参数总量: ~${TOTAL_PARAMS}
    
    设计依据:
    - 数据规模 N=${N} 序列，序列长度 ${SEQ_LEN}
    - data_profile: 采样频率 ${FREQ}, 季节性 ${SEASONALITY}
    - correlation_report: 时序自相关特性 ${ACF_RESULT}
    """
    
    def __init__(self, input_size=${FEATURES_PER_STEP}, hidden_size=${HIDDEN_SIZE},
                 num_layers=${NUM_LAYERS}, output_dim=${OUTPUT_DIM},
                 dropout_rate=${DROPOUT_RATE}, bidirectional=${BIDIRECTIONAL}):
        super().__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout_rate if num_layers > 1 else 0,
            bidirectional=bidirectional,
        )
        direction_mult = 2 if bidirectional else 1
        self.attention = nn.Sequential(
            nn.Linear(hidden_size * direction_mult, hidden_size),
            nn.Tanh(),
            nn.Linear(hidden_size, 1),
        )
        self.fc = nn.Linear(hidden_size * direction_mult, output_dim)
        self.dropout = nn.Dropout(dropout_rate)
    
    def forward(self, x):
        # x: (batch, seq_len, input_size)
        lstm_out, (h_n, c_n) = self.lstm(x)
        # 注意力加权
        attn_weights = torch.softmax(self.attention(lstm_out), dim=1)
        context = torch.sum(attn_weights * lstm_out, dim=1)
        context = self.dropout(context)
        out = self.fc(context)
        return out
```

**参数确定表**：

| 参数 | 短序列 (seq ≤ 24) | 中序列 (24 < seq ≤ 100) | 长序列 (seq > 100) |
|------|-------------------|------------------------|-------------------|
| hidden_size | 32 | 64 | 128 |
| num_layers | 1 | 2 | 2-3 |
| dropout_rate | 0.2 | 0.2 | 0.1 |
| bidirectional | False | False | True（需要全局上下文） |

#### 3.3 TCN 架构（时序数据）

```python
# architecture_code_tcn.py — TCN 时序网络架构

class TCNBlock(nn.Module):
    """TCN 残差块"""
    def __init__(self, in_channels, out_channels, kernel_size=3, dropout=0.1):
        super().__init__()
        padding = (kernel_size - 1)  # 因果卷积 padding
        self.conv1 = nn.Conv1d(in_channels, out_channels, kernel_size,
                               padding=padding, dilation=1)
        self.conv2 = nn.Conv1d(out_channels, out_channels, kernel_size,
                               padding=padding, dilation=2)
        self.norm1 = nn.BatchNorm1d(out_channels)
        self.norm2 = nn.BatchNorm1d(out_channels)
        self.dropout = nn.Dropout(dropout)
        self.relu = nn.ReLU()
        self.downsample = nn.Conv1d(in_channels, out_channels, 1) \
            if in_channels != out_channels else None
    
    def forward(self, x):
        # x: (batch, channels, seq_len)
        out = self.conv1(x)
        out = self.norm1(out[:, :, :-self.conv1.padding[0]])
        out = self.relu(out)
        out = self.dropout(out)
        out = self.conv2(out)
        out = self.norm2(out[:, :, :-self.conv2.padding[0]])
        res = x if self.downsample is None else self.downsample(x)
        return self.relu(out + res[:, :, :out.shape[2]])


class TCNModel(nn.Module):
    """
    TCN (Temporal Convolutional Network) 网络架构
    ==========================================
    任务类型: ${TASK_TYPE}（时序）
    输入通道: ${FEATURES_PER_STEP}
    通道配置: ${CHANNELS}
    卷积核大小: ${KERNEL_SIZE}
    Dropout: ${DROPOUT_RATE}
    参数总量: ~${TOTAL_PARAMS}
    """
    
    def __init__(self, input_channels=${FEATURES_PER_STEP},
                 channels=${CHANNELS}, kernel_size=${KERNEL_SIZE},
                 output_dim=${OUTPUT_DIM}, dropout_rate=${DROPOUT_RATE}):
        super().__init__()
        layers = []
        in_ch = input_channels
        for ch in channels:
            layers.append(TCNBlock(in_ch, ch, kernel_size, dropout_rate))
            in_ch = ch
        self.network = nn.Sequential(*layers)
        self.fc = nn.Linear(channels[-1], output_dim)
    
    def forward(self, x):
        # x: (batch, seq_len, features) → (batch, features, seq_len)
        x = x.transpose(1, 2)
        out = self.network(x)
        out = out[:, :, -1]  # 取最后一个时间步
        return self.fc(out)
```

#### 3.4 Transformer / Self-Attention 架构

```python
# architecture_code_transformer.py — Transformer 时序网络架构

class SelfAttentionBlock(nn.Module):
    """自注意力块（轻量版，适合表格/时序）"""
    def __init__(self, d_model=64, n_heads=4, d_ff=128, dropout=0.1):
        super().__init__()
        self.attention = nn.MultiheadAttention(d_model, n_heads, dropout=dropout, batch_first=True)
        self.norm1 = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(
            nn.Linear(d_model, d_ff),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(d_ff, d_model),
        )
        self.norm2 = nn.LayerNorm(d_model)
        self.dropout = nn.Dropout(dropout)
    
    def forward(self, x):
        attn_out, _ = self.attention(x, x, x)
        x = self.norm1(x + self.dropout(attn_out))
        ff_out = self.ff(x)
        x = self.norm2(x + self.dropout(ff_out))
        return x


class TransformerModel(nn.Module):
    """
    Transformer 网络架构（轻量版，适合 AutoML 场景）
    ==========================================
    任务类型: ${TASK_TYPE}
    输入维度: ${INPUT_DIM} 或 (batch, seq_len, ${FEATURES_PER_STEP})
    d_model: ${D_MODEL}
    n_heads: ${N_HEADS}
    n_layers: ${N_LAYERS}
    d_ff: ${D_FF}
    Dropout: ${DROPOUT_RATE}
    位置编码: ${POS_ENCODING}（可学习/正弦余弦）
    参数总量: ~${TOTAL_PARAMS}
    """
    
    def __init__(self, input_dim=${INPUT_DIM}, d_model=${D_MODEL},
                 n_heads=${N_HEADS}, n_layers=${N_LAYERS},
                 d_ff=${D_FF}, output_dim=${OUTPUT_DIM},
                 dropout_rate=${DROPOUT_RATE}, seq_len=${SEQ_LEN}):
        super().__init__()
        self.input_proj = nn.Linear(input_dim, d_model)
        self.pos_encoding = nn.Parameter(
            torch.randn(1, seq_len, d_model) * 0.02
        )
        self.layers = nn.ModuleList([
            SelfAttentionBlock(d_model, n_heads, d_ff, dropout_rate)
            for _ in range(n_layers)
        ])
        self.fc = nn.Linear(d_model, output_dim)
        self.dropout = nn.Dropout(dropout_rate)
    
    def forward(self, x):
        # x: (batch, seq_len, input_dim) 或 (batch, 1, input_dim) 表格数据
        x = self.input_proj(x)
        x = x + self.pos_encoding[:, :x.shape[1], :]
        x = self.dropout(x)
        for layer in self.layers:
            x = layer(x)
        # 全局平均池化
        x = x.mean(dim=1)
        return self.fc(x)
```

#### 3.5 GCN / GAT 架构（图数据）

```python
# architecture_code_gcn.py — GCN 图神经网络架构

class GCNModel(nn.Module):
    """
    GCN (Graph Convolutional Network) 网络架构
    ==========================================
    任务类型: ${TASK_TYPE}（图${CLASSIFICATION_OR_REGRESSION}）
    节点特征维度: ${NODE_FEATURE_DIM}
    隐藏通道: ${HIDDEN_CHANNELS}
    GCN 层数: ${NUM_LAYERS}
    Dropout: ${DROPOUT_RATE}
    激活函数: ReLU
    参数总量: ~${TOTAL_PARAMS}
    
    注意: 需要 torch_geometric 库
    """
    
    def __init__(self, num_features=${NODE_FEATURE_DIM},
                 hidden_channels=${HIDDEN_CHANNELS},
                 num_classes=${OUTPUT_DIM},
                 num_layers=${NUM_LAYERS},
                 dropout_rate=${DROPOUT_RATE}):
        super().__init__()
        from torch_geometric.nn import GCNConv
        self.convs = nn.ModuleList()
        self.convs.append(GCNConv(num_features, hidden_channels))
        for _ in range(num_layers - 2):
            self.convs.append(GCNConv(hidden_channels, hidden_channels))
        self.convs.append(GCNConv(hidden_channels, num_classes))
        self.dropout = nn.Dropout(dropout_rate)
    
    def forward(self, x, edge_index):
        for conv in self.convs[:-1]:
            x = conv(x, edge_index)
            x = torch.relu(x)
            x = self.dropout(x)
        x = self.convs[-1](x, edge_index)
        return x
```

### Step 4: 生成架构规格 JSON

为每个 DL 模型生成 `architecture_spec.json`，记录架构的完整元数据：

```json
{
  "version": "1.0",
  "generated_at": "${TIMESTAMP}",
  "models": [
    {
      "model_id": "${MODEL_ID}",
      "model_name": "${MODEL_NAME}",
      "architecture_type": "MLP/LSTM/TCN/Transformer/GCN",
      "code_file": "lab/scripts/architecture_code_${model_id}.py",
      "input_spec": {
        "input_dim": ${INPUT_DIM},
        "seq_len": ${SEQ_LEN},
        "features_per_step": ${FEATURES_PER_STEP},
        "num_classes": ${NUM_CLASSES}
      },
      "architecture_spec": {
        "hidden_dims": ${HIDDEN_DIMS},
        "num_layers": ${NUM_LAYERS},
        "hidden_size": ${HIDDEN_SIZE},
        "d_model": ${D_MODEL},
        "n_heads": ${N_HEADS},
        "activation": "${ACTIVATION}",
        "normalization": "BatchNorm/LayerNorm",
        "dropout_rate": ${DROPOUT_RATE},
        "bidirectional": ${BIDIRECTIONAL},
        "has_attention": ${HAS_ATTENTION}
      },
      "output_spec": {
        "output_dim": ${OUTPUT_DIM},
        "task_type": "${TASK_TYPE}",
        "loss_function": "${LOSS_FUNCTION}"
      },
      "complexity": {
        "total_parameters": ${TOTAL_PARAMS},
        "estimated_memory_mb": ${MEMORY_MB},
        "estimated_flops": ${FLOPS}
      },
      "design_rationale": {
        "data_scale": "N=${N}",
        "scale_recommendation": "${ARCH_SCALE}",
        "signal_type": "${SIGNAL_TYPE}",
        "regularization_choice": "${REG_REASON}"
      }
    }
  ]
}
```

### Step 5: 生成模型选型报告的 DL 架构章节

在 `products/reports/model_selection_report.md` 中追加"深度学习架构详情"章节：

```markdown
## 7. 深度学习架构详情

> 由 Workflow 05 生成，仅当候选模型中包含 DL 模型时存在。

### 7.1 架构概览

| 模型 | 架构类型 | 层数 | 隐藏维度 | 参数量 | 正则化 | 代码文件 |
|------|---------|------|---------|--------|--------|---------|
| ${MODEL1} | ${ARCH_TYPE1} | ${LAYERS1} | ${HIDDEN1} | ${PARAMS1} | ${REG1} | ${CODE_FILE1} |
| ${MODEL2} | ${ARCH_TYPE2} | ${LAYERS2} | ${HIDDEN2} | ${PARAMS2} | ${REG2} | ${CODE_FILE2} |

### 7.2 架构设计依据

- **数据规模适配**: N=${N} → 推荐架构规模: ${ARCH_SCALE}
- **信号特性**: ${SIGNAL_TYPE} → 选择 ${ARCH_TYPE} 的理由
- **正则化策略**: ${REG_STRATEGY}
- **可学性评分**: ${SCORE}/100 → 架构复杂度控制

### 7.3 参数总量对比

| 模型 | 参数量 | 可学性评分 | 过拟合风险 |
|------|--------|-----------|-----------|
| ${MODEL1} | ${PARAMS1} | ${SCORE} | 低/中/高 |

### 7.4 训练配置建议

| 模型 | 学习率 | Batch Size | Epochs | Early Stopping Patience | 优化器 |
|------|--------|-----------|--------|------------------------|--------|
| ${MODEL1} | ${LR1} | ${BS1} | ${EPOCHS1} | ${PATIENCE1} | ${OPTIMIZER1} |
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| MLP 网络架构代码（若候选含 MLP） | `lab/scripts/architecture_code_mlp.py` | lab |
| LSTM 网络架构代码（若候选含 LSTM） | `lab/scripts/architecture_code_lstm.py` | lab |
| TCN 网络架构代码（若候选含 TCN） | `lab/scripts/architecture_code_tcn.py` | lab |
| Transformer 网络架构代码（若候选含 Transformer） | `lab/scripts/architecture_code_transformer.py` | lab |
| GCN/GAT 网络架构代码（若候选含 GCN/GAT） | `lab/scripts/architecture_code_gcn.py` | lab |
| 架构规格描述（JSON） | `lab/reports/architecture_spec.json` | lab |
| DL 架构详情章节 | 追加写入 `products/reports/model_selection_report.md` | products |

## 闸门确认 (Gate Check)
- [ ] 条件判断已执行（若候选不含 DL 模型，本 Workflow 标记为跳过并说明原因）
- [ ] 每个 DL 候选模型的架构代码文件已生成（`lab/scripts/architecture_code_{model_id}.py`），包含完整的 `nn.Module` 类定义和 docstring（任务类型、输入/输出维度、参数总量、设计依据）
- [ ] 架构规模遵循数据规模映射表（N < 1K→2层/64dim/5K params max，1K-5K→3层/128dim/50K max，5K-50K→5层/256dim/500K max 等）
- [ ] 输出层设计匹配任务类型（二分类→Sigmoid+BCE，多分类→Softmax+CE，回归→无激活+MSE/SmoothL1）
- [ ] `lab/reports/architecture_spec.json` 已生成，每个模型包含 input_spec、architecture_spec、output_spec、complexity、design_rationale 全部字段
- [ ] `products/reports/model_selection_report.md` 中的 WF05 占位标记已被替换为实际 DL 架构详情章节（含架构概览表、设计依据、参数总量对比、训练配置建议）
- [ ] 可进入下一 Workflow
