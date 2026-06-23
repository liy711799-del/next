# Meta Knowledge for Training Code Generation

> 训练代码生成相关的元知识，供 Skill 6 参考。

## 1. ML vs DL 训练路径差异

### 1.1 传统 ML（fit-based）

```python
# 训练
model.fit(X_train, y_train)

# 验证
y_pred = model.predict(X_val)
y_proba = model.predict_proba(X_val) if hasattr(model, "predict_proba") else None

# 评估
metrics = compute_metrics(y_val, y_pred, y_proba)

# 保存
joblib.dump(model, os.path.join(save_dir, "best_model.pkl"))
```

特点：
- 无需 epoch 循环，一次 fit 完成
- 无需 DataLoader，直接用 DataFrame
- 保存格式：`.pkl`（joblib）
- 无需 GPU（XGBoost 除外，有可选 GPU 支持）

### 1.2 深度学习（epoch-loop-based）

```python
# DataLoader
train_loader = DataLoader(TensorDataset(X_train, y_train), batch_size=64, shuffle=True)
val_loader = DataLoader(TensorDataset(X_val, y_val), batch_size=64)

# Epoch 循环
best_val_loss = float('inf')
patience_counter = 0

for epoch in range(max_epochs):
    # Train
    model.train()
    for batch_x, batch_y in train_loader:
        optimizer.zero_grad()
        loss = criterion(model(batch_x), batch_y)
        loss.backward()
        optimizer.step()
    
    # Validate
    model.eval()
    val_loss = 0
    with torch.no_grad():
        for batch_x, batch_y in val_loader:
            val_loss += criterion(model(batch_x), batch_y).item()
    val_loss /= len(val_loader)
    
    # Early stopping
    if val_loss < best_val_loss - delta:
        best_val_loss = val_loss
        patience_counter = 0
        torch.save({
            'epoch': epoch,
            'model_state_dict': model.state_dict(),
            'optimizer_state_dict': optimizer.state_dict(),
            'best_val_loss': best_val_loss,
        }, os.path.join(save_dir, "best_checkpoint.pth"))
    else:
        patience_counter += 1
        if patience_counter >= patience:
            logger.info(f"Early stopping at epoch {epoch}")
            break
```

特点：
- 需要 epoch 循环
- 需要 DataLoader
- 保存格式：`.pth`（PyTorch checkpoint 字典）
- 需要 GPU（通常）

## 2. 可复现性要点

### 2.1 随机源固定顺序

```python
random.seed(seed)            # Python 内置
np.random.seed(seed)         # NumPy
torch.manual_seed(seed)      # PyTorch CPU
torch.cuda.manual_seed_all(seed)  # PyTorch GPU
torch.backends.cudnn.deterministic = True  # cuDNN 确定性
torch.use_deterministic_algorithms(True)   # PyTorch 确定性算法（1.11+）
```

### 2.2 为什么需要全部固定？

- `random.seed`: Python 内置的随机数生成器（如 `random.sample`）
- `np.random.seed`: NumPy 的随机数生成器（如 `np.random.shuffle`）
- `torch.manual_seed`: PyTorch 的权重初始化、dropout 等
- `torch.cuda.manual_seed_all`: GPU 上的随机操作（如 cuDNN 的随机算法）
- `cudnn.deterministic`: 强制 cuDNN 使用确定性算法（牺牲一些性能）

## 3. 配置设计原则

### 3.1 为什么用 JSON 而不是 YAML？

- JSON 更易于代码解析（`json.load` 是 Python 内置）
- JSON 不支持注释，避免配置中出现模糊的注释
- JSON 更易于版本控制和 diff

### 3.2 必须包含的字段

| 字段 | 必要性 | 说明 |
|------|--------|------|
| experiment_id | 必须 | 实验唯一标识 |
| model_name | 必须 | 模型名称 |
| model_params | 必须 | 完整超参字典 |
| task_type | 必须 | 任务类型 |
| seed | 必须 | 随机种子 |
| data_sha256 | 必须 | 数据完整性校验 |
| code_sha256 | 必须 | 代码完整性校验 |
| metrics_to_track | 必须 | 追踪指标列表 |
| early_stopping | 必须 | early stopping 参数 |
| save_dir | 必须 | 输出目录 |

## 4. 实验运行器设计

### 4.1 断点续跑原理

```
1. 启动时检查每个实验目录下的 metrics.json
2. 若存在且包含所有追踪指标 → 标记为 completed，跳过
3. 若不存在或指标不完整 → 执行实验
4. 实验完成后写入 metrics.json
```

### 4.2 超时处理

- 每个实验设置超时时间（默认 1 小时）
- 超时后标记为 "timeout"，不阻塞后续实验
- 可配置超时时间

### 4.3 并行策略

- CPU 实验（树模型/线性模型）：可并行运行
- GPU 实验（DL）：必须串行运行（GPU 独占）
- 运行器自动识别模型类型并分配资源
