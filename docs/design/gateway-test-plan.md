# Gateway 测试用例规划

> 版本: v1.0
> 日期: 2026-01-26
> 关联: project-pod-isolation_v2.md

---

## 测试策略总览

```
┌────────────────────────────────────────────────────────────────┐
│  Layer 1: 单元测试（纯逻辑，无外部依赖）                          │
│  ├── HeartbeatTracker                                          │
│  └── LifecycleController (状态转换逻辑)                         │
├────────────────────────────────────────────────────────────────┤
│  Layer 2: 集成测试（真实 Docker，模拟 Backend）                   │
│  ├── DockerPodManager（真实 Docker daemon）                     │
│  └── Gateway Proxy（启动真实测试服务器）                         │
├────────────────────────────────────────────────────────────────┤
│  Layer 3: 端到端测试（完整流程）                                  │
│  └── 真实 Gateway + 真实 Backend 镜像                           │
└────────────────────────────────────────────────────────────────┘
```

---

## 1. HeartbeatTracker 单元测试

### 测试用例

| 测试用例 | 输入 | 预期 |
|---------|------|------|
| 首次连接 | `on_sse_connect("proj-1")` | 连接数 = 1，不空闲 |
| 多连接计数 | 同一 project 连接 3 次 | 连接数 = 3 |
| 断开后计数减少 | 3 连接后断开 1 个 | 连接数 = 2，不空闲 |
| 最后连接断开 | 唯一连接断开 | 记录断开时间 |
| 空闲判断 - 有连接 | 有活跃连接时调用 `is_idle()` | 返回 False |
| 空闲判断 - 刚断开 | 断开 1 秒后检查 `is_idle(timeout=60)` | 返回 False |
| 空闲判断 - 超时 | 断开 61 秒后检查 `is_idle(timeout=60)` | 返回 True |
| 重连清除断开时间 | 断开后重连 | `last_disconnect` 被清除 |
| 从未连接的 project | 检查不存在的 project | `get_idle_duration()` 返回 inf |

### 测试文件结构

```python
# tests/unit/test_heartbeat.py
class TestHeartbeatTracker:
    def test_connect_increments_count(self): ...
    def test_disconnect_decrements_count(self): ...
    def test_last_disconnect_recorded_when_all_gone(self): ...
    def test_is_idle_false_with_active_connections(self): ...
    def test_is_idle_true_after_timeout(self): ...
    def test_reconnect_clears_disconnect_time(self): ...
```

---

## 2. LifecycleController 单元测试

### 状态转换测试

| 当前状态 | 触发条件 | 预期状态 |
|---------|---------|---------|
| ACTIVE | SSE 全断开 + 空闲超时 | COOLING |
| COOLING | 冷却期结束 | DORMANT (Pod 销毁) |
| COOLING | 收到新请求 | ACTIVE (取消回收) |

### 测试用例

| 测试用例 | 说明 |
|---------|------|
| 活跃 Pod 不回收 | 有 SSE 连接时，GC 循环不触发 COOLING |
| 空闲超时触发 COOLING | 无连接 + 超过 idle_timeout → 进入 COOLING |
| COOLING 期间收到请求 | 调用 `cancel_cooling()` → 回到 ACTIVE |
| 冷却期结束销毁 Pod | COOLING 超过 cooling_period → 调用 destroy_pod |
| GC 循环异常恢复 | GC 循环中异常不影响下次循环 |

### 测试文件结构

```python
# tests/unit/test_lifecycle.py
class TestLifecycleController:
    # 使用 FakePodManager 替代真实实现（不是 Mock）
    def test_active_pod_not_recycled_with_connections(self): ...
    def test_idle_timeout_triggers_cooling(self): ...
    def test_cancel_cooling_on_new_request(self): ...
    def test_cooling_period_ends_destroys_pod(self): ...
```

### FakePodManager（内存实现）

```python
class FakePodManager(PodManager):
    """内存实现，用于测试"""
    def __init__(self):
        self.pods: dict[str, PodInfo] = {}
        self.signals_sent: list[tuple[str, str]] = []

    async def create_pod(self, project_id: str) -> PodInfo: ...
    async def destroy_pod(self, project_id: str) -> None: ...
    # ... 其他方法
```

---

## 3. DockerPodManager 集成测试

**前置条件：** 本机有 Docker daemon 运行

### 测试用例

| 测试用例 | 操作 | 验证 |
|---------|------|------|
| 创建 Pod | `create_pod("test-proj")` | Docker 中存在容器 `atoms-agent-test-proj` |
| Pod 状态正确 | 创建后检查状态 | STARTING → (等待) → ACTIVE |
| 销毁 Pod | `destroy_pod("test-proj")` | 容器被删除 |
| 重复创建幂等 | 创建已存在的 Pod | 返回现有 Pod，不报错 |
| 列出 Pod | 创建 2 个后 `list_pods()` | 返回 2 个 PodInfo |
| 等待就绪 | `wait_ready(timeout=60)` | 健康检查通过返回 True |
| 等待超时 | 使用无效镜像 | 超时返回 False |
| 环境变量传递 | 创建 Pod | 容器内 `PROJECT_ID` 正确 |
| 资源限制生效 | 创建 Pod | 容器 memory/cpu 限制正确 |

### 测试文件结构

```python
# tests/integration/test_docker_manager.py
import pytest
import docker

@pytest.fixture
def docker_manager():
    manager = DockerPodManager()
    yield manager
    # teardown: 清理所有测试容器
    for pod in manager.list_pods():
        manager.destroy_pod(pod.project_id)

class TestDockerPodManager:
    @pytest.mark.integration
    async def test_create_and_destroy_pod(self, docker_manager): ...

    @pytest.mark.integration
    async def test_wait_ready_success(self, docker_manager): ...

    @pytest.mark.integration
    async def test_env_vars_passed_correctly(self, docker_manager): ...
```

### 测试用轻量镜像

```dockerfile
# tests/fixtures/test-agent/Dockerfile
FROM python:3.11-slim
RUN pip install fastapi uvicorn
COPY main.py /app/main.py
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```python
# tests/fixtures/test-agent/main.py
from fastapi import FastAPI
import os

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok", "project_id": os.getenv("PROJECT_ID")}
```

---

## 4. Gateway Proxy 集成测试

**策略：** 启动真实测试服务器，Gateway 代理到它

### 测试用例

| 测试用例 | 说明 |
|---------|------|
| HTTP 请求转发 | POST 请求正确转发，body/headers 完整 |
| SSE 流转发 | SSE 事件正确透传 |
| SSE 连接触发心跳 | 建立 SSE 连接后 HeartbeatTracker 记录 |
| SSE 断开触发记录 | 关闭 SSE 连接后记录断开时间 |
| Pod 不存在时创建 | 首次请求触发 Pod 创建 |
| Pod 启动中等待 | STARTING 状态时请求排队 |
| COOLING 状态取消回收 | COOLING 期间请求触发 cancel_cooling |
| 404 project 返回错误 | 不存在的 project 返回合适错误 |

### 测试文件结构

```python
# tests/integration/test_proxy.py
import pytest
from httpx import AsyncClient
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

@pytest.fixture
def mock_backend():
    """模拟 Backend 服务"""
    app = FastAPI()

    @app.post("/api/projects/{pid}/runs/{rid}/input")
    async def input_handler(pid: str, rid: str):
        return {"status": "ok", "project": pid}

    @app.get("/api/projects/{pid}/runs/{rid}/stream")
    async def stream_handler(pid: str, rid: str):
        async def generate():
            yield "data: hello\n\n"
            yield "data: world\n\n"
        return StreamingResponse(generate(), media_type="text/event-stream")

    return app

class TestGatewayProxy:
    @pytest.mark.integration
    async def test_http_request_forwarded(self, mock_backend): ...

    @pytest.mark.integration
    async def test_sse_stream_forwarded(self, mock_backend): ...

    @pytest.mark.integration
    async def test_sse_connect_registers_heartbeat(self, mock_backend): ...
```

---

## 5. 端到端测试

**策略：** Docker Compose 启动完整环境

### 测试环境配置

```yaml
# tests/e2e/docker-compose.test.yml
services:
  gateway:
    build: ../../gateway
    ports: ["8080:8080"]
    environment:
      - DEPLOYMENT_MODE=docker
      - AGENT_IMAGE=atoms-backend:test
      - IDLE_TIMEOUT=10  # 测试用短超时
      - COOLING_PERIOD=5
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
```

### 测试用例

| 测试用例 | 操作 | 验证 |
|---------|------|------|
| 完整请求流程 | 发送消息并接收 SSE 响应 | 响应正确 |
| 首次访问创建 Pod | 访问新 project | 容器被创建 |
| 多 project 隔离 | 同时访问 2 个 project | 创建 2 个独立容器 |
| 空闲回收 | SSE 断开后等待 | Pod 被销毁 |
| 冷却期取消 | COOLING 期间发请求 | Pod 保留 |
| Gateway 重启恢复 | 重启 Gateway | 已有 Pod 被正确识别 |

### 测试文件结构

```python
# tests/e2e/test_full_flow.py
import pytest
import subprocess
import httpx
import asyncio

@pytest.fixture(scope="module")
def e2e_env():
    """启动测试环境"""
    subprocess.run(["docker-compose", "-f", "docker-compose.test.yml", "up", "-d"])
    yield
    subprocess.run(["docker-compose", "-f", "docker-compose.test.yml", "down", "-v"])

class TestE2E:
    @pytest.mark.e2e
    async def test_full_message_flow(self, e2e_env):
        # 1. 建立 SSE 连接
        # 2. 发送消息
        # 3. 验证响应
        ...

    @pytest.mark.e2e
    async def test_idle_pod_recycled(self, e2e_env):
        # 1. 访问 project 创建 Pod
        # 2. 断开连接
        # 3. 等待 idle_timeout + cooling_period
        # 4. 验证 Pod 被销毁
        ...
```

---

## 6. 测试配置

### pytest 配置

```ini
# pytest.ini
[pytest]
markers =
    unit: 单元测试
    integration: 集成测试（需要 Docker）
    e2e: 端到端测试（完整环境）

testpaths = tests
asyncio_mode = auto

# 默认只跑单元测试
addopts = -m "unit"
```

### 运行命令

```bash
pytest -m unit           # 单元测试
pytest -m integration    # 集成测试
pytest -m e2e            # 端到端测试
pytest                   # 全部
```

---

## 7. 测试目录结构

```
gateway/
├── tests/
│   ├── conftest.py              # 共享 fixtures
│   ├── unit/
│   │   ├── __init__.py
│   │   ├── test_heartbeat.py    # HeartbeatTracker 测试
│   │   └── test_lifecycle.py    # LifecycleController 测试
│   ├── integration/
│   │   ├── __init__.py
│   │   ├── test_docker_manager.py  # DockerPodManager 测试
│   │   └── test_proxy.py           # Gateway Proxy 测试
│   ├── e2e/
│   │   ├── __init__.py
│   │   ├── docker-compose.test.yml
│   │   └── test_full_flow.py    # 端到端测试
│   └── fixtures/
│       └── test-agent/
│           ├── Dockerfile
│           └── main.py
```

---

## 8. 测试覆盖目标

| 模块 | 测试类型 | 覆盖目标 |
|------|---------|---------|
| HeartbeatTracker | Unit | 100% |
| LifecycleController | Unit | 90%+ |
| DockerPodManager | Integration | 80%+ |
| K8sPodManager | Integration | 80%（CI 可选） |
| Gateway Proxy | Integration | 80%+ |
| 完整流程 | E2E | 关键路径 |

---

## 9. 开发顺序建议

1. **HeartbeatTracker** - 最独立，适合 TDD 入门
2. **LifecycleController** - 依赖 FakePodManager
3. **DockerPodManager** - 需要 Docker 环境
4. **Gateway Proxy** - 整合前面模块
5. **E2E** - 最后验收

---

**文档结束**
