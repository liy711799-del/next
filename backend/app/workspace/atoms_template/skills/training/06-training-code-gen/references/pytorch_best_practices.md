# PyTorch 训练最佳实践

> 参考文件，被 `@training-code-gen` 引用。

## 训练循环标准模板

```python
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from tqdm import tqdm

def train_model(model, train_loader, val_loader, config, logger, save_dir):
    """标准 PyTorch 训练循环"""
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    model = model.to(device)
    
    optimizer = torch.optim.Adam(model.parameters(), lr=config['lr'], weight_decay=config.get('weight_decay', 1e-5))
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode='min', factor=0.5, patience=5)
    
    criterion = nn.MSELoss() if config['task'] == 'regression' else nn.CrossEntropyLoss()
    
    best_val_loss = float('inf')
    patience_counter = 0
    best_epoch = 0
    
    for epoch in range(config['max_epochs']):
        model.train()
        train_loss = 0
        for X_batch, y_batch in tqdm(train_loader, desc=f'Epoch {epoch+1}'):
            X_batch, y_batch = X_batch.to(device), y_batch.to(device)
            
            optimizer.zero_grad()
            pred = model(X_batch)
            loss = criterion(pred, y_batch)
            loss.backward()
            
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()
            train_loss += loss.item()
        
        train_loss /= len(train_loader)
        
        model.eval()
        val_loss = 0
        with torch.no_grad():
            for X_batch, y_batch in val_loader:
                X_batch, y_batch = X_batch.to(device), y_batch.to(device)
                val_loss += criterion(model(X_batch), y_batch).item()
        
        val_loss /= len(val_loader)
        scheduler.step(val_loss)
        
        logger.info(f'Epoch {epoch+1}: train_loss={train_loss:.4f}, val_loss={val_loss:.4f}, lr={optimizer.param_groups[0]["lr"]:.6f}')
        
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_epoch = epoch + 1
            patience_counter = 0
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'best_val_loss': best_val_loss,
            }, os.path.join(save_dir, 'best_checkpoint.pth'))
        else:
            patience_counter += 1
            if patience_counter >= config.get('patience', 15):
                logger.info(f'Early stopping at epoch {epoch+1}, best val_loss={best_val_loss:.4f} at epoch {best_epoch}')
                break
    
    model.load_state_dict(torch.load(os.path.join(save_dir, 'best_checkpoint.pth'), map_location='cpu')['model_state_dict'])
    return model
```

## 混合精度训练

```python
scaler = torch.cuda.amp.GradScaler()
for X_batch, y_batch in train_loader:
    with torch.cuda.amp.autocast():
        pred = model(X_batch)
        loss = criterion(pred, y_batch)
    scaler.scale(loss).backward()
    scaler.step(optimizer)
    scaler.update()
```

## 模型保存与加载

```python
# 保存完整 checkpoint
torch.save({
    'epoch': epoch,
    'model_state_dict': model.state_dict(),
    'optimizer_state_dict': optimizer.state_dict(),
    'best_val_loss': best_val_loss,
    'config': config,
}, 'checkpoint.pth')

# 加载
checkpoint = torch.load('checkpoint.pth', map_location='cpu')
model.load_state_dict(checkpoint['model_state_dict'])
```
