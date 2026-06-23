# 交付产物标准手册

> 参考文件，被 `@deliverables` 引用。

## 训练报告标准 (training_report.md)

### 结构要求

```markdown
# 模型训练报告

## 1. 基本信息
- 模型版本: model_v1
- 任务类型: 分类/回归/时序预测
- 创建日期: YYYY-MM-DD
- 数据文件: data.csv (SHA256: xxx)

## 2. 数据概况
- 样本数: N
- 特征数: M
- 目标变量分布: ...
- 训练/验证/测试划分: 70/15/15

## 3. 预处理摘要
- 缺失值处理: ...
- 离群值处理: ...
- 编码方式: ...
- 标准化方式: ...

## 4. 模型配置
- 最终模型: XGBoost / LSTM / ...
- 超参数: { ... }
- 训练框架: sklearn / PyTorch
- 随机种子: 42

## 5. 训练过程
- Epoch 数: ...
- 训练/验证 Loss 曲线图
- Early Stopping 触发: epoch N

## 6. 验证集表现
- 核心指标: ...
- 对比基线: ...
- 提升幅度: ...

## 7. 实验路径回顾
- Phase 1-7 各阶段总结（数据理解→深层分析→特征工程→模型选型→实验计划→训练执行→评估执行）

## 8. 关键发现
- ...

## 9. 风险与限制
- ...
```

### 图表要求
- Loss 曲线: 必须包含训练 + 验证双曲线
- 图片格式: PNG, 分辨率 ≥ 72 DPI
- 图片命名: `loss_curve_v1.png`

## 测试报告标准 (test_report.md)

### 结构要求

```markdown
# 模型测试报告

## 1. 测试数据描述
- 来源: ...
- 样本数: ...
- 时间范围 (时序): ...
- 分布偏移说明: ...

## 2. 核心指标 (三列对比)
| 指标 | 训练集 | 验证集 | 测试集 |
|------|--------|--------|--------|
| R² / AUC | ... | ... | ... |
| RMSE / F1 | ... | ... | ... |
| MAE | ... | ... | ... |

## 3. 基线对比
| 模型 | 指标 | 提升幅度 |
|------|------|---------|
| Baseline | ... | - |
| 当前模型 | ... | +X% |

## 4. 分步表现 (时序任务)
| 预测步长 | RMSE | MAE | Direction Acc |
|---------|------|-----|---------------|
| t+1 | ... | ... | ... |
| t+2 | ... | ... | ... |

## 5. 残差分析
- 残差分布图
- 残差 QQ 图
- 残差 vs 预测值散点图

## 6. 错误案例分析
- 最大误差 Top-5 样本
- 误差模式总结

## 7. 分类专属指标 (如适用)
- 混淆矩阵图
- ROC 曲线图
- PR 曲线图

## 8. 置信区间
- 指标 ± 95% CI (Bootstrap)

## 9. 可部署性评估
- [ ] 测试集指标 > 业务阈值
- [ ] 无明显过拟合 (train-test gap < 10%)
- [ ] 推理延迟 < 要求
- [ ] 内存占用 < 要求

## 10. 改进建议
- ...
```

## 模型卡片标准 (model_card.json)

### 必需字段

```json
{
  "model_version": "model_v1",
  "model_type": "XGBoost / PyTorch / sklearn ...",
  "task_type": "classification / regression / forecasting",
  "data": {
    "source": "data.csv",
    "sha256": "...",
    "num_samples": 1234,
    "num_features": 56,
    "train_val_test_split": "70/15/15",
    "time_range": {"start": "...", "end": "..."}
  },
  "preprocessing": {
    "missing_values": "median",
    "outliers": "iqr",
    "encoding": "one_hot",
    "scaling": "standard",
    "feature_names": ["f1", "f2", ...]
  },
  "model": {
    "architecture": "XGBRegressor",
    "hyperparameters": {"n_estimators": 200, "max_depth": 5},
    "num_parameters": 0,
    "framework": "xgboost 1.7.0"
  },
  "performance": {
    "validation": {"r2": 0.75, "rmse": 1.23},
    "test": {"r2": 0.72, "rmse": 1.30},
    "baseline": {"r2": 0.0, "rmse": 2.50}
  },
  "experiment": {
    "total_experiments_run": 27,
    "best_experiment_id": "exp_e2_xgboost",
    "fe_strategy": "e2",
    "phases_completed": ["data_understanding", "deep_analysis", "feature_engineering", "model_selection", "experiment_planning", "training_code_gen", "evaluation_code_gen", "deliverables"]
  },
  "artifacts": {
    "model_weights": "model_v1.pth",
    "feature_pipeline": "feature_pipeline.pkl",
    "config": "config.json",
    "scripts": {
      "train": "lab/scripts/exp_e2_xgboost/train.py",
      "evaluate": "lab/scripts/exp_e2_xgboost/evaluate.py",
      "shap_analysis": "lab/scripts/exp_e2_xgboost/shap_analysis.py",
      "uncertainty_analysis": "lab/scripts/exp_e2_xgboost/uncertainty_analysis.py"
    }
  },
  "reproducibility": {
    "seed": 42,
    "data_sha256": "...",
    "code_sha256": "...",
    "reproduction_command": "python lab/scripts/exp_e2_xgboost/train.py --config lab/scripts/exp_e2_xgboost/config.json --seed 42"
  },
  "limitations": [
    "未在分布外数据上验证",
    "仅适用于 XXX 场景"
  ]
}
```

## 文件命名规范

| 产物 | 命名格式 | 示例 |
|------|---------|------|
| 模型权重 | `model_v{N}.{pth,pkl,joblib}` | `model_v1.pth` |
| 特征管道 | `feature_pipeline_v{N}.pkl` | `feature_pipeline_v1.pkl` |
| 配置文件 | `config_v{N}.json` | `config_v1.json` |
| 训练日志 | `training_log_v{N}.csv` | `training_log_v1.csv` |
| 训练报告 | `training_report.md` | `training_report.md` |
| 测试报告 | `test_report.md` | `test_report.md` |
| 模型卡片 | `model_card.json` | `model_card.json` |
| 图表 | `{description}_v{N}.png` | `loss_curve_v1.png` |

## 目录结构标准

```
products/
├── models/
│   └── model_v1/
│       ├── model.pth / model.pkl
│       ├── model_card.json
│       ├── feature_pipeline.pkl
│       ├── config.json
│       └── inference.py
├── reports/
│   ├── training_report.md
│   ├── test_report.md
│   └── deliverables_readiness_report.md
└── experiments/
    ├── experiment_plan.json
    └── experiment_log.csv          # 自 lab/experiments/experiment_log.csv 复制归档

lab/
├── experiments/
│   ├── exp_e1_xgboost/
│   │   ├── metrics.json
│   │   ├── best_model.pkl
│   │   ├── feature_pipeline.pkl
│   │   ├── train.log
│   │   └── eval/
│   │       ├── test_metrics.json
│   │       ├── baseline_metrics.json
│   │       ├── uncertainty_results.json
│   │       └── figures/
│   │           ├── pred_vs_actual.png
│   │           ├── shap_summary.png
│   │           └── ...
│   └── experiment_log.csv

lab/
└── scripts/
    ├── exp_e1_xgboost/
    │   ├── train.py
    │   ├── config.json
    │   ├── evaluate.py
    │   ├── shap_analysis.py
    │   └── uncertainty_analysis.py
    ├── exp_e2_xgboost/
    │   └── ...
    └── experiment_runner.py
```

## 可部署性评估标准

| 条件 | 分类任务 | 回归任务 | 时序任务 |
|------|---------|---------|---------|
| 最小性能 | AUC > 0.7 | R² > 0.3 | sMAPE < 30% |
| 过拟合检测 | train-test AUC gap < 0.1 | train-test R² gap < 0.2 | train-test sMAPE ratio < 1.5 |
| 推理延迟 | < 100ms | < 100ms | < 500ms |
| 模型大小 | < 500MB | < 500MB | < 1GB |
