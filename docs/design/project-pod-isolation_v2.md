# Project 级别 Pod 隔离设计文档 v2

> 版本: v2.0
> 状态: 草稿待审阅
> 日期: 2026-01-26
> 基于: pod_design_1.md + project-pod-isolation.md 融合优化

---

## 1. 设计目标

### 1.1 核心目标

实现 **Project 级别的完全隔离**，每个 Project 运行在独立的 Pod/Container 中：

| 目标 | 说明 |
|------|------|
| **完全隔离** | Agent、LLM、工具、SQLite、Workspace 全部隔离 |
| **最小改动** | Backend 代码几乎零改动，直接复用 |
| **双模式支持** | Docker Compose + Kubernetes 统一架构 |
| **精确回收** | 基于 SSE 心跳的精确空闲检测 |
| **优雅生命周期** | 4 状态机：DORMANT → STARTING → ACTIVE → COOLING |

### 1.2 设计原则

1. **奥卡姆剃刀** - 最简实现，不引入 Prefect 等重量级框架
2. **零侵入** - Backend 代码不改，Gateway 独立新增
3. **复用优先** - Agent Pod = 现有 Backend，直接复用
4. **精确心跳** - SSE 连接即心跳，断开即离开

### 1.3 与前两版方案的对比

| 维度 | pod_design_1 | project-pod-isolation_v1 | **本方案 v2** |
|------|-------------|-------------------------|---------------|
| 隔离程度 | 仅工具 | 完全 | **完全** |
| Backend 改动 | 中等 | 大 | **几乎无** |
| 需要新写 Runtime | 是 | 否 | **否** |
| 心跳精度 | 手动更新 | SSE | **SSE** |
| 架构复杂度 | 中 | 高 | **低** |
| 总工作量 | 中 | 大 | **小** |

---

## 2. 整体架构

### 2.1 架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│                           Client (Web)                               │
│                    React Frontend + SSE Connection                   │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                          API Gateway                                 │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐   │
│  │   Pod Router     │  │ Heartbeat Tracker│  │    GC Loop       │   │
│  │ (by project_id)  │  │ (SSE connections)│  │ (idle cleanup)   │   │
│  └────────┬─────────┘  └──────────────────┘  └──────────────────┘   │
│           │                                                          │
│  ┌────────▼─────────────────────────────────────────────────────┐   │
│  │                    Pod Manager                                │   │
│  │  ┌─────────────────────┐  ┌─────────────────────┐            │   │
│  │  │  DockerPodManager   │  │   K8sPodManager     │            │   │
│  │  │  (docker-compose)   │  │   (kubernetes)      │            │   │
│  │  └─────────────────────┘  └─────────────────────┘            │   │
│  └──────────────────────────────────────────────────────────────┘   │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
            ┌───────────────────┼───────────────────┐
            ▼                   ▼                   ▼
     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
     │  Agent Pod  │     │  Agent Pod  │     │  Agent Pod  │
     │  Project-1  │     │  Project-2  │     │  Project-3  │
     │ ┌─────────┐ │     │ ┌─────────┐ │     │ ┌─────────┐ │
     │ │ FastAPI │ │     │ │ FastAPI │ │     │ │ FastAPI │ │
     │ │(Backend)│ │     │ │(Backend)│ │     │ │(Backend)│ │
     │ └─────────┘ │     │ └─────────┘ │     │ └─────────┘ │
     │ ┌─────────┐ │     │ ┌─────────┐ │     │ ┌─────────┐ │
     │ │ Agent   │ │     │ │ Agent   │ │     │ │ Agent   │ │
     │ │ Runner  │ │     │ │ Runner  │ │     │ │ Runner  │ │
     │ └─────────┘ │     │ └─────────┘ │     │ └─────────┘ │
     │ ┌─────────┐ │     │ ┌─────────┐ │     │ ┌─────────┐ │
     │ │ SQLite  │ │     │ │ SQLite  │ │     │ │ SQLite  │ │
     │ └─────────┘ │     │ └─────────┘ │     │ └─────────┘ │
     │     PVC     │     │     PVC     │     │     PVC     │
     └─────────────┘     └─────────────┘     └─────────────┘
```

### 2.2 核心理念

**Gateway 只做三件事：**
1. **路由** - 按 `project_id` 转发请求到对应 Pod
2. **心跳** - 追踪 SSE 连接，判断用户是否在线
3. **回收** - 空闲超时后销毁 Pod

**Agent Pod = 现有 Backend：**
- 直接复用 `atoms-backend` 镜像
- 只需传入 `PROJECT_ID` 环境变量
- 数据目录挂载到 `/app/data/projects/{project_id}`

---

## 3. 架构演进与请求流程详解

> 本节通过对比图和时间线，直观展示架构改造前后的变化和具体请求流程。

### 3.1 当前架构（改造前）

```
┌─────────────────────────────────────────────────────────────────────┐
│                        用户浏览器                                    │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                 React Frontend (localhost:3000)               │  │
│  │                                                               │  │
│  │   项目列表页  ──▶  GET /api/projects                          │  │
│  │   对话页面   ──▶  POST /api/projects/{pid}/runs/{rid}/input   │  │
│  │   事件监听   ──▶  GET /api/projects/{pid}/runs/{rid}/stream   │  │
│  │                                                               │  │
│  └───────────────────────────────────┬───────────────────────────┘  │
└──────────────────────────────────────┼──────────────────────────────┘
                                       │
                                       │ HTTP/SSE
                                       │ 所有请求都发到 localhost:8000
                                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Backend (localhost:8000)                         │
│                         单体架构                                     │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │                                                                │ │
│  │   Project A 的请求 ───┐                                        │ │
│  │                       │                                        │ │
│  │   Project B 的请求 ───┼──▶  共享 Python 进程  ──▶  共享资源     │ │
│  │                       │         │                              │ │
│  │   Project C 的请求 ───┘         │                              │ │
│  │                                 ▼                              │ │
│  │                    ┌─────────────────────────┐                 │ │
│  │                    │   所有 Project 的数据    │                 │ │
│  │                    │   都在这一个进程里处理    │                 │ │
│  │                    └─────────────────────────┘                 │ │
│  └────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘

⚠️  问题：所有 Project 共享资源，互相影响
```

### 3.2 新架构（改造后）

```
┌─────────────────────────────────────────────────────────────────────┐
│                        用户浏览器                                    │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                 React Frontend (localhost:3000)               │  │
│  │                                                               │  │
│  │   项目列表页  ──▶  GET /api/projects                          │  │
│  │   对话页面   ──▶  POST /api/projects/{pid}/runs/{rid}/input   │  │
│  │   事件监听   ──▶  GET /api/projects/{pid}/runs/{rid}/stream   │  │
│  │                                                               │  │
│  │   ⚠️ 唯一变化：API 地址从 8000 改成 8080                       │  │
│  │                                                               │  │
│  └───────────────────────────────────┬───────────────────────────┘  │
└──────────────────────────────────────┼──────────────────────────────┘
                                       │
                                       │ HTTP/SSE
                                       │ 所有请求发到 localhost:8080 (Gateway)
                                       ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Gateway (localhost:8080)                         │
│                        路由 + 生命周期管理                            │
│                                                                     │
│   收到请求后：                                                       │
│   1. 解析 URL 中的 project_id                                       │
│   2. 查找或创建对应的 Agent Pod                                      │
│   3. 把请求原样转发到 Pod                                            │
│   4. 把响应原样返回给前端                                            │
│                                                                     │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
          ┌─────────────────────┼─────────────────────┐
          │                     │                     │
          ▼                     ▼                     ▼
   ┌─────────────┐       ┌─────────────┐       ┌─────────────┐
   │ Agent Pod   │       │ Agent Pod   │       │ Agent Pod   │
   │ Project-A   │       │ Project-B   │       │ Project-C   │
   │             │       │             │       │             │
   │ 完整Backend │       │ 完整Backend │       │ 完整Backend │
   │ :8000       │       │ :8000       │       │ :8000       │
   │             │       │             │       │             │
   │ ┌─────────┐ │       │ ┌─────────┐ │       │ ┌─────────┐ │
   │ │ SQLite  │ │       │ │ SQLite  │ │       │ │ SQLite  │ │
   │ │ A.db    │ │       │ │ B.db    │ │       │ │ C.db    │ │
   │ └─────────┘ │       │ └─────────┘ │       │ └─────────┘ │
   └─────────────┘       └─────────────┘       └─────────────┘

✅  每个 Project 完全隔离，互不影响
```

### 3.3 具体请求流程示例

#### 场景：用户 Alice 打开 Project-A 的对话页面

**时间线：**

```
─────────────────────────────────────────────────────────────────────────────

T1: Alice 打开浏览器，访问 http://localhost:3000/project/A/chat

    ┌──────────┐
    │  浏览器   │
    │  Alice   │
    └────┬─────┘
         │
         │ 1. 页面加载，前端发起 SSE 连接
         │
         │    GET http://localhost:8080/api/projects/A/runs/1/stream
         │
         ▼
    ┌──────────┐
    │ Gateway  │  2. Gateway 收到请求
    │  :8080   │     - 解析出 project_id = "A"
    └────┬─────┘     - 检查：Project-A 的 Pod 存在吗？
         │
         │           答：不存在（第一次访问）
         │
         │ 3. Gateway 创建 Pod
         │
         ▼
    ┌──────────────────────────────────────┐
    │  Docker/K8s                          │
    │                                      │
    │  创建容器: atoms-agent-A             │
    │  镜像: atoms-backend:latest          │
    │  环境变量: PROJECT_ID=A              │
    │  端口: 8000                          │
    │                                      │
    └──────────────────────────────────────┘
         │
         │ 4. 等待 Pod 就绪（健康检查通过）
         │    约 10-30 秒
         │
         ▼
    ┌──────────┐
    │Agent Pod │  5. Pod 就绪
    │ Project-A│
    │  :8000   │
    └────┬─────┘
         │
         │ 6. Gateway 把 SSE 请求转发到 Pod
         │
         │    GET http://atoms-agent-A:8000/api/projects/A/runs/1/stream
         │
         ▼
    ┌──────────┐
    │Agent Pod │  7. Pod 返回 SSE 流
    │ Project-A│
    └────┬─────┘
         │
         │ 8. Gateway 把 SSE 流转发给浏览器
         │
         ▼
    ┌──────────┐
    │  浏览器   │  9. Alice 看到对话页面
    │  Alice   │     SSE 连接建立成功
    └──────────┘

─────────────────────────────────────────────────────────────────────────────

T2: Alice 发送一条消息 "你好"

    ┌──────────┐
    │  浏览器   │
    │  Alice   │
    └────┬─────┘
         │
         │ POST http://localhost:8080/api/projects/A/runs/1/input
         │ Body: { "message": "你好" }
         │
         ▼
    ┌──────────┐
    │ Gateway  │  检查：Project-A 的 Pod 存在吗？
    │  :8080   │  答：存在（刚才创建的）
    └────┬─────┘
         │
         │ 直接转发
         │
         │ POST http://atoms-agent-A:8000/api/projects/A/runs/1/input
         │ Body: { "message": "你好" }
         │
         ▼
    ┌──────────┐
    │Agent Pod │  处理消息：
    │ Project-A│  - 调用 LLM
    │          │  - 执行工具
    │          │  - 通过 SSE 返回结果
    └────┬─────┘
         │
         │ SSE 事件流（通过之前建立的连接）
         │
         ▼
    ┌──────────┐
    │  浏览器   │  Alice 看到 AI 的回复
    │  Alice   │
    └──────────┘
```

### 3.4 多用户并发场景

```
┌──────────┐  ┌──────────┐  ┌──────────┐
│  Alice   │  │   Bob    │  │  Carol   │
│ Project-A│  │ Project-B│  │ Project-A│
└────┬─────┘  └────┬─────┘  └────┬─────┘
     │             │             │
     │ GET /A/...  │ GET /B/...  │ GET /A/...
     │             │             │
     └─────────────┼─────────────┘
                   │
                   ▼
            ┌──────────┐
            │ Gateway  │
            │  :8080   │
            └────┬─────┘
                 │
    ┌────────────┼────────────┐
    │            │            │
    │ project=A  │ project=B  │ project=A
    │            │            │
    ▼            ▼            ▼
┌────────┐  ┌────────┐  ┌────────┐
│Pod A   │  │Pod B   │  │Pod A   │
│        │  │        │  │(同一个) │
└────────┘  └────────┘  └────────┘

结果：
- Alice 和 Carol 都访问 Project-A，共用同一个 Pod
- Bob 访问 Project-B，使用另一个 Pod
- Project-A 和 Project-B 完全隔离
```

### 3.5 前端代码变化（仅改 API 地址）

```typescript
// frontend/src/api/client.ts

// ============ 改造前 ============
const API_BASE = "http://localhost:8000"

// ============ 改造后 ============
const API_BASE = "http://localhost:8080"  // 只改这一行！

// ============ 业务代码完全不变 ============

// 获取项目列表
async function getProjects() {
  return fetch(`${API_BASE}/api/projects`)  // 路径不变
}

// 发送消息
async function sendMessage(projectId, runId, message) {
  return fetch(`${API_BASE}/api/projects/${projectId}/runs/${runId}/input`, {
    method: 'POST',
    body: JSON.stringify({ message })
  })  // 路径不变
}

// 建立 SSE 连接
function connectSSE(projectId, runId) {
  return new EventSource(
    `${API_BASE}/api/projects/${projectId}/runs/${runId}/stream`
  )  // 路径不变
}
```

### 3.6 架构变化总结

```
┌─────────────────────────────────────────────────────────────────┐
│                         变化总结                                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  前端                                                           │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ 改动：API 地址 8000 → 8080                               │   │
│  │ 不变：所有 API 路径、请求格式、响应格式                    │   │
│  └─────────────────────────────────────────────────────────┘   │
│                              │                                  │
│                              ▼                                  │
│  Gateway (新增)                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ 职责：                                                   │   │
│  │ 1. 按 project_id 路由请求                               │   │
│  │ 2. 自动创建/销毁 Pod                                    │   │
│  │ 3. 追踪 SSE 心跳                                        │   │
│  │ 4. 空闲回收                                             │   │
│  │                                                         │   │
│  │ 对前端透明：原样转发请求和响应                           │   │
│  └─────────────────────────────────────────────────────────┘   │
│                              │                                  │
│                              ▼                                  │
│  Agent Pod (= 现有 Backend)                                    │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │ 改动：几乎无（只加 PROJECT_ID 验证）                     │   │
│  │ 不变：所有业务逻辑、API 接口                             │   │
│  └─────────────────────────────────────────────────────────┘   │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**核心理念：**
1. 前端只改 API 地址（8000 → 8080）
2. Gateway 是透明代理，自动路由到正确的 Pod
3. Backend 代码几乎不改，直接作为 Pod 运行

---

## 4. Pod 生命周期

### 3.1 状态机

```
                    create_project()
                           │
                           ▼
                    ┌─────────────┐
                    │   DORMANT   │  ← Pod 不存在，数据在 PVC
                    │  (休眠态)    │
                    └──────┬──────┘
                           │ first request arrives
                           ▼
                    ┌─────────────┐
                    │  STARTING   │  ← Pod 正在创建
                    │  (启动中)    │     后续请求排队等待
                    └──────┬──────┘
                           │ health check passed
                           ▼
              ┌───────────────────────────┐
    request   │         ACTIVE            │  ← Pod 运行中
   ─────────▶ │        (活跃态)            │     正常处理请求
    SSE conn  │                           │
              └──────────────┬────────────┘
                             │ all SSE disconnected
                             │ + idle_timeout expired
                             ▼
                    ┌─────────────┐
                    │   COOLING   │  ← 准备回收
                    │  (冷却态)    │     等待优雅关闭
                    └──────┬──────┘
                           │ cooling_period expired
                           ▼
                    ┌─────────────┐
                    │   DORMANT   │  ← Pod 已销毁，数据保留
                    └─────────────┘

    * 在 COOLING 期间收到新请求 → 回到 ACTIVE
```

### 3.2 状态转换规则

| 当前状态 | 触发条件 | 目标状态 | 动作 |
|---------|---------|---------|------|
| DORMANT | 收到请求 | STARTING | 创建 Pod |
| STARTING | 健康检查通过 | ACTIVE | 开始处理请求 |
| STARTING | 超时 | DORMANT | 清理失败的 Pod |
| ACTIVE | SSE 全断开 + 空闲超时 | COOLING | 发送 SIGTERM |
| COOLING | 冷却期结束 | DORMANT | 销毁 Pod |
| COOLING | 收到新请求 | ACTIVE | 取消回收 |

### 3.3 配置参数

```python
@dataclass
class LifecycleConfig:
    # 空闲检测
    idle_timeout: int = 600           # 空闲超时（秒），默认 10 分钟
    cooling_period: int = 30          # 冷却期（秒），优雅关闭时间

    # 启动相关
    startup_timeout: int = 120        # Pod 启动超时（秒）
    health_check_interval: int = 2    # 健康检查间隔（秒）

    # GC 相关
    gc_interval: int = 60             # GC 循环间隔（秒）

    # 限制
    max_pods: int = 100               # 最大 Pod 数量
```

---

## 4. 心跳机制

### 4.1 SSE 连接即心跳

**核心思想：** 前端已有 SSE 长连接用于事件流，复用此连接作为心跳。

```
Client                          Gateway                         Agent Pod
   │                               │                                │
   │──── GET /stream ─────────────▶│                                │
   │                               │──── proxy SSE ────────────────▶│
   │◀──────────── SSE stream ──────┼◀───────────────────────────────│
   │                               │                                │
   │   [SSE 连接存在 = 用户在线]    │                                │
   │                               │                                │
   │──── close connection ────────▶│                                │
   │                               │                                │
   │                          [记录断开时间]                          │
   │                          [开始计时 idle_timeout]                 │
   │                               │                                │
   │                          [超时后进入 COOLING]                    │
```

### 4.2 心跳追踪器

```python
class HeartbeatTracker:
    """基于 SSE 连接的心跳追踪"""

    def __init__(self):
        # project_id -> 活跃 SSE 连接数
        self._connections: dict[str, int] = {}
        # project_id -> 最后一个连接断开的时间
        self._last_disconnect: dict[str, float] = {}

    def on_sse_connect(self, project_id: str) -> None:
        """SSE 连接建立"""
        self._connections[project_id] = self._connections.get(project_id, 0) + 1
        # 有新连接，清除断开时间
        self._last_disconnect.pop(project_id, None)

    def on_sse_disconnect(self, project_id: str) -> None:
        """SSE 连接断开"""
        count = self._connections.get(project_id, 1)
        if count <= 1:
            # 最后一个连接断开
            self._connections.pop(project_id, None)
            self._last_disconnect[project_id] = time.time()
        else:
            self._connections[project_id] = count - 1

    def get_idle_duration(self, project_id: str) -> float | None:
        """
        获取空闲时长（秒）
        Returns:
            - None: 有活跃连接，不算空闲
            - float: 空闲秒数
        """
        # 有活跃连接
        if self._connections.get(project_id, 0) > 0:
            return None

        # 检查断开时间
        disconnect_time = self._last_disconnect.get(project_id)
        if disconnect_time is None:
            return float('inf')  # 从未连接过

        return time.time() - disconnect_time

    def is_idle(self, project_id: str, timeout: int) -> bool:
        """检查是否空闲超时"""
        duration = self.get_idle_duration(project_id)
        if duration is None:
            return False
        return duration >= timeout
```

---

## 5. Gateway 实现

### 5.1 核心结构

```
gateway/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 应用入口
│   ├── config.py            # 配置管理
│   ├── router.py            # 请求路由
│   ├── proxy.py             # HTTP/SSE 代理
│   ├── lifecycle.py         # 生命周期控制器
│   ├── heartbeat.py         # 心跳追踪
│   └── pod_manager/
│       ├── __init__.py
│       ├── base.py          # 抽象接口
│       ├── docker.py        # Docker 实现
│       └── k8s.py           # K8s 实现
├── Dockerfile
└── requirements.txt
```

### 5.2 Gateway 主应用

```python
# gateway/app/main.py

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse, Response
from contextlib import asynccontextmanager
import httpx
import asyncio

from .config import settings
from .pod_manager import create_pod_manager, PodState
from .heartbeat import HeartbeatTracker
from .lifecycle import LifecycleController

# 全局组件
pod_manager = None
heartbeat_tracker = None
lifecycle_controller = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    global pod_manager, heartbeat_tracker, lifecycle_controller

    # 启动
    pod_manager = create_pod_manager(settings.deployment_mode)
    heartbeat_tracker = HeartbeatTracker()
    lifecycle_controller = LifecycleController(
        pod_manager=pod_manager,
        heartbeat_tracker=heartbeat_tracker,
        config=settings.lifecycle,
    )
    lifecycle_controller.start()

    yield

    # 关闭
    lifecycle_controller.stop()


app = FastAPI(title="Atoms Gateway", lifespan=lifespan)


@app.get("/health")
async def health():
    """Gateway 健康检查"""
    pods = await pod_manager.list_pods()
    return {
        "status": "ok",
        "deployment_mode": settings.deployment_mode,
        "pods": {
            "total": len(pods),
            "active": len([p for p in pods if p.state == PodState.ACTIVE]),
            "starting": len([p for p in pods if p.state == PodState.STARTING]),
        },
    }


# ============ 请求路由 ============

@app.api_route(
    "/api/projects/{project_id}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
)
async def proxy_to_pod(project_id: str, path: str, request: Request):
    """代理 API 请求到对应的 Agent Pod"""

    # 1. 确保 Pod 存在且就绪
    pod = await ensure_pod_ready(project_id)

    # 2. 构建目标 URL
    target_url = f"{pod.endpoint}/api/projects/{project_id}/{path}"
    if request.query_params:
        target_url += f"?{request.query_params}"

    # 3. 转发请求
    async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
        response = await client.request(
            method=request.method,
            url=target_url,
            headers=_filter_headers(request.headers),
            content=await request.body(),
        )

    return Response(
        content=response.content,
        status_code=response.status_code,
        headers=dict(response.headers),
    )


@app.get("/api/projects/{project_id}/runs/{run_id}/stream")
async def proxy_sse_stream(project_id: str, run_id: str, request: Request):
    """代理 SSE 流（带心跳追踪）"""

    # 1. 确保 Pod 存在
    pod = await ensure_pod_ready(project_id)

    # 2. 记录 SSE 连接
    heartbeat_tracker.on_sse_connect(project_id)

    # 3. 构建目标 URL
    target_url = f"{pod.endpoint}/api/projects/{project_id}/runs/{run_id}/stream"
    if request.query_params:
        target_url += f"?{request.query_params}"

    async def stream_with_heartbeat():
        """代理 SSE 流并追踪心跳"""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(None)) as client:
                async with client.stream("GET", target_url) as response:
                    async for chunk in response.aiter_bytes():
                        yield chunk
        finally:
            # SSE 断开时记录
            heartbeat_tracker.on_sse_disconnect(project_id)

    return StreamingResponse(
        stream_with_heartbeat(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ============ 辅助函数 ============

async def ensure_pod_ready(project_id: str):
    """确保 Pod 存在且就绪"""
    pod = await pod_manager.get_pod(project_id)

    # Pod 已就绪
    if pod and pod.state == PodState.ACTIVE:
        return pod

    # Pod 正在启动，等待
    if pod and pod.state == PodState.STARTING:
        ready = await pod_manager.wait_ready(
            project_id,
            timeout=settings.lifecycle.startup_timeout,
        )
        if not ready:
            raise HTTPException(503, f"Pod startup timeout for project {project_id}")
        return await pod_manager.get_pod(project_id)

    # Pod 在冷却期，取消回收
    if pod and pod.state == PodState.COOLING:
        await lifecycle_controller.cancel_cooling(project_id)
        return await pod_manager.get_pod(project_id)

    # Pod 不存在，创建
    pod = await pod_manager.create_pod(project_id)

    # 等待就绪
    ready = await pod_manager.wait_ready(
        project_id,
        timeout=settings.lifecycle.startup_timeout,
    )
    if not ready:
        await pod_manager.destroy_pod(project_id)
        raise HTTPException(503, f"Pod startup failed for project {project_id}")

    return await pod_manager.get_pod(project_id)


def _filter_headers(headers) -> dict:
    """过滤请求头"""
    skip = {"host", "content-length", "transfer-encoding"}
    return {k: v for k, v in headers.items() if k.lower() not in skip}
```

### 5.3 生命周期控制器

```python
# gateway/app/lifecycle.py

import asyncio
import logging
from dataclasses import dataclass

from .pod_manager import PodManager, PodState
from .heartbeat import HeartbeatTracker

logger = logging.getLogger(__name__)


@dataclass
class LifecycleConfig:
    idle_timeout: int = 600       # 10 分钟
    cooling_period: int = 30      # 30 秒
    gc_interval: int = 60         # 1 分钟


class LifecycleController:
    """Pod 生命周期控制器"""

    def __init__(
        self,
        pod_manager: PodManager,
        heartbeat_tracker: HeartbeatTracker,
        config: LifecycleConfig,
    ):
        self.pod_manager = pod_manager
        self.heartbeat = heartbeat_tracker
        self.config = config

        self._gc_task: asyncio.Task | None = None
        self._cooling_pods: dict[str, float] = {}  # project_id -> cooling_start_time

    def start(self):
        """启动 GC 循环"""
        if self._gc_task is None or self._gc_task.done():
            self._gc_task = asyncio.create_task(self._gc_loop())
            logger.info("Lifecycle controller started")

    def stop(self):
        """停止 GC 循环"""
        if self._gc_task and not self._gc_task.done():
            self._gc_task.cancel()
            logger.info("Lifecycle controller stopped")

    async def cancel_cooling(self, project_id: str):
        """取消冷却（收到新请求时）"""
        if project_id in self._cooling_pods:
            del self._cooling_pods[project_id]
            pod = await self.pod_manager.get_pod(project_id)
            if pod:
                pod.state = PodState.ACTIVE
            logger.info(f"Cancelled cooling for project {project_id}")

    async def _gc_loop(self):
        """GC 循环"""
        while True:
            try:
                await asyncio.sleep(self.config.gc_interval)
                await self._gc_cycle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"GC cycle error: {e}")

    async def _gc_cycle(self):
        """单次 GC 循环"""
        pods = await self.pod_manager.list_pods()

        for pod in pods:
            project_id = pod.project_id

            # ACTIVE -> COOLING（空闲超时）
            if pod.state == PodState.ACTIVE:
                if self.heartbeat.is_idle(project_id, self.config.idle_timeout):
                    logger.info(f"Project {project_id} idle, entering cooling")
                    pod.state = PodState.COOLING
                    self._cooling_pods[project_id] = asyncio.get_event_loop().time()
                    # 发送 SIGTERM 通知 Pod 准备关闭
                    await self.pod_manager.signal_pod(project_id, "SIGTERM")

            # COOLING -> DORMANT（冷却期结束）
            elif pod.state == PodState.COOLING:
                cooling_start = self._cooling_pods.get(project_id, 0)
                elapsed = asyncio.get_event_loop().time() - cooling_start

                if elapsed >= self.config.cooling_period:
                    logger.info(f"Project {project_id} cooling period ended, destroying")
                    await self.pod_manager.destroy_pod(project_id)
                    self._cooling_pods.pop(project_id, None)
```

### 5.4 Pod Manager 抽象

```python
# gateway/app/pod_manager/base.py

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PodState(Enum):
    DORMANT = "dormant"      # Pod 不存在
    STARTING = "starting"    # 正在创建
    ACTIVE = "active"        # 运行中
    COOLING = "cooling"      # 准备回收


@dataclass
class PodInfo:
    project_id: str
    state: PodState
    endpoint: str            # http://pod-address:8000
    container_id: Optional[str] = None  # Docker
    pod_name: Optional[str] = None      # K8s


class PodManager(ABC):
    """Pod 管理器抽象接口"""

    @abstractmethod
    async def create_pod(self, project_id: str) -> PodInfo:
        """创建 Pod"""
        pass

    @abstractmethod
    async def destroy_pod(self, project_id: str) -> None:
        """销毁 Pod"""
        pass

    @abstractmethod
    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        """获取 Pod 信息"""
        pass

    @abstractmethod
    async def list_pods(self) -> list[PodInfo]:
        """列出所有 Pod"""
        pass

    @abstractmethod
    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        """等待 Pod 就绪"""
        pass

    @abstractmethod
    async def signal_pod(self, project_id: str, signal: str) -> None:
        """向 Pod 发送信号"""
        pass
```

### 5.5 Docker Pod Manager

```python
# gateway/app/pod_manager/docker.py

import docker
import asyncio
import aiohttp
from docker.errors import NotFound
from typing import Optional

from .base import PodManager, PodInfo, PodState
from ..config import settings


class DockerPodManager(PodManager):
    """Docker 模式的 Pod 管理器"""

    def __init__(self):
        self.client = docker.from_env()
        self._pods: dict[str, PodInfo] = {}

    def _container_name(self, project_id: str) -> str:
        return f"atoms-agent-{project_id}"

    async def create_pod(self, project_id: str) -> PodInfo:
        container_name = self._container_name(project_id)

        # 检查是否已存在
        try:
            existing = self.client.containers.get(container_name)
            if existing.status == "running":
                return self._to_pod_info(existing, project_id, PodState.ACTIVE)
            existing.remove(force=True)
        except NotFound:
            pass

        # 创建容器
        container = self.client.containers.run(
            image=settings.agent_image,
            name=container_name,
            detach=True,
            network=settings.docker_network,
            environment={
                "PROJECT_ID": project_id,
                "ATOMS_DATA_ROOT": "/app/data",
                # 继承 LLM 配置
                "LLM_PROFILES_JSON": settings.llm_profiles_json,
                "LLM_DEFAULT_PROFILE_ID": settings.llm_default_profile_id,
            },
            volumes={
                f"{settings.data_root}/projects/{project_id}": {
                    "bind": f"/app/data/projects/{project_id}",
                    "mode": "rw",
                },
            },
            mem_limit=settings.pod_memory_limit,
            nano_cpus=int(settings.pod_cpu_limit * 1e9),
            labels={
                "atoms.project_id": project_id,
                "atoms.managed": "true",
            },
        )

        pod_info = PodInfo(
            project_id=project_id,
            state=PodState.STARTING,
            endpoint=f"http://{container_name}:8000",
            container_id=container.id,
        )
        self._pods[project_id] = pod_info
        return pod_info

    async def destroy_pod(self, project_id: str) -> None:
        container_name = self._container_name(project_id)
        try:
            container = self.client.containers.get(container_name)
            container.stop(timeout=30)
            container.remove()
        except NotFound:
            pass
        self._pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        container_name = self._container_name(project_id)
        try:
            container = self.client.containers.get(container_name)
            state = PodState.ACTIVE if container.status == "running" else PodState.STARTING
            # 保留已有状态（如 COOLING）
            if project_id in self._pods:
                state = self._pods[project_id].state
            return self._to_pod_info(container, project_id, state)
        except NotFound:
            return None

    async def list_pods(self) -> list[PodInfo]:
        containers = self.client.containers.list(
            filters={"label": "atoms.managed=true"}
        )
        pods = []
        for c in containers:
            project_id = c.labels.get("atoms.project_id")
            if project_id:
                state = self._pods.get(project_id, PodInfo("", PodState.ACTIVE, "")).state
                pods.append(self._to_pod_info(c, project_id, state))
        return pods

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        pod = self._pods.get(project_id)
        if not pod:
            return False

        start = asyncio.get_event_loop().time()
        while asyncio.get_event_loop().time() - start < timeout:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"{pod.endpoint}/health",
                        timeout=aiohttp.ClientTimeout(total=5),
                    ) as resp:
                        if resp.status == 200:
                            pod.state = PodState.ACTIVE
                            return True
            except Exception:
                pass
            await asyncio.sleep(2)
        return False

    async def signal_pod(self, project_id: str, signal: str) -> None:
        container_name = self._container_name(project_id)
        try:
            container = self.client.containers.get(container_name)
            container.kill(signal=signal)
        except NotFound:
            pass

    def _to_pod_info(self, container, project_id: str, state: PodState) -> PodInfo:
        return PodInfo(
            project_id=project_id,
            state=state,
            endpoint=f"http://{container.name}:8000",
            container_id=container.id,
        )
```

### 5.6 Kubernetes Pod Manager

```python
# gateway/app/pod_manager/k8s.py

from kubernetes import client, config as k8s_config
from kubernetes.client.rest import ApiException
import asyncio
import aiohttp
from typing import Optional

from .base import PodManager, PodInfo, PodState
from ..config import settings


class K8sPodManager(PodManager):
    """Kubernetes 模式的 Pod 管理器"""

    def __init__(self):
        try:
            k8s_config.load_incluster_config()
        except k8s_config.ConfigException:
            k8s_config.load_kube_config()

        self.core_api = client.CoreV1Api()
        self.namespace = settings.k8s_namespace
        self._pods: dict[str, PodInfo] = {}

    def _pod_name(self, project_id: str) -> str:
        return f"atoms-agent-{project_id}"

    def _service_name(self, project_id: str) -> str:
        return f"atoms-agent-{project_id}"

    async def create_pod(self, project_id: str) -> PodInfo:
        pod_name = self._pod_name(project_id)

        # 检查是否已存在
        try:
            existing = self.core_api.read_namespaced_pod(pod_name, self.namespace)
            if existing.status.phase == "Running":
                return self._to_pod_info(existing, project_id, PodState.ACTIVE)
            self.core_api.delete_namespaced_pod(pod_name, self.namespace)
        except ApiException as e:
            if e.status != 404:
                raise

        # 创建 Pod
        pod_manifest = self._build_pod_manifest(project_id)
        self.core_api.create_namespaced_pod(self.namespace, pod_manifest)

        # 创建 Service
        await self._ensure_service(project_id)

        endpoint = f"http://{self._service_name(project_id)}.{self.namespace}.svc.cluster.local:8000"
        pod_info = PodInfo(
            project_id=project_id,
            state=PodState.STARTING,
            endpoint=endpoint,
            pod_name=pod_name,
        )
        self._pods[project_id] = pod_info
        return pod_info

    def _build_pod_manifest(self, project_id: str) -> dict:
        return {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": self._pod_name(project_id),
                "labels": {
                    "app": "atoms-agent",
                    "atoms.project_id": project_id,
                    "atoms.managed": "true",
                },
            },
            "spec": {
                "containers": [{
                    "name": "agent",
                    "image": settings.agent_image,
                    "ports": [{"containerPort": 8000}],
                    "env": [
                        {"name": "PROJECT_ID", "value": project_id},
                        {"name": "ATOMS_DATA_ROOT", "value": "/app/data"},
                        {"name": "LLM_PROFILES_JSON", "value": settings.llm_profiles_json},
                        {"name": "LLM_DEFAULT_PROFILE_ID", "value": settings.llm_default_profile_id},
                    ],
                    "resources": {
                        "requests": {
                            "memory": settings.pod_memory_request,
                            "cpu": settings.pod_cpu_request,
                        },
                        "limits": {
                            "memory": settings.pod_memory_limit,
                            "cpu": str(settings.pod_cpu_limit),
                        },
                    },
                    "volumeMounts": [{
                        "name": "project-data",
                        "mountPath": f"/app/data/projects/{project_id}",
                        "subPath": f"projects/{project_id}",
                    }],
                    "readinessProbe": {
                        "httpGet": {"path": "/health", "port": 8000},
                        "initialDelaySeconds": 5,
                        "periodSeconds": 10,
                    },
                    "livenessProbe": {
                        "httpGet": {"path": "/health", "port": 8000},
                        "initialDelaySeconds": 15,
                        "periodSeconds": 20,
                    },
                }],
                "volumes": [{
                    "name": "project-data",
                    "persistentVolumeClaim": {
                        "claimName": settings.k8s_pvc_name,
                    },
                }],
                "restartPolicy": "Always",
            },
        }

    async def _ensure_service(self, project_id: str) -> None:
        service_name = self._service_name(project_id)
        try:
            self.core_api.read_namespaced_service(service_name, self.namespace)
        except ApiException as e:
            if e.status == 404:
                service = {
                    "apiVersion": "v1",
                    "kind": "Service",
                    "metadata": {"name": service_name},
                    "spec": {
                        "selector": {"atoms.project_id": project_id},
                        "ports": [{"port": 8000, "targetPort": 8000}],
                    },
                }
                self.core_api.create_namespaced_service(self.namespace, service)

    async def destroy_pod(self, project_id: str) -> None:
        pod_name = self._pod_name(project_id)
        service_name = self._service_name(project_id)

        try:
            self.core_api.delete_namespaced_pod(
                pod_name, self.namespace, grace_period_seconds=30
            )
        except ApiException as e:
            if e.status != 404:
                raise

        try:
            self.core_api.delete_namespaced_service(service_name, self.namespace)
        except ApiException as e:
            if e.status != 404:
                raise

        self._pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        pod_name = self._pod_name(project_id)
        try:
            pod = self.core_api.read_namespaced_pod(pod_name, self.namespace)
            state = PodState.ACTIVE if pod.status.phase == "Running" else PodState.STARTING
            if project_id in self._pods:
                state = self._pods[project_id].state
            return self._to_pod_info(pod, project_id, state)
        except ApiException as e:
            if e.status == 404:
                return None
            raise

    async def list_pods(self) -> list[PodInfo]:
        pods = self.core_api.list_namespaced_pod(
            self.namespace,
            label_selector="atoms.managed=true",
        )
        result = []
        for pod in pods.items:
            project_id = pod.metadata.labels.get("atoms.project_id")
            if project_id:
                state = self._pods.get(project_id, PodInfo("", PodState.ACTIVE, "")).state
                result.append(self._to_pod_info(pod, project_id, state))
        return result

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        pod = self._pods.get(project_id)
        if not pod:
            return False

        start = asyncio.get_event_loop().time()
        while asyncio.get_event_loop().time() - start < timeout:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"{pod.endpoint}/health",
                        timeout=aiohttp.ClientTimeout(total=5),
                    ) as resp:
                        if resp.status == 200:
                            pod.state = PodState.ACTIVE
                            return True
            except Exception:
                pass
            await asyncio.sleep(2)
        return False

    async def signal_pod(self, project_id: str, signal: str) -> None:
        # K8s 不直接支持信号，通过 exec 发送
        pod_name = self._pod_name(project_id)
        try:
            # 使用 preStop hook 或直接删除
            pass
        except Exception:
            pass

    def _to_pod_info(self, pod, project_id: str, state: PodState) -> PodInfo:
        endpoint = f"http://{self._service_name(project_id)}.{self.namespace}.svc.cluster.local:8000"
        return PodInfo(
            project_id=project_id,
            state=state,
            endpoint=endpoint,
            pod_name=pod.metadata.name,
        )
```

---

## 6. Backend 改动

### 6.1 改动点（极少）

Backend 只需要支持 **单 Project 模式**：

```python
# backend/app/settings.py

class Settings(BaseSettings):
    # 新增：单 Project 模式
    project_id: str | None = None  # 从环境变量 PROJECT_ID 读取

    @property
    def is_single_project_mode(self) -> bool:
        return self.project_id is not None
```

```python
# backend/app/db/router.py

def project_paths(project_id: str) -> ProjectPaths:
    # 如果是单 Project 模式，验证 project_id 匹配
    if settings.project_id and project_id != settings.project_id:
        raise ValueError(f"Project ID mismatch: {project_id} != {settings.project_id}")

    # 其余逻辑不变
    ...
```

### 6.2 优雅关闭

```python
# backend/app/main.py

import signal

shutdown_event = asyncio.Event()

def handle_sigterm(signum, frame):
    logger.info("Received SIGTERM, initiating graceful shutdown")
    shutdown_event.set()

signal.signal(signal.SIGTERM, handle_sigterm)

@app.on_event("shutdown")
async def shutdown():
    """优雅关闭"""
    # 1. 停止接受新请求（uvicorn 处理）

    # 2. 取消正在进行的 Agent 任务
    # 这里可以设置取消标志，让 Agent 循环检查并退出

    # 3. 等待 SSE 连接关闭（最多 10 秒）
    # ...

    # 4. 刷新数据库
    await db_store.flush_all()

    logger.info("Graceful shutdown completed")
```

---

## 7. 部署配置

### 7.1 Docker Compose

```yaml
# docker-compose.yml

version: '3.8'

services:
  gateway:
    build:
      context: ./gateway
      dockerfile: Dockerfile
    ports:
      - "8080:8080"
    environment:
      - DEPLOYMENT_MODE=docker
      - DOCKER_NETWORK=atoms-network
      - AGENT_IMAGE=atoms-backend:latest
      - DATA_ROOT=/app/data
      - POD_MEMORY_LIMIT=4g
      - POD_CPU_LIMIT=2
      - IDLE_TIMEOUT=600
      - COOLING_PERIOD=30
      # LLM 配置（传递给 Agent Pod）
      - LLM_PROFILES_JSON=${LLM_PROFILES_JSON}
      - LLM_DEFAULT_PROFILE_ID=${LLM_DEFAULT_PROFILE_ID}
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - atoms-data:/app/data
    networks:
      - atoms-network

  # Agent Pod 镜像（仅构建）
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    image: atoms-backend:latest
    profiles:
      - build-only

networks:
  atoms-network:
    driver: bridge

volumes:
  atoms-data:
```

### 7.2 Helm Chart

```yaml
# helm/values.yaml

gateway:
  replicaCount: 2
  image:
    repository: registry/atoms-gateway
    tag: "v1.0.0"

  config:
    deploymentMode: kubernetes
    idleTimeout: 600
    coolingPeriod: 30
    maxPods: 100

  resources:
    requests:
      memory: "256Mi"
      cpu: "200m"
    limits:
      memory: "512Mi"
      cpu: "500m"

agent:
  image:
    repository: registry/atoms-backend
    tag: "v1.0.0"

  resources:
    requests:
      memory: "2Gi"
      cpu: "1"
    limits:
      memory: "4Gi"
      cpu: "2"

storage:
  pvcName: atoms-data-pvc
  storageClass: nfs
  size: 100Gi
```

```yaml
# helm/templates/gateway-deployment.yaml

apiVersion: apps/v1
kind: Deployment
metadata:
  name: atoms-gateway
spec:
  replicas: {{ .Values.gateway.replicaCount }}
  selector:
    matchLabels:
      app: atoms-gateway
  template:
    metadata:
      labels:
        app: atoms-gateway
    spec:
      serviceAccountName: atoms-gateway
      containers:
        - name: gateway
          image: "{{ .Values.gateway.image.repository }}:{{ .Values.gateway.image.tag }}"
          ports:
            - containerPort: 8080
          env:
            - name: DEPLOYMENT_MODE
              value: kubernetes
            - name: K8S_NAMESPACE
              value: {{ .Release.Namespace }}
            - name: AGENT_IMAGE
              value: "{{ .Values.agent.image.repository }}:{{ .Values.agent.image.tag }}"
            - name: K8S_PVC_NAME
              value: {{ .Values.storage.pvcName }}
            - name: IDLE_TIMEOUT
              value: "{{ .Values.gateway.config.idleTimeout }}"
          resources:
            {{- toYaml .Values.gateway.resources | nindent 12 }}
```

```yaml
# helm/templates/rbac.yaml

apiVersion: v1
kind: ServiceAccount
metadata:
  name: atoms-gateway
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: atoms-pod-manager
rules:
  - apiGroups: [""]
    resources: ["pods", "services"]
    verbs: ["create", "delete", "get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: atoms-gateway-binding
subjects:
  - kind: ServiceAccount
    name: atoms-gateway
roleRef:
  kind: Role
  name: atoms-pod-manager
  apiGroup: rbac.authorization.k8s.io
```

---

## 8. 数据持久化

### 8.1 存储结构

```
${DATA_ROOT}/
└── projects/
    ├── {project_id_1}/
    │   ├── project.db        # SQLite
    │   └── workspace/        # 工作区
    │       ├── ATOMS.md
    │       ├── atoms/
    │       ├── lab/
    │       ├── products/
    │       └── ...
    ├── {project_id_2}/
    │   └── ...
    └── ...
```

### 8.2 挂载策略

**Docker：**
- 宿主机目录 `./data` 挂载到 `/app/data`
- 每个 Agent Pod 只挂载自己的 project 子目录

**K8s：**
- 共享 PVC（ReadWriteMany）
- 每个 Agent Pod 使用 `subPath` 只访问自己的目录

### 8.3 数据隔离保证

| 层级 | 机制 |
|------|------|
| **Pod 级别** | 每个 Pod 只挂载自己的 project 目录 |
| **代码级别** | Backend 验证 `PROJECT_ID` 匹配 |
| **文件系统** | Path Jail 防止路径遍历 |

---

## 9. 监控与可观测性

### 9.1 Gateway Metrics

```python
from prometheus_client import Counter, Gauge, Histogram

# Pod 指标
pods_total = Gauge(
    "atoms_pods_total",
    "Total number of pods",
    ["state"],  # dormant, starting, active, cooling
)

pod_startup_duration = Histogram(
    "atoms_pod_startup_seconds",
    "Pod startup duration",
    buckets=[5, 10, 30, 60, 120],
)

pod_lifetime_duration = Histogram(
    "atoms_pod_lifetime_seconds",
    "Pod lifetime before recycling",
    buckets=[60, 300, 600, 1800, 3600],
)

# 请求指标
requests_total = Counter(
    "atoms_gateway_requests_total",
    "Total requests",
    ["project_id", "method", "status"],
)

# 心跳指标
active_connections = Gauge(
    "atoms_active_sse_connections",
    "Active SSE connections",
    ["project_id"],
)
```

### 9.2 日志

```python
import structlog

logger = structlog.get_logger()

# 关键事件
logger.info("pod_created", project_id=project_id)
logger.info("pod_destroyed", project_id=project_id, lifetime=lifetime, reason=reason)
logger.info("pod_cooling_started", project_id=project_id, idle_duration=idle_duration)
logger.info("pod_cooling_cancelled", project_id=project_id)
logger.warning("pod_startup_timeout", project_id=project_id)
```

---

## 10. 实施路线图

### Phase 1: Gateway 基础（3-4 天）

- [ ] Gateway FastAPI 框架搭建
- [ ] 配置管理
- [ ] HTTP 代理实现
- [ ] SSE 代理实现

### Phase 2: Pod 管理（3-4 天）

- [ ] PodManager 抽象接口
- [ ] DockerPodManager 实现
- [ ] 健康检查和等待就绪

### Phase 3: 生命周期（2-3 天）

- [ ] HeartbeatTracker 实现
- [ ] LifecycleController 实现
- [ ] GC 循环和状态转换

### Phase 4: Docker Compose 部署（1-2 天）

- [ ] docker-compose.yml 配置
- [ ] 端到端测试
- [ ] 文档

### Phase 5: K8s 支持（3-4 天）

- [ ] K8sPodManager 实现
- [ ] Helm Chart
- [ ] RBAC 配置
- [ ] K8s 环境测试

### Phase 6: 优化（2-3 天）

- [ ] 监控指标
- [ ] 日志完善
- [ ] 性能测试

**总计：约 2-3 周**

---

## 11. 风险与缓解

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| **冷启动延迟** | 首次访问等待 10-30s | 1. 镜像优化（减小体积）<br>2. 前端 loading 提示<br>3. 可选：预热池 |
| **资源耗尽** | Pod 数量超限 | 1. max_pods 限制<br>2. 监控告警<br>3. 更激进的回收策略 |
| **Gateway 单点** | 服务不可用 | 1. 多副本部署<br>2. 无状态设计（状态在 Pod） |
| **SSE 中断** | 误判用户离线 | 1. 前端自动重连<br>2. 宽松的 idle_timeout |

---

## 12. 待确认问题

1. **空闲超时**：默认 10 分钟是否合适？
2. **资源配置**：默认 2Gi 内存 + 1 CPU 是否满足？
3. **存储方案**：K8s 用什么存储类（NFS/CephFS）？
4. **最大 Pod 数**：预期多少人同时使用？
5. **冷启动容忍度**：首次访问等 10-30s 可接受吗？

---

## 13. 总结

### 方案优势

1. **隔离彻底** - Agent、LLM、工具、SQLite、Workspace 完全隔离
2. **改动最小** - Backend 几乎零改动，Gateway 独立新增
3. **复用代码** - Agent Pod = 现有 Backend 镜像
4. **心跳精确** - SSE 连接即心跳
5. **生命周期完善** - 4 状态机，优雅回收
6. **双模式支持** - Docker + K8s 统一架构

### 与前两版对比

| 维度 | pod_design_1 | v1 | **v2（本方案）** |
|------|-------------|-----|-----------------|
| 隔离程度 | 部分 | 完全 | **完全** |
| Backend 改动 | 中 | 大 | **极小** |
| 新写代码量 | 中 | 大 | **小** |
| 架构清晰度 | 中 | 中 | **高** |
| 实施难度 | 中 | 高 | **低** |

---

**文档结束**
