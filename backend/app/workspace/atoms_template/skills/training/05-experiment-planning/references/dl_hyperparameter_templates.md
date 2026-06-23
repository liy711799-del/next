# DL 超参数模板参考

> 参考文件，被 `@experiment-planning` 引用。提供各 DL 模型的默认超参搜索空间。

## MLP / DNN

```json
{
  "mlp": {
    "search_strategy": "random",
    "n_trials": 15,
    "space": {
      "hidden_dims": {
        "candidates": [[64, 32], [128, 64], [128, 64, 32], [256, 128, 64], [256, 128, 64, 32]],
        "selection": "按数据规模选择候选子集"
      },
      "dropout_rate": {"min": 0.1, "max": 0.3, "step": 0.05},
      "batch_size": {"choices": [32, 64, 128, 256]},
      "learning_rate": {"min": 1e-4, "max": 1e-2, "log": true},
      "weight_decay": {"min": 1e-5, "max": 1e-3, "log": true},
      "optimizer": {"choices": ["adam", "adamw"]}
    },
    "fixed_params": {
      "epochs": 100,
      "early_stopping_patience": 15,
      "monitor": "val_loss",
      "activation": "relu",
      "normalization": "batchnorm"
    }
  }
}
```

## LSTM / GRU

```json
{
  "lstm": {
    "search_strategy": "random",
    "n_trials": 15,
    "space": {
      "hidden_size": {"choices": [32, 64, 128, 256]},
      "num_layers": {"choices": [1, 2, 3]},
      "dropout_rate": {"min": 0.1, "max": 0.3, "step": 0.05},
      "batch_size": {"choices": [16, 32, 64]},
      "learning_rate": {"min": 1e-4, "max": 5e-3, "log": true},
      "bidirectional": {"choices": [true, false]}
    },
    "fixed_params": {
      "epochs": 100,
      "early_stopping_patience": 15,
      "monitor": "val_loss",
      "optimizer": "adam",
      "gradient_clip": 1.0
    }
  }
}
```

## TCN

```json
{
  "tcn": {
    "search_strategy": "random",
    "n_trials": 10,
    "space": {
      "channels": {
        "candidates": [[32, 32, 32], [64, 64, 64], [64, 128, 64]],
        "selection": "按数据规模选择"
      },
      "kernel_size": {"choices": [2, 3, 5]},
      "dropout_rate": {"min": 0.1, "max": 0.3, "step": 0.05},
      "batch_size": {"choices": [32, 64]},
      "learning_rate": {"min": 1e-4, "max": 5e-3, "log": true}
    },
    "fixed_params": {
      "epochs": 100,
      "early_stopping_patience": 15,
      "monitor": "val_loss",
      "optimizer": "adam"
    }
  }
}
```

## Transformer（轻量版）

```json
{
  "transformer": {
    "search_strategy": "random",
    "n_trials": 12,
    "space": {
      "d_model": {"choices": [32, 64, 128]},
      "n_heads": {"choices": [2, 4, 8]},
      "n_layers": {"choices": [2, 3, 4]},
      "d_ff": {"choices": [64, 128, 256]},
      "dropout_rate": {"min": 0.05, "max": 0.2, "step": 0.05},
      "batch_size": {"choices": [16, 32, 64]},
      "learning_rate": {"min": 5e-5, "max": 1e-3, "log": true}
    },
    "fixed_params": {
      "epochs": 100,
      "early_stopping_patience": 15,
      "monitor": "val_loss",
      "optimizer": "adamw",
      "warmup_steps": 500,
      "gradient_clip": 1.0
    }
  }
}
```

## GCN / GAT

```json
{
  "gcn": {
    "search_strategy": "random",
    "n_trials": 10,
    "space": {
      "hidden_channels": {"choices": [32, 64, 128]},
      "num_layers": {"choices": [2, 3]},
      "dropout_rate": {"min": 0.1, "max": 0.5, "step": 0.1},
      "learning_rate": {"min": 1e-3, "max": 1e-1, "log": true},
      "weight_decay": {"min": 1e-4, "max": 1e-2, "log": true}
    },
    "fixed_params": {
      "epochs": 200,
      "early_stopping_patience": 20,
      "monitor": "val_loss",
      "optimizer": "adam"
    }
  }
}
```

## 数据规模 → 搜索空间缩减

| 样本数 N | n_trials 缩减 | 搜索范围限制 |
|---------|--------------|-------------|
| N < 5K | n_trials × 0.5 | hidden_dims/hidden_size 仅取小值候选 |
| 5K - 50K | 默认 | 全部候选 |
| > 50K | n_trials × 1.5 | 全部候选 + 增加深层候选 |
