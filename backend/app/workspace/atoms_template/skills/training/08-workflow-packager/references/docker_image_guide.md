# Docker 镜像构建指南

> 本文件记录 workflow packager 所需的训练 Docker 镜像构建方法和注意事项。

## 1. 为什么需要自定义镜像

Phase 6 生成的 `train.py` 依赖可能包含：
- 传统 ML：pandas / numpy / scikit-learn / xgboost / lightgbm / scipy
- 深度学习：torch / torchvision / transformers / peft / accelerate
- 数据处理：polars / dask / cudf

LaunchPad 的基础镜像（`prefect-code`）包含 Prefect 框架代码和基础依赖，但不包含上述全部库。训练 task 使用 `adapter: docker` 时，必须在自定义镜像中安装所需依赖。

## 2. 基础镜像要求

训练镜像**必须基于 `prefect-code`**，因为容器启动后先运行 `exec_code_flow`（Prefect Flow），由它：
1. 解析 inputs/outputs、处理 `workspace://` / `package://` URI
2. 调用用户脚本的 `run(inputs, params, outputs)` 函数
3. POST 结果回 api-service

这套框架代码和依赖全在 `prefect-code` 镜像里。

## 3. Dockerfile 模板

### 3.1 传统 ML 镜像

```dockerfile
ARG PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64
FROM ${PREFECT_BASE_IMAGE}

USER root

RUN /opt/venv/bin/python -m pip install --no-cache-dir \
    pandas>=2.0.0 \
    numpy>=1.24.0 \
    scikit-learn>=1.3.0 \
    xgboost>=2.0.0 \
    lightgbm>=4.0.0 \
    scipy>=1.11.0 \
    joblib>=1.3.0 \
    shap>=0.43.0 \
    matplotlib>=3.7.0 \
    seaborn>=0.12.0

ENV PATH="/opt/venv/bin:$PATH"
```

### 3.2 深度学习镜像

```dockerfile
ARG PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64
FROM ${PREFECT_BASE_IMAGE}

USER root

RUN /opt/venv/bin/python -m pip install --no-cache-dir \
    pandas>=2.0.0 \
    numpy>=1.24.0 \
    scikit-learn>=1.3.0 \
    torch>=2.1.0 \
    torchvision>=0.16.0 \
    transformers>=4.46.0 \
    peft>=0.13.0 \
    datasets>=2.14.0 \
    accelerate>=0.34.0 \
    xgboost>=2.0.0 \
    lightgbm>=4.0.0 \
    shap>=0.43.0 \
    matplotlib>=3.7.0 \
    seaborn>=0.12.0 \
    joblib>=1.3.0

# HuggingFace 镜像（加速下载）
ENV HF_ENDPOINT=https://hf-mirror.com
ENV HF_HOME=/app/data/models

ENV PATH="/opt/venv/bin:$PATH"
```

### 3.3 构建命令

```bash
# arm64 Mac 本地构建
docker build \
  --build-arg PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64 \
  -t atoms-train:latest .

# 确认镜像存在
docker images | grep atoms-train
```

## 4. workflow.yaml 中的镜像引用

```yaml
tasks:
  - name: train_experiments
    adapter: docker
    container_config:
      image: atoms-train:latest      # 必须本地已存在
      nano_cpus: 8000000000           # 8 核
      mem_limit: "16g"
      gpu: "1"                        # 需要 GPU 时设为 "1"
```

**⚠️ 镜像必须本地存在**：work pool 的 `image_pull_policy: Never`，镜像不存在直接报 `ImageNotFound`，不会自动拉取。

## 5. 资源配置建议

| 场景 | nano_cpus | mem_limit | gpu |
|---|---|---|---|
| 传统 ML（XGBoost/RF） | 4000000000（4 核） | 8g | "0" |
| 深度学习（小模型，< 1B 参数） | 8000000000（8 核） | 16g | "1" |
| 深度学习（大模型，> 1B 参数） | 16000000000（16 核） | 32g | "2" |
| 评估（SHAP/指标计算） | 2000000000（2 核） | 4g | "0" |

**注意**：Docker on Mac 无法使用 MPS（Apple Silicon GPU），训练只能跑 CPU。生产环境应使用 GPU 服务器 + CUDA 镜像。

## 6. 常见问题

### Q1：ImageNotFound

**修复**：
```bash
docker images | grep atoms-train
# 如不存在，先 build
docker build -t atoms-train:latest .
```

### Q2：GPU 不可用

**原因**：容器内没配置 nvidia runtime。

**修复**：确认 workflow.yaml 中 `container_config.gpu: "1"`，且宿主机安装了 nvidia-container-toolkit。

### Q3：训练 OOM

**修复**：增大 `mem_limit`（如 "32g"）或减小 batch_size（改 config.json 中的 model_params）。

### Q4：镜像太大（> 10GB）

**修复**：
- 用 `--no-cache-dir` 减少 pip 缓存
- 多阶段构建，只保留运行时依赖
- 清理 apt cache：`RUN apt-get clean && rm -rf /var/lib/apt/lists/*`
