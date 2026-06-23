# Adapter Contract — Phase 6/7 代码适配 LaunchPad 契约

> 本文件记录 Phase 6/7 生成的训练/评估代码如何与 LaunchPad workflow package 对接。

## 1. 适配策略：subprocess 隔离

**核心原则**：Phase 6/7 生成的 `train.py` / `evaluate.py` **不需要修改**，由 runner 脚本通过 `subprocess.run()` 调用。

```
Phase 6 train.py                    train_runner.py                      LaunchPad
     │                                    │                                  │
     │  ← 复制到 scripts/shared/ ───→     │  ← 预检通过 ──────────────→      │
     │  train_scripts/{exp_id}/           │   TriggerWorkflow                │
     │                                    │        │                         │
     │                                    │        │  Docker 容器启动         │
     │                                    │        │                         │
     │                                    │  subprocess.run(train.py)        │
     │                                    │        │                         │
     │                                    │  ←── exit code / stdout ───→     │
     │                                    │        │                         │
     │                                    │  outputs.write_json(...)         │
     │                                    │  outputs.write_text(...)         │
```

### 1.1 为什么用 subprocess 而不是 import

| 维度 | subprocess | import |
|---|---|---|
| import 冲突 | 隔离——每个 shard 独立进程 | 冲突——多个实验的 import 会互相覆盖 |
| 超时控制 | `subprocess.run(timeout=N)` 可靠 | 需要 threading.Timer 或 signal，不可靠 |
| 错误隔离 | 一个实验崩了不影响其他 | 一个异常可能导致整个 worker 崩溃 |
| 内存回收 | 子进程退出后 OS 回收 | Python GC 不保证及时回收 |
| stdout 捕获 | `capture_output=True` 直接拿到 | 需要重定向 logging handler |

### 1.2 train.py 必须遵守的约束

Phase 6 生成的 `train.py` 需要满足以下条件才能被 subprocess 正确调用：

| # | 约束 | 检查方法 | 当前状态 |
|---|---|---|---|
| 1 | 入口函数 `def run(config_path=None, output_dir=None)` | AST 检查或 grep | ✓ template 已满足 |
| 2 | 支持 `--config` 和 `--output-dir` CLI 参数 | grep `argparse` | ✓ template 已满足 |
| 3 | 顶层只有 import/def/class/常量（无副作用） | AST 检查 | ✓ template 已满足 |
| 4 | 不假设数据路径存在——从 config 读取 | grep `pd.read_csv` 看路径来源 | ✓ template 从 config 读 |
| 5 | 不假设输出目录存在——先 mkdir | grep `os.makedirs` | ✓ template 已满足 |
| 6 | 模型保存到 config["save_dir"] 或 output_dir | grep `best_model` | ✓ template 已满足 |
| 7 | 日志写 train.log 到 save_dir | grep `train.log` | ✓ template 已满足 |
| 8 | 超时可接受（2 小时内完成） | 实验复杂度决定 | 需根据数据规模调整 |

### 1.3 evaluate.py 必须遵守的约束

| # | 约束 | 检查方法 | 当前状态 |
|---|---|---|---|
| 1 | 支持 `--config` / `--model-path` / `--output-dir` CLI 参数 | grep `argparse` | 需在 Phase 7 template 中确认 |
| 2 | 从 config 读取模型路径和数据路径 | grep `model_path` / `test_data` | 需在 Phase 7 template 中确认 |
| 3 | 评估结果写到 output_dir / test_metrics.json | grep `test_metrics` | 需在 Phase 7 template 中确认 |
| 4 | SHAP 图表写到 output_dir / shap/ | grep `shap` | 需在 Phase 7 template 中确认 |

## 2. 数据路径覆盖

Phase 6/7 代码使用 `config.json` 中的数据路径。train_runner.py 在运行时覆盖为 LaunchPad resolve 后的真实路径：

```python
# Phase 6 config.json 原始值:
{
    "raw_data_dir": "input/raw",
    "train_file": "train.csv",
    ...
}

# train_runner.py 运行时覆盖:
{
    "raw_data_dir": "/app/data/projects/{pid}/workspace/input",  # workspace:// 解析后
    "train_file": "train.csv",
    "val_file": "val.csv",
    "test_file": "test.csv",
    "save_dir": "/tmp/prefect_outputs/{task_run_id}/",           # outputs.output_dir
    ...
}
```

**关键**：train.py 中的 `pd.read_csv(os.path.join(config["raw_data_dir"], config["train_file"]))` 会正确解析到 LaunchPad 挂载的数据路径。

## 3. 产物路径约定

### 3.1 训练产物（train_runner.py 写入 LaunchPad outputs）

| outputs slot | 内容 | 格式 |
|---|---|---|
| `metrics_json` | metrics.json 的完整内容 | JSON（write_json 自动带 meta.json） |
| `model_checkpoint` | best_model.pkl / best_model.pth 的路径 | 字符串（二进制文件直写到 outputs.output_dir） |
| `feature_pipeline` | feature_pipeline.pkl 的路径信息 | JSON: `{"path": "...", "type": "joblib"}` |
| `train_log` | train.log 的完整内容 | 文本（write_text） |

### 3.2 决策产物（decision_gate.py 写入 LaunchPad outputs）

| outputs slot | 内容 | 格式 |
|---|---|---|
| `decision_result` | 完整决策结果（status/passed/failed/best/action） | JSON |
| `passed_experiments_list` | 通过实验的配置列表（供下游 map_over） | JSON list of config dicts |

### 3.3 评估产物（evaluate_runner.py 写入 LaunchPad outputs）

| outputs slot | 内容 | 格式 |
|---|---|---|
| `test_metrics` | test_metrics.json 的完整内容 | JSON |
| `shap_plots` | SHAP 图表的文件名列表 | JSON: `{"filename.png": "shap/filename.png"}` |
| `uncertainty_report` | 不确定性分析的文件名列表 | JSON |
| `evaluate_log` | evaluate.log 的完整内容 | 文本 |

## 4. Docker 镜像适配

训练 task 使用 `adapter: docker`，需要自定义镜像：

```yaml
adapter: docker
container_config:
  image: atoms-train:latest
  nano_cpus: 8000000000
  mem_limit: "16g"
  gpu: "1"
```

**镜像要求**：
- 必须基于 `prefect-code` 基础镜像（见 `developing-launchpad-workflow-package/docker-adapter.md`）
- 包含 Phase 6/7 train.py / evaluate.py 所需的全部依赖（pandas / sklearn / xgboost / torch / shap 等）
- 容器内 `/app/data` 挂载已自动配置（workspace 数据、package zip 都在此）

**镜像构建**（参考）：

```dockerfile
ARG PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64
FROM ${PREFECT_BASE_IMAGE}

USER root

RUN /opt/venv/bin/python -m pip install \
    pandas numpy scikit-learn \
    xgboost lightgbm \
    torch torchvision \
    shap matplotlib seaborn \
    joblib

ENV PATH="/opt/venv/bin:$PATH"
```

**注意**：评估 task 用 `adapter: local`，不需要 Docker。只有训练 task 需要容器（GPU / 大内存场景）。

## 5. 常见问题

### Q1：subprocess 报 FileNotFoundError

**原因**：train.py 路径不对，或 package 内没包含。

**修复**：确认 `scripts/shared/train_scripts/{exp_id}/train.py` 存在于 package 内（`scripts/` 子树递归打包）。

### Q2：train.py 的 import 报 ModuleNotFoundError

**原因**：Docker 镜像内没安装对应库。

**修复**：在 Dockerfile 中添加 `pip install`。

### Q3：metrics.json 没生成

**原因**：train.py 的 `save_dir` 路径不对。

**修复**：确认 train_runner.py 正确覆盖了 `config["save_dir"] = str(outputs.output_dir)`。

### Q4：模型文件找不到

**原因**：train.py 保存的模型文件名不是 `best_model.*`。

**修复**：Phase 6 template 的 `train.py` 必须统一用 `best_model.pkl`（传统 ML）或 `best_model.pth`（DL）。如果改了名，需要修改 train_runner.py 的 glob 模式。
