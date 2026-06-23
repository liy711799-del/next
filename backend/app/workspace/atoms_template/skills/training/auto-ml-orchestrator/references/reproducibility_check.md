# Reproducibility Check — 可复现性验证

## 目标

确保任何人在任何时间、任何机器上，使用相同的代码和数据，能够复现完全相同的实验结果。

## 验证清单

### 1. 随机性控制

- [ ] **全局随机种子**: `set_seed(42)` 在所有脚本入口处调用
- [ ] **固定 numpy 种子**: `np.random.seed(seed)`
- [ ] **固定 Python random**: `random.seed(seed)`
- [ ] **固定 PyTorch 种子**: `torch.manual_seed(seed)`, `torch.cuda.manual_seed_all(seed)`
- [ ] **PyTorch 确定性**: `torch.backends.cudnn.deterministic = True`, `torch.backends.cudnn.benchmark = False`
- [ ] **固定 TensorFlow 种子**（如使用）: `tf.random.set_seed(seed)`
- [ ] **固定框架种子**: `xgboost.set_config(seed=seed)` 等

### 2. 数据完整性

- [ ] **数据 SHA256**: 原始数据文件计算并记录 SHA256
- [ ] **数据版本**: 如果数据更新，SHA256 必须更新
- [ ] **分割确定性**: train/val/test 分割使用固定种子

### 3. 代码完整性

- [ ] **代码 SHA256**: 所有训练/评估脚本计算并记录 SHA256
- [ ] **依赖版本锁定**: `requirements.txt` 或 `pyproject.toml` 包含精确版本
- [ ] **环境记录**: Python 版本、OS、GPU 型号（如适用）

### 4. 实验记录

- [ ] **config.json**: 每个实验目录包含完整配置
- [ ] **train.log**: 完整训练日志（含 epoch 级别指标）
- [ ] **metrics.json**: 验证集和测试集所有指标
- [ ] **模型权重**: 最终 checkpoint 已保存

### 5. 复现命令

每个实验必须提供复现命令：

```bash
python lab/scripts/train.py --config lab/experiments/exp_XXX/config.json --seed 42
python lab/scripts/evaluate.py --model-path lab/experiments/exp_XXX/model.pth --test-data lab/data/processed_test.csv
```

### 6. 模型卡片复现字段

`model_card.json` 中必须包含：

```json
{
  "reproducibility": {
    "seed": 42,
    "data_sha256": "abc123...",
    "code_sha256": {
      "train.py": "def456...",
      "evaluate.py": "ghi789..."
    },
    "python_version": "3.10.12",
    "reproduction_command": "python lab/scripts/train.py --config lab/experiments/exp_XXX/config.json --seed 42"
  }
}
```

## 验证步骤

1. 从 `model_card.json` 读取 `reproduction_command`
2. 在干净环境中执行该命令
3. 比较输出的 metrics.json 与原始值
4. 所有指标误差 < 0.01% → 通过
