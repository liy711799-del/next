# Docker Adapter 使用指南

> **何时读这个文件**：task 需要自定义 Docker 镜像时（训练、特殊依赖）。
> 通用 package 规范见 `writing.md`，失败诊断流程见 `debugging.md`。

---

## 1. workflow.yaml 写法

```yaml
tasks:
  - name: train
    script: scripts/train.py
    adapter: docker
    container_config:
      image: my-training-image:latest   # 必填，本地镜像名
      nano_cpus: 8000000000             # 可选，默认 1核（1_000_000_000 = 1核）
      mem_limit: "16g"                  # 可选，默认 32g
      gpu: "1"                          # 可选，需 nvidia runtime
      env:                              # 可选，注入额外环境变量
        MY_VAR: "value"
    inputs:
      model_path: "/app/data/models/Qwen3-0.6B"
```

### container_config 支持字段一览

| 字段 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `image` | string | prefect-code:latest-arm64 | 容器镜像，**必须本地已存在** |
| `nano_cpus` | int | 1_000_000_000（1核） | CPU 限制，1核=1_000_000_000 |
| `mem_limit` | string | "32g" | 内存限制，如 "8g" / "16g" |
| `gpu` | string | "0" | GPU 数量，>0 时自动切换 nvidia runtime |
| `env` | dict | {} | 追加环境变量（合并到基础 env） |
| `volumes` | list | — | **⚠️ 不生效，见 §4 常见问题** |

---

## 2. 训练镜像构建要求

### 为什么必须基于 prefect-code

容器启动后不是直接运行训练脚本，而是先运行 `exec_code_flow`（Prefect Flow），由它：
1. 解析 inputs/outputs、处理 `workspace://` / `package://` URI
2. 调用用户脚本的 `run(inputs, outputs)` 函数
3. POST 结果回 api-service

这套框架代码和依赖全在 `prefect-code` 镜像里，**训练镜像必须以它为基础**。

### Dockerfile 模板

```dockerfile
ARG PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64
FROM ${PREFECT_BASE_IMAGE}

USER root

# 在 Prefect 镜像的虚拟环境中安装训练依赖
RUN /opt/venv/bin/python -m pip install \
    torch torchvision \
    transformers>=4.46.0 \
    peft>=0.13.0 \
    datasets>=2.14.0 \
    accelerate>=0.34.0

# 设置 PATH
ENV PATH="/opt/venv/bin:$PATH"
```

### 构建命令

```bash
# 本地构建（arm64 Mac）
docker build \
  --build-arg PREFECT_BASE_IMAGE=crpi-zvc92t55tucy7jw0.cn-qingdao.personal.cr.aliyuncs.com/atoms/prefect-code:latest-arm64 \
  -t my-training-image:latest .
```

> **⚠️ 镜像必须本地存在**：work pool 的 `image_pull_policy: Never`，镜像不存在直接报 `ImageNotFound`，不会自动拉取。

---

## 3. 容器内的路径约定

容器启动时已挂载以下目录（无需在 workflow.yaml 中配置）：

| 容器内路径 | 宿主机路径 | 用途 |
|---|---|---|
| `/app/data` | `studio-docker/data/atoms-next` | workspace 数据根目录 |
| `/app/data/models` | `studio-docker/data/atoms-next/models` | 模型存放目录（HF_HOME）|
| `/app/outputs` | `studio-docker/data/prefect-results` | Prefect 输出 |

### 使用预置模型

将模型放到宿主机 `studio-docker/data/atoms-next/models/<model_name>/`，容器内直接用：

```yaml
inputs:
  model_path: "/app/data/models/Qwen3-0.6B"   # ✅ 已挂载，直接可用
```

```python
# train.py
model_path = inputs["model_path"]   # → "/app/data/models/Qwen3-0.6B"
model = AutoModelForCausalLM.from_pretrained(model_path, local_files_only=True)
```

### 使用 HuggingFace Hub 下载

容器内已配置 `HF_ENDPOINT=https://hf-mirror.com` 和 `HF_HOME=/app/data/models`，直接用 Hub ID 即可，下载后缓存在 `/app/data/models/hub/`：

```yaml
inputs:
  model_name: "Qwen/Qwen3-0.6B"   # 自动从 hf-mirror.com 下载并缓存
```

---

## 4. 常见问题与修复

### Q1：ImageNotFound — 镜像找不到

```
ImageNotFound: 404 Client Error: Not Found for url: .../containers/create
```

**原因**：work pool 的 `image_pull_policy: Never`，镜像不在本地 Docker daemon 中。

**修复**：
```bash
# 确认镜像存在
docker images | grep <your-image>

# 如不存在，先 build
docker build -t <your-image>:latest .
```

---

### Q2：模型路径报错 — Repo id 格式错误

```
Repo id must be in the form 'repo_name' or 'namespace/repo_name': '/app/data/models/Qwen3-0.6B'
```

**原因**：`from_pretrained` 传了绝对路径但路径不存在，HuggingFace 将其当作 Hub repo ID 解析。

**根因**：模型文件没有放到 `studio-docker/data/atoms-next/models/` 下，或路径拼写错误。

**修复**：
```bash
# 1. 在宿主机确认模型文件存在
ls ~/code/studio-docker/data/atoms-next/models/Qwen3-0.6B/

# 2. 不存在则复制
mkdir -p ~/code/studio-docker/data/atoms-next/models/Qwen3-0.6B
cp -r <model_source>/. ~/code/studio-docker/data/atoms-next/models/Qwen3-0.6B/
```

脚本侧加防御性校验：
```python
model_path = inputs["model_path"]
if Path(model_path).is_absolute() and not Path(model_path).is_dir():
    raise FileNotFoundError(
        f"模型路径不存在: {model_path}\n"
        f"父目录内容: {list(Path(model_path).parent.iterdir()) if Path(model_path).parent.exists() else '父目录不存在'}"
    )
```

---

### Q3：训练速度慢 — CPU 核数不足

**症状**：`docker stats` 显示容器 CPU 100%（即 1 核跑满），训练耗时远超预期。

**原因**：work pool 默认 `nano_cpus: 1_000_000_000`（1 核）。

**修复**：在 `container_config` 中指定更多核数：
```yaml
container_config:
  image: my-training-image:latest
  nano_cpus: 8000000000    # 8核
```

> **注意**：Docker on Mac 无法使用 MPS（Apple Silicon GPU），训练只能跑 CPU，比本地 MPS 训练慢 5-10x。生产环境应使用 GPU 服务器 + CUDA 镜像。

---

### Q4：volumes 配置无效 — 挂载没生效

```yaml
container_config:
  volumes:               # ❌ 写了也没用
    - /host/path:/container/path
```

**原因**：work pool 的 `base_job_template` 没有定义 `volumes` 模板变量，传入的值被 Prefect 直接丢弃。

**修复**：将文件放到已挂载的共享目录下，而不是新增挂载：
- 模型 → `studio-docker/data/atoms-next/models/`（容器内 `/app/data/models/`）
- 数据 → atoms-next workspace（容器内 `/app/data/projects/<id>/workspace/`）

---

### Q5：容器内 docker 命令不可用

**症状**：Agent 在 atoms-next 容器内执行 `docker ps` / `docker logs` 失败。

**原因**：atoms-next agent 容器没有挂载 `/var/run/docker.sock`，无法操作宿主机 Docker。

**修复**：不要在 agent 容器内用 docker 命令诊断。改用 Prefect Logs API（见 `debugging.md §1`）：
```bash
curl -sS -X POST http://matrix-prefect-server:4200/api/logs/filter \
  -H 'Content-Type: application/json' \
  -d '{"logs": {"flow_run_id": {"any_": ["<flow_run_id>"]}, "level": {"ge_": 40}}}'
```

---

## 5. 诊断 Docker Adapter 失败的完整步骤

```
job FAILED
    ↓
Step 1: 查顶层 flow run 的 ERROR 日志
  curl .../api/logs/filter  flow_run_id=<顶层id>  level>=40
  → 通常只有 "task 'X' FAILED (dispatched)"，需继续深挖
    ↓
Step 2: 找 dispatched sub-flow
  curl .../api/task_runs/filter  flow_run_id=<顶层id>
  → 拿到 task_run_id
  curl .../api/flow_runs/filter  parent_task_run_id=<task_run_id>
  → 拿到 sub-flow run id（这才是实际跑训练脚本的容器）
    ↓
Step 3: 查 sub-flow 的 ERROR 日志
  curl .../api/logs/filter  flow_run_id=<sub-flow-id>  level>=40
  → 真实错误在这里（ImageNotFound / FileNotFoundError / 训练异常等）
```

> 完整的 curl 命令模板见 `debugging.md §1`。
