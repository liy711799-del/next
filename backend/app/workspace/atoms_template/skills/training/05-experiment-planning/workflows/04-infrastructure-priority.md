# Workflow 04: 基础设施规划与执行优先级 (Infrastructure Planning & Execution Priority)

> 为每层实验估算资源需求（CPU/GPU/内存/预计耗时），标注实验间的并行可行性，生成运行命令模板。

## 前置依赖

- `lab/planning/layered_strategy_draft.json`（Workflow 01-03 完整分层策略草稿）
- `products/experiments/experiment_plan.md`（Workflow 01-03 分层策略摘要）
- `products/reports/model_selection_report.md`（Phase 4 模型选型，含模型资源需求描述）
- `products/reports/data_profile_report.md`（Phase 1 数据画像，含样本数 N、特征数）

## 执行步骤

### Step 1: 为每层实验估算资源需求

根据模型类型、数据规模、搜索空间，估算每层实验的资源需求：

| 层 | 模型类别 | 预估单实验耗时 | GPU 需求 | 内存需求 | 并行可行性 |
|----|---------|-------------|---------|---------|-----------|
| Layer 1（信号验证） | 线性/MLP/XGBoost | 分钟级（1-5 min） | 无 | < 2GB | 3 实验可并行 |
| Layer 2（预处理） | Layer 1 最优模型 | 分钟级（1-5 min） | 无 | < 4GB | 同模型可并行，跨子层串行 |
| Layer 3（特征） | Layer 1 最优模型 | 分钟级（1-5 min） | 无 | < 4GB | 同模型可并行，跨子层串行 |
| Layer 4（模型架构） | LSTM/TCN/iTransformer | 小时级（1-4 h） | 需要 ≥ 8GB VRAM | 4-16GB | 不同模型可并行，跨子层串行 |
| Layer 5（超参精调） | Layer 4 最优模型 | 小时级（0.5-2 h/组） | 需要 ≥ 8GB VRAM | 4-16GB | 同模型不同超参可并行 |

**估算公式**：
- 线性/树模型：耗时 ≈ O(N × p × n_estimators) / CPU_cores
- DL 模型：耗时 ≈ O(N × hidden_size × num_layers × epochs) / GPU_TFLOPS
- 内存：树模型 ≈ O(N × p × n_estimators × 4 bytes)；DL 模型 ≈ O(batch_size × hidden_size × num_layers × 4 bytes) + 模型权重

### Step 2: 定义执行优先级

实验组按以下优先级排序：

| 优先级 | 范围 | 模型角色 | 说明 |
|--------|------|---------|------|
| P1 | Layer 1 全部 | 基线 + 主力代表 + 探索代表 | 最先执行，决定是否继续 |
| P2 | Layer 2 子层 2a | Layer 1 最优模型 | 预处理对比，影响后续所有层 |
| P3 | Layer 2 子层 2b+2c | Layer 1 最优模型 | 依赖 2a 结果 |
| P4 | Layer 3 全部 | Layer 1+2 最优配置 | 特征对比，依赖 Layer 2 结果 |
| P5 | Layer 4 子层 4a | 候选模型 | 模型架构对比，依赖 Layer 3 结果 |
| P6 | Layer 4 子层 4b-4d | Layer 4a 最优模型 | 目标/损失/窗口对比，依赖 4a 结果 |
| P7 | Layer 5 全部 | Layer 4 最优架构 | 超参精调，依赖 Layer 4 结果 |

### Step 3: 生成运行命令模板

为每层实验生成运行命令模板：

```bash
# Layer 1 实验运行命令
python lab/scripts/exp_l1_linear/train.py --config lab/scripts/exp_l1_linear/config.json --seed 42
python lab/scripts/exp_l1_mlp/train.py --config lab/scripts/exp_l1_mlp/config.json --seed 42
python lab/scripts/exp_l1_xgboost/train.py --config lab/scripts/exp_l1_xgboost/config.json --seed 42

# Layer 2 实验运行命令（使用 Layer 1 最优模型 + 不同预处理）
python lab/scripts/exp_l2_r2/train.py --config lab/scripts/exp_l2_r2/config.json --seed 42
...
```

### Step 4: 定义并行执行策略

```json
{
  "infrastructure_plan": {
    "execution_priority": [
      {
        "priority": "P1",
        "layer_id": 1,
        "experiments": ["exp_l1_linear", "exp_l1_mlp", "exp_l1_xgboost"],
        "parallel": true,
        "estimated_total_time": "5 min",
        "gpu_required": false,
        "min_resources": {"cpu_cores": 4, "memory_gb": 4},
        "reason": "信号验证，决定是否继续"
      },
      {
        "priority": "P2",
        "layer_id": 2,
        "sub_layer_id": "2a",
        "experiments": ["exp_l2_r2", "exp_l2_r3", "exp_l2_r4"],
        "parallel": true,
        "estimated_total_time": "5 min",
        "gpu_required": false,
        "depends_on_layer": 1,
        "min_resources": {"cpu_cores": 4, "memory_gb": 8},
        "reason": "降采样对比，选出最优后进入 2b"
      },
      ...
    ],
    "total_estimated_experiments": 40,
    "total_estimated_time": {
      "sequential_layers": "~8 hours (Layer 4 DL models dominate)",
      "with_full_parallel": "~3 hours (Layer 4/5 models run in parallel)"
    },
    "gpu_requirements": {
      "layers_requiring_gpu": [4, 5],
      "min_gpu_vram_gb": 8,
      "recommended_gpu": "NVIDIA A100 / V100 / RTX 3090+"
    },
    "cpu_requirements": {
      "layers_requiring_cpu_only": [1, 2, 3],
      "min_cpu_cores": 4,
      "recommended_cpu_cores": 16
    }
  }
}
```

### Step 5: 填写基础设施规划摘要

在 `experiment_plan.md` 中生成人类可读的摘要：

```markdown
## 基础设施规划

### 资源需求估算
| 层 | 实验数 | 单实验耗时 | GPU | 内存 | 本层总耗时 |
|----|--------|-----------|-----|------|-----------|
| Layer 1 | 3 | 1-5 min | 无 | < 2GB | 5 min（并行） |
| Layer 2 | 7 | 1-5 min | 无 | < 4GB | 15 min（串行子层） |
| Layer 3 | 5 | 1-5 min | 无 | < 4GB | 15 min（串行子层） |
| Layer 4 | 10 | 1-4 h | ≥ 8GB VRAM | 4-16GB | 4-12 h |
| Layer 5 | 15 | 0.5-2 h | ≥ 8GB VRAM | 4-16GB | 3-8 h |
| **合计** | **40** | — | — | — | **~8-30 h** |

### GPU 需求
- Layer 1-3：纯 CPU 即可
- Layer 4-5：需要 GPU ≥ 8GB VRAM（推荐 A100/V100/RTX 3090+）

### 并行策略
- 同层内相同模型的不同实验：可并行
- 同层内不同模型的不同实验：可并行
- 跨层实验：必须串行（后层依赖前层最优配置）
```

## 产出物

| 文件 | 路径 | 类型 |
|------|------|------|
| 基础设施规划结果（中间产物） | 写入 `lab/planning/layered_strategy_draft.json` 的 `infrastructure_plan` 字段 | lab |
| 基础设施规划摘要（人类可读） | 写入 `products/experiments/experiment_plan.md` 的"基础设施规划"章节 | products |

## 闸门（确认后进入下一 Workflow）

进入 `workflows/05-plan-assembly.md` 前，必须确认：

- [ ] 每层实验的资源需求已估算（耗时、GPU、内存）
- [ ] 执行优先级已定义（P1-P7）
- [ ] 运行命令模板已生成（每层实验都有对应的 python 命令）
- [ ] 并行策略已定义（同层可并行、跨层必须串行）
- [ ] GPU 需求已标注（哪些层需要 GPU、最小 VRAM 要求）
- [ ] CPU 需求已标注（最小/推荐 CPU 核心数）
- [ ] 总耗时估算已给出（全串行 vs 层内并行的两种场景）
- [ ] 基础设施规划摘要已写入 experiment_plan.md
- [ ] 确认记录已填写
