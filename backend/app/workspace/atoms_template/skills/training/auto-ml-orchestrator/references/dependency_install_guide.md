# 依赖预安装指南

> 参考文件，被 `@auto-ml-orchestrator` 在 Phase 0 中引用。

## 策略说明

ATOMS 平台 Agent 镜像已预装 ML/DL 全流程所需的全部依赖（组 A–F，共 22 个包）。Phase 0 **仅做 import 验证**，**禁止**执行 `pip install` 或 `uv` 包管理命令（平台安全策略）。

若验证失败，将结果写入 `lab/reports/dependencies.md` 并提示用户联系运维重建镜像，**不要**尝试自行安装。

## 依赖分组（平台已预装）

### 组 A: 核心基础（所有任务必装）

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| numpy | 数值计算 | 1.24 |
| pandas | 数据处理 | 2.0 |
| scikit-learn | 传统 ML | 1.3 |
| matplotlib | 绘图 | 3.7 |
| seaborn | 统计绘图 | 0.12 |
| scipy | 科学计算 | 1.10 |
| joblib | 模型序列化 | 1.3 |
| openpyxl | Excel 读取 | 3.1 |

### 组 B: 树模型/表格学习（分类/回归必装）

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| xgboost | 梯度提升树 | 1.7 |
| lightgbm | 轻量梯度提升 | 3.3 |
| catboost | 类别特征处理强 | 1.2 |
| optuna | 超参优化 | 3.0 |

### 组 C: 深度学习

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| torch | 深度学习框架 | 2.0 |
| torcheval | 评估指标 | 0.0.7 |

平台预装 CPU 版 torch（Pod 默认无 GPU）。

### 组 D: 时序分析（时序预测必装）

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| statsmodels | 统计模型（ARIMA等） | 0.14 |
| prophet | Facebook 时序模型 | 1.1 |
| pmdarima | 自动 ARIMA | 2.0 |

### 组 E: 可解释性（推荐）

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| shap | 模型解释 | 0.42 |
| lime | 局部解释 | 0.2 |

### 组 F: 聚类与异常检测

| 包名 | 用途 | 最低版本 |
|------|------|---------|
| hdbscan | 密度聚类 | 0.8 |
| pyod | 异常检测库 | 1.1 |

## Phase 0 验证脚本

orchestrator 在 Phase 0 执行以下 import 测试（**不执行 pip install**）：

```python
import numpy, pandas, sklearn, matplotlib, seaborn, scipy, joblib
import xgboost, lightgbm, catboost, optuna
import torch, statsmodels, shap
import prophet, pmdarima, lime, hdbscan, pyod
print("All dependencies imported successfully")
```

验证通过后，用 `importlib.metadata.version()` 收集各包版本，写入报告。

## 验证输出记录

验证结果写入 `lab/reports/dependencies.md`，包含：

```markdown
# 依赖验证报告

## 验证时间: YYYY-MM-DD HH:MM:SS

## 安装模式: 平台预装（A+B+C+D+E+F 全量）

## 已验证核心包
| 包名 | 版本 | 状态 |
|------|------|------|
| numpy | 1.26.2 | ✓ |
| pandas | 2.1.4 | ✓ |
| ... | ... | ... |

## GPU 支持: 已检测/未检测

## 备注: 平台 Agent 镜像预装，无需 pip install
```

## 按任务类型的依赖覆盖

平台已预装全部组，以下表格供理解各任务类型实际用到的库：

| 任务类型 | 使用的组 |
|---------|---------|
| 分类/回归（表格数据） | A + B + E |
| 时序预测 | A + B + D + E |
| 深度学习 | A + B + C + E |
| 聚类 | A + E + F |
| 异常检测 | A + E + F |
| 全自动（不确定任务类型） | A + B + C + D + E + F |

**默认行为**：平台已全量预装，Phase 0 验证全部 22 个包 import 通过即可。
