# 多用户配置隔离与协作设计

> 版本: v1.0  
> 状态: 设计方案  
> 日期: 2026-01-27  
> 基于: project-pod-isolation_v2.md + gateway-layered-design.md  

---

## 1. 需求背景

### 1.1 核心需求

**需求1：用户级别配置隔离**
- 不同用户（即使在同一个Project中）应该有独立的配置：
  - LLM配置（API key、模型选择、temperature等）
  - Chat历史记录（Run、Thread、Messages）
  - 个人偏好设置（UI主题、通知设置等）

**需求2：同一Project多用户协作**
- 多个用户可以在同一个Project内共同分析
- 用户可以查看其他成员的分析结果（只读）
- 项目文件系统（Workspace）是共享的
- 需要明确的成员管理和权限控制

### 1.2 设计目标

| 目标 | 说明 |
|------|------|
| **隔离性** | 用户的配置、历史记录完全隔离，互不干扰 |
| **协作性** | 同一项目内成员可以共享workspace和产物 |
| **安全性** | API key加密存储，用户无法访问他人的密钥 |
| **灵活性** | 支持配置继承（User > Project > Global） |
| **可扩展性** | 未来可增加更多用户级别配置项 |

---

## 2. 整体架构

### 2.1 三层数据模型

```
┌─────────────────────────────────────────────────────────────────┐
│                       数据分层设计                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Level 1: Global (Gateway管理 - 跨Project)                      │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ auth.db                                                   │  │
│  │ - users (用户基础信息)                                     │  │
│  │                                                           │  │
│  │ projects_index.db                                         │  │
│  │ - projects (项目元信息 + owner)                            │  │
│  │ - project_members (项目成员关系表) ★新增                  │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                 │
│  Level 2: Project-Shared (Pod内共享数据 - 所有成员可见)          │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ projects/{project_id}/project.db                          │  │
│  │ - projects (项目元数据)                                    │  │
│  │ - shared_artifacts (共享的产出物) ★新增                   │  │
│  │                                                           │  │
│  │ projects/{project_id}/workspace/                          │  │
│  │ - 工作区文件（所有成员可见）                               │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                 │
│  Level 3: User-Private (Pod内按用户隔离 - 仅本人可见)           │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ projects/{project_id}/project.db                          │  │
│  │ - user_configs (用户个人配置) ★新增                        │  │
│  │   ├─ llm_profile_id                                        │  │
│  │   ├─ llm_api_key_encrypted (加密存储)                      │  │
│  │   ├─ llm_temperature, llm_max_tokens                       │  │
│  │   └─ preferences_json                                      │  │
│  │                                                           │  │
│  │ - runs (带user_id) - 用户的对话会话 ★扩展                 │  │
│  │ - threads (带user_id) ★扩展                               │  │
│  │ - messages (带user_id) ★扩展                              │  │
│  │ - events (带user_id) ★扩展                                │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 核心概念

| 概念 | 说明 | 作用域 |
|------|------|--------|
| **User** | 用户账号 | Global |
| **Project** | 协作项目空间 | Global索引 + 独立Pod |
| **Project Member** | 项目成员关系 | Global |
| **User Config** | 用户在项目中的个人配置 | Project内 |
| **Run** | 用户的对话会话 | Project内 + User隔离 |
| **Workspace** | 项目文件系统 | Project内共享 |
| **Shared Artifact** | 共享产物 | Project内共享 |

### 2.3 设计原则

1. **Project = 协作空间**：一个Project是一个协作空间，多个用户可以加入
2. **Run = 用户私有会话**：每个Run属于特定用户，记录他的对话历史
3. **Config = 用户私有配置**：每个用户在Project中有自己的配置（LLM key等）
4. **Workspace = 共享存储**：工作区文件是所有成员可见的共享数据
5. **权限分层**：Project级别权限（owner/member/viewer） + Run级别权限（仅创建者可修改）

---

## 3. 数据模型详细设计

### 3.1 Gateway层数据（Global）

#### auth.db (已有，无需改动)

```sql
-- 用户表
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    email TEXT,
    is_admin BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
```

#### projects_index.db (扩展)

```sql
-- 项目表（已有）
CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,           -- 项目创建者
    name TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(owner_id) REFERENCES users(user_id)
);

-- ★新增：项目成员表
CREATE TABLE IF NOT EXISTS project_members (
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL,               -- 'owner' | 'member' | 'viewer'
    joined_at TEXT NOT NULL,
    PRIMARY KEY(project_id, user_id),
    FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_project_members_user ON project_members(user_id);
CREATE INDEX IF NOT EXISTS idx_project_members_project ON project_members(project_id);
```

#### 成员角色定义

```python
class ProjectRole(Enum):
    OWNER = "owner"      # 项目创建者，拥有所有权限
    MEMBER = "member"    # 普通成员，可以创建runs、访问workspace
    VIEWER = "viewer"    # 只读成员，只能查看（可选实现）
```

### 3.2 Pod内数据（Project级别）

#### projects/{project_id}/project.db (扩展schema.sql)

```sql
-- ============ 已有表（保持不变）============

-- 项目元信息
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- ============ 扩展已有表（增加user_id列）============

-- ★扩展：runs表增加user_id
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,            -- ★新增：Run属于哪个用户
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    dataset_dir TEXT,
    current_step TEXT,
    pinned_facts_ref TEXT,
    llm_profile_id TEXT,              -- Run级别的LLM配置
    cancel_req INTEGER NOT NULL DEFAULT 0,
    cancelled_at TEXT,
    last_event_seq INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_runs_project ON runs(project_id);
CREATE INDEX IF NOT EXISTS idx_runs_user ON runs(user_id);                    -- ★新增
CREATE INDEX IF NOT EXISTS idx_runs_project_user ON runs(project_id, user_id); -- ★新增

-- ★扩展：threads表增加user_id
CREATE TABLE IF NOT EXISTS threads (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    user_id TEXT NOT NULL,            -- ★新增
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_threads_user ON threads(user_id); -- ★新增

-- ★扩展：messages表增加user_id
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    user_id TEXT NOT NULL,            -- ★新增：消息属于哪个用户
    role TEXT NOT NULL,
    type TEXT NOT NULL,
    content_text TEXT,
    content_ref TEXT,
    superseded_by TEXT,
    supersedes TEXT,
    token_count INTEGER,
    importance TEXT NOT NULL DEFAULT 'normal',
    created_at TEXT NOT NULL,
    FOREIGN KEY(thread_id) REFERENCES threads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_thread_created_at ON messages(thread_id, created_at);
CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(user_id); -- ★新增

-- ★扩展：events表增加user_id
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    user_id TEXT NOT NULL,            -- ★新增：事件属于哪个用户
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
    UNIQUE(run_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_events_run_seq ON events(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id); -- ★新增

-- ★扩展：tool_approvals表增加user_id
CREATE TABLE IF NOT EXISTS tool_approvals (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    thread_id TEXT NOT NULL,
    user_id TEXT NOT NULL,            -- ★新增
    assistant_message_id TEXT,
    tool_call_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    arguments_json TEXT NOT NULL,
    preview_json TEXT,
    payload_ref TEXT,
    payload_sha256 TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    decided_by TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    executed_at TEXT,
    FOREIGN KEY(run_id) REFERENCES runs(id) ON DELETE CASCADE,
    FOREIGN KEY(thread_id) REFERENCES threads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tool_approvals_run_status_created ON tool_approvals(run_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_tool_approvals_user ON tool_approvals(user_id); -- ★新增

-- ============ 新增表 ============

-- ★新增：用户配置表（每个用户在这个project中的个人配置）
CREATE TABLE IF NOT EXISTS user_configs (
    user_id TEXT PRIMARY KEY,
    
    -- LLM配置（用户级别）
    llm_profile_id TEXT,              -- 用户选择的模型profile ID
    llm_api_key_encrypted TEXT,       -- 用户自己的API key（加密存储）
    llm_base_url TEXT,                -- 可选：用户自定义endpoint
    llm_model TEXT,                   -- 可选：用户自定义模型
    llm_temperature REAL,             -- 用户偏好的temperature
    llm_max_tokens INTEGER,           -- 用户偏好的max_tokens
    
    -- 其他个人偏好
    preferences_json TEXT,            -- JSON: UI偏好、通知设置等
    
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- ★新增：共享产物表（用于用户间共享分析结果）
CREATE TABLE IF NOT EXISTS shared_artifacts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    created_by_user_id TEXT NOT NULL,  -- 创建者
    name TEXT NOT NULL,
    type TEXT NOT NULL,                -- 'analysis' | 'report' | 'model' | 'dataset' etc.
    description TEXT,
    content_ref TEXT,                  -- 文件引用（workspace路径）
    metadata_json TEXT,                -- 额外元数据
    visibility TEXT NOT NULL DEFAULT 'project',  -- 'project' | 'private'
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_shared_artifacts_project ON shared_artifacts(project_id);
CREATE INDEX IF NOT EXISTS idx_shared_artifacts_creator ON shared_artifacts(created_by_user_id);
CREATE INDEX IF NOT EXISTS idx_shared_artifacts_type ON shared_artifacts(type);
```

### 3.3 文件系统结构

```
${DATA_ROOT}/
├── global/                          # 全局数据 (Gateway 管理)
│   ├── auth.db                      # 用户认证数据
│   └── projects_index.db            # 项目索引 + 成员关系
│
└── projects/                        # 项目数据 (Pod 管理)
    ├── {project_id_1}/
    │   ├── project.db               # 项目业务数据（含用户配置）
    │   │
    │   └── workspace/               # 工作区文件（共享）
    │       ├── ATOMS.md
    │       ├── shared/              # 明确的共享区域
    │       │   ├── datasets/
    │       │   ├── models/
    │       │   └── reports/
    │       │
    │       ├── users/               # 用户私有文件（可选）
    │       │   ├── user_123/
    │       │   ├── user_456/
    │       │   └── ...
    │       │
    │       ├── atoms/               # ATOMS系统文件
    │       ├── lab/
    │       └── products/
    │
    └── {project_id_2}/
        └── ...
```

---

## 4. API设计

### 4.1 Gateway层API（全局服务）

#### 项目成员管理

```http
# 列出项目成员
GET /api/projects/{project_id}/members
Response: {
  "members": [
    {
      "user_id": "user_123",
      "username": "alice",
      "role": "owner",
      "joined_at": "2026-01-27T10:00:00Z"
    },
    {
      "user_id": "user_456",
      "username": "bob",
      "role": "member",
      "joined_at": "2026-01-27T11:00:00Z"
    }
  ]
}

# 添加项目成员（仅owner可操作）
POST /api/projects/{project_id}/members
Request: {
  "user_id": "user_789",  # 或 "username": "charlie"
  "role": "member"
}
Response: {
  "message": "Member added successfully",
  "member": { ... }
}

# 移除项目成员（仅owner可操作）
DELETE /api/projects/{project_id}/members/{user_id}
Response: {
  "message": "Member removed successfully"
}

# 更改成员角色（仅owner可操作）
PUT /api/projects/{project_id}/members/{user_id}/role
Request: {
  "role": "member"  # 不能将owner改为其他角色
}
```

#### 用户的项目列表

```http
# 获取我的项目列表（包括owned和joined的）
GET /api/my/projects
Response: {
  "projects": [
    {
      "project_id": "proj_abc",
      "name": "My Project",
      "role": "owner",  # 我在这个项目中的角色
      "created_at": "...",
      "member_count": 3
    },
    {
      "project_id": "proj_xyz",
      "name": "Team Project",
      "role": "member",  # 我是成员
      "created_at": "...",
      "member_count": 5
    }
  ]
}
```

### 4.2 Pod层API（项目级别 - 通过Gateway代理）

#### 用户配置管理

```http
# 获取我的配置
GET /api/projects/{project_id}/my/config
Response: {
  "user_id": "user_123",
  "llm_profile_id": "openai-gpt4",
  "llm_api_key": "sk-...",  # 前端显示时需脱敏
  "llm_base_url": "https://api.openai.com/v1",
  "llm_model": "gpt-4-turbo-preview",
  "llm_temperature": 0.7,
  "llm_max_tokens": 2048,
  "preferences": {
    "theme": "dark",
    "auto_save": true
  },
  "created_at": "...",
  "updated_at": "..."
}

# 更新我的配置
PUT /api/projects/{project_id}/my/config
Request: {
  "llm_profile_id": "openai-gpt4",
  "llm_api_key": "sk-...",  # 可选：更新API key
  "llm_temperature": 0.7,
  "preferences": {
    "theme": "dark"
  }
}
Response: {
  "message": "Config updated successfully",
  "config": { ... }
}

# 删除我的API key（使用项目默认配置）
DELETE /api/projects/{project_id}/my/config/api-key
```

#### Run管理（用户私有会话）

```http
# 创建Run（自动关联当前用户）
POST /api/projects/{project_id}/runs
Request: {
  "name": "My Analysis Session",
  "llm_profile_id": "openai-gpt4"  # 可选：覆盖用户默认配置
}
Response: {
  "run_id": "run_abc",
  "thread_id": "thread_xyz",
  "user_id": "user_123",  # 自动填充
  "name": "My Analysis Session",
  "llm_profile_id": "openai-gpt4",
  "created_at": "..."
}

# 获取我的Runs
GET /api/projects/{project_id}/my/runs
Response: {
  "runs": [
    {
      "run_id": "run_abc",
      "name": "My Analysis",
      "status": "active",
      "created_at": "...",
      "message_count": 10
    },
    ...
  ]
}

# 获取特定Run（验证归属）
GET /api/projects/{project_id}/runs/{run_id}
# 如果run不属于当前用户 → 403 Forbidden

# 协作：查看其他成员的Runs（只读）
GET /api/projects/{project_id}/runs?user_id={user_id}&mode=readonly
Response: {
  "runs": [
    {
      "run_id": "run_xyz",
      "user_id": "user_456",
      "username": "bob",  # 显示创建者
      "name": "Bob's Analysis",
      "readonly": true,   # 标记为只读
      "created_at": "..."
    }
  ]
}
```

#### 共享产物管理

```http
# 创建共享产物
POST /api/projects/{project_id}/artifacts
Request: {
  "name": "Q1 Analysis Report",
  "type": "report",
  "description": "Quarterly analysis results",
  "content_ref": "workspace/shared/reports/q1_report.md",
  "visibility": "project"
}
Response: {
  "artifact_id": "artifact_abc",
  "created_by_user_id": "user_123",
  "created_by_username": "alice",
  "created_at": "..."
}

# 列出项目共享产物
GET /api/projects/{project_id}/artifacts
Response: {
  "artifacts": [
    {
      "artifact_id": "artifact_abc",
      "name": "Q1 Analysis Report",
      "type": "report",
      "created_by_username": "alice",
      "created_at": "..."
    },
    ...
  ]
}

# 获取产物详情
GET /api/projects/{project_id}/artifacts/{artifact_id}
```

---

## 5. 权限控制

### 5.1 三层权限模型

```
┌─────────────────────────────────────────────────────────────┐
│                      权限层次                                │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Level 1: Project级别权限                                   │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Owner   : 所有权限（管理成员、删除项目）              │  │
│  │ Member  : 读写权限（创建runs、访问workspace）         │  │
│  │ Viewer  : 只读权限（查看runs、workspace）（可选）     │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
│  Level 2: Run级别权限                                       │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Creator : 完全控制（修改、删除、发送消息）            │  │
│  │ Others  : 只读（查看历史、无法修改）                  │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
│  Level 3: Config级别权限                                    │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ Owner   : 只能修改自己的config                         │  │
│  │ Others  : 无法访问他人的API key                        │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 5.2 权限验证流程

```python
# Gateway依赖注入
async def verify_project_member(
    project_id: str,
    user: User = Depends(get_current_user),
    project_index: ProjectIndex = Depends(get_project_index),
) -> ProjectMember:
    """验证用户是项目成员"""
    member = project_index.get_member(project_id, user.user_id)
    if member is None:
        raise HTTPException(403, "Not a project member")
    return member

async def require_project_owner(
    project_id: str,
    user: User = Depends(get_current_user),
    project_index: ProjectIndex = Depends(get_project_index),
) -> None:
    """要求项目owner权限"""
    member = project_index.get_member(project_id, user.user_id)
    if member is None or member.role != ProjectRole.OWNER:
        raise HTTPException(403, "Project owner permission required")

# Pod内验证
async def verify_run_owner(
    project_id: str,
    run_id: str,
    user_id: str,
    db_store: DbStore,
) -> None:
    """验证Run归属"""
    run = db_store.get_run(project_id, run_id)
    if run.user_id != user_id:
        raise HTTPException(403, "Not the run owner")
```

### 5.3 权限矩阵

| 操作 | Owner | Member | Viewer | 非成员 |
|------|-------|--------|--------|--------|
| **Project管理** |
| 删除项目 | ✅ | ❌ | ❌ | ❌ |
| 添加成员 | ✅ | ❌ | ❌ | ❌ |
| 移除成员 | ✅ | ❌ | ❌ | ❌ |
| **Run管理** |
| 创建Run | ✅ | ✅ | ❌ | ❌ |
| 查看自己的Run | ✅ | ✅ | ✅ | ❌ |
| 修改自己的Run | ✅ | ✅ | ❌ | ❌ |
| 查看他人的Run | ✅ | ✅ | ✅ | ❌ |
| 修改他人的Run | ❌ | ❌ | ❌ | ❌ |
| **配置管理** |
| 修改自己的Config | ✅ | ✅ | ✅ | ❌ |
| 查看他人的Config | ❌ | ❌ | ❌ | ❌ |
| **Workspace** |
| 读取文件 | ✅ | ✅ | ✅ | ❌ |
| 写入文件 | ✅ | ✅ | ❌ | ❌ |
| **Artifacts** |
| 创建产物 | ✅ | ✅ | ❌ | ❌ |
| 查看产物 | ✅ | ✅ | ✅ | ❌ |

---

## 6. LLM配置继承机制

### 6.1 配置优先级

```python
# 配置继承链（从高到低优先级）
1. Run级别配置（创建run时指定llm_profile_id）
   ↓ 如果未指定
2. User级别配置（user_configs表）
   ↓ 如果未配置
3. Project级别默认配置（可选，未来扩展）
   ↓ 如果未配置
4. Gateway全局配置（LLM_PROFILES_JSON环境变量）
```

### 6.2 配置解析逻辑

```python
# backend/app/llm/config_resolver.py

@dataclass
class ResolvedLLMConfig:
    """解析后的LLM配置"""
    base_url: str
    api_key: str
    model: str
    temperature: float
    max_tokens: int
    temperature_structured: float
    source: str  # "run" | "user" | "project" | "global"


class LLMConfigResolver:
    """LLM配置解析器"""
    
    def __init__(
        self,
        db_store: DbStore,
        encryption: ConfigEncryption,
    ):
        self.db_store = db_store
        self.encryption = encryption
    
    def resolve_for_run(
        self,
        project_id: str,
        run_id: str,
        user_id: str,
    ) -> ResolvedLLMConfig:
        """为Run解析LLM配置"""
        
        # 1. 尝试Run级别配置
        run = self.db_store.get_run(project_id, run_id)
        if run.llm_profile_id:
            config = self._get_profile_config(run.llm_profile_id)
            if config:
                return ResolvedLLMConfig(source="run", **config)
        
        # 2. 尝试User级别配置
        user_config = self.db_store.get_user_config(project_id, user_id)
        if user_config and user_config.llm_api_key_encrypted:
            return ResolvedLLMConfig(
                base_url=user_config.llm_base_url or self._default_base_url(),
                api_key=self.encryption.decrypt(user_config.llm_api_key_encrypted),
                model=user_config.llm_model or self._default_model(),
                temperature=user_config.llm_temperature or 0.7,
                max_tokens=user_config.llm_max_tokens or 2048,
                temperature_structured=0.0,
                source="user",
            )
        
        # 3. 回退到全局配置
        profile = get_llm_profile(get_default_llm_profile_id())
        if profile:
            return ResolvedLLMConfig(
                base_url=profile.base_url,
                api_key=profile.api_key,
                model=profile.model,
                temperature=profile.temperature,
                max_tokens=profile.max_tokens,
                temperature_structured=profile.temperature_structured,
                source="global",
            )
        
        raise ValueError("No LLM configuration available")
```

### 6.3 配置示例场景

```
场景1：用户Alice使用自己的API key
- Alice在user_configs中配置了自己的OpenAI key
- 创建run时不指定llm_profile_id
- 系统使用Alice的key调用OpenAI

场景2：用户Bob临时切换模型
- Bob在user_configs中配置了默认使用GPT-4
- 创建run时指定llm_profile_id="claude-3"
- 系统使用Claude-3（覆盖用户默认配置）

场景3：用户Charlie没有配置key
- Charlie没有配置user_config
- 系统回退到全局配置（Gateway的LLM_PROFILES_JSON）
- 使用项目管理员配置的共享key

场景4：不同用户使用不同模型
- Alice: OpenAI GPT-4 (自己的key)
- Bob: Anthropic Claude (自己的key)
- Charlie: Qwen (全局共享key)
- 三人在同一个Project中协作，各自独立配置
```

---

## 7. 数据隔离保证

### 7.1 三层隔离机制

```
┌─────────────────────────────────────────────────────────────┐
│                    数据隔离机制                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Layer 1: Gateway层隔离                                     │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ - JWT验证：每个请求携带user_id                        │  │
│  │ - project_members表：验证用户是项目成员                │  │
│  │ - 权限检查：owner/member/viewer角色验证                │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
│  Layer 2: Pod层隔离                                         │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ - 所有查询强制加user_id过滤                            │  │
│  │ - Run CRUD: WHERE user_id = ?                          │  │
│  │ - Message查询: WHERE user_id = ?                       │  │
│  │ - Event查询: WHERE user_id = ?                         │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
│  Layer 3: 加密层隔离                                        │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ - API key使用Fernet加密存储                            │  │
│  │ - 每个用户的key独立加密                                │  │
│  │ - 无法通过数据库直接读取明文                           │  │
│  └───────────────────────────────────────────────────────┘  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 7.2 SQL查询示例

```sql
-- ❌ 错误：未过滤user_id
SELECT * FROM runs WHERE project_id = 'proj_abc';

-- ✅ 正确：按用户过滤
SELECT * FROM runs 
WHERE project_id = 'proj_abc' AND user_id = 'user_123';

-- ❌ 错误：修改他人的run
UPDATE runs SET status = 'cancelled' 
WHERE id = 'run_xyz';

-- ✅ 正确：验证归属后修改
UPDATE runs SET status = 'cancelled' 
WHERE id = 'run_xyz' AND user_id = 'user_123';

-- 协作场景：查看所有成员的runs（只读）
SELECT r.*, u.username 
FROM runs r
LEFT JOIN users u ON r.user_id = u.id
WHERE r.project_id = 'proj_abc'
ORDER BY r.created_at DESC;
```

### 7.3 API key加密实现

```python
# atoms_common/crypto.py

from cryptography.fernet import Fernet
import os
import base64


class ConfigEncryption:
    """配置加密服务"""
    
    def __init__(self, key: str | None = None):
        """
        初始化加密器
        
        Args:
            key: 加密密钥（32字节base64编码）
                 如果不提供，从环境变量CONFIG_ENCRYPTION_KEY读取
                 生产环境必须提供！
        """
        if key is None:
            key = os.getenv("CONFIG_ENCRYPTION_KEY")
        
        if not key:
            # 开发环境：生成临时key（重启后失效！）
            import warnings
            warnings.warn(
                "CONFIG_ENCRYPTION_KEY not set, using temporary key. "
                "Encrypted data will be lost on restart!"
            )
            key = Fernet.generate_key().decode()
        
        self.fernet = Fernet(key.encode() if isinstance(key, str) else key)
    
    def encrypt(self, plaintext: str) -> str:
        """加密字符串"""
        if not plaintext:
            return ""
        return self.fernet.encrypt(plaintext.encode()).decode()
    
    def decrypt(self, ciphertext: str) -> str:
        """解密字符串"""
        if not ciphertext:
            return ""
        return self.fernet.decrypt(ciphertext.encode()).decode()
    
    @staticmethod
    def generate_key() -> str:
        """生成新的加密密钥"""
        return Fernet.generate_key().decode()


# 使用示例
encryption = ConfigEncryption()

# 加密API key
encrypted_key = encryption.encrypt("sk-1234567890abcdef")
# 存储到数据库: llm_api_key_encrypted = encrypted_key

# 读取时解密
plaintext_key = encryption.decrypt(encrypted_key)
# 使用明文key调用LLM API
```

### 7.4 文件系统隔离（可选）

```python
# 如果需要用户私有文件，可以使用以下结构：

workspace/
├── shared/              # 所有成员可见
│   ├── datasets/
│   ├── models/
│   └── reports/
│
├── users/               # 用户私有文件
│   ├── user_123/
│   │   ├── drafts/
│   │   ├── temp/
│   │   └── private_notes.md
│   │
│   └── user_456/
│       └── ...
│
└── ATOMS.md

# 访问控制
def can_access_path(user_id: str, path: Path) -> bool:
    """检查用户是否可以访问路径"""
    
    # shared目录：所有成员可访问
    if path.is_relative_to("workspace/shared"):
        return True
    
    # users/{user_id}：仅本人可访问
    if path.is_relative_to(f"workspace/users/{user_id}"):
        return True
    
    # 其他用户目录：不可访问
    if path.is_relative_to("workspace/users/"):
        return False
    
    # 根目录文件：所有成员可访问
    return True
```

---

## 8. 工作流程示例

### 8.1 用户加入Project

```mermaid
sequenceDiagram
    participant Alice as Alice (Owner)
    participant Gateway
    participant DB as projects_index.db
    participant Pod
    
    Alice->>Gateway: POST /api/projects/{id}/members<br/>{user_id: "bob", role: "member"}
    Gateway->>Gateway: 验证Alice是owner
    Gateway->>DB: INSERT INTO project_members
    Gateway->>Pod: 通知Pod初始化Bob的config
    Pod->>Pod: INSERT INTO user_configs<br/>(默认值)
    Pod-->>Gateway: 初始化完成
    Gateway-->>Alice: 成员添加成功
```

### 8.2 用户配置LLM

```mermaid
sequenceDiagram
    participant Bob as Bob (Member)
    participant Gateway
    participant Pod
    participant DB as project.db
    
    Bob->>Gateway: PUT /api/projects/{id}/my/config<br/>{llm_api_key: "sk-..."}
    Gateway->>Gateway: 验证JWT，提取user_id
    Gateway->>Pod: 转发请求 (带user_id)
    Pod->>Pod: 加密API key
    Pod->>DB: UPDATE user_configs<br/>SET llm_api_key_encrypted=?<br/>WHERE user_id=?
    DB-->>Pod: 更新成功
    Pod-->>Gateway: 配置已更新
    Gateway-->>Bob: 配置已保存
```

### 8.3 用户创建Run并对话

```mermaid
sequenceDiagram
    participant Bob as Bob
    participant Gateway
    participant Pod
    participant DB as project.db
    participant LLM
    
    Bob->>Gateway: POST /api/projects/{id}/runs<br/>{name: "My Analysis"}
    Gateway->>Gateway: 提取user_id from JWT
    Gateway->>Pod: 转发 (user_id="bob")
    Pod->>DB: INSERT INTO runs<br/>(user_id="bob")
    Pod->>DB: SELECT llm_api_key_encrypted<br/>FROM user_configs<br/>WHERE user_id="bob"
    DB-->>Pod: 返回加密的key
    Pod->>Pod: 解密API key
    Pod-->>Bob: run_id, thread_id
    
    Note over Bob,LLM: 开始对话
    
    Bob->>Gateway: POST /api/projects/{id}/runs/{rid}/input<br/>{message: "分析数据"}
    Gateway->>Pod: 转发
    Pod->>DB: INSERT INTO messages<br/>(user_id="bob")
    Pod->>Pod: 使用Bob的API key
    Pod->>LLM: 调用LLM (Bob的key)
    LLM-->>Pod: AI响应
    Pod->>DB: INSERT INTO messages<br/>(role="assistant", user_id="bob")
    Pod-->>Bob: SSE事件流
```

### 8.4 查看其他成员的Run（协作）

```mermaid
sequenceDiagram
    participant Alice as Alice
    participant Gateway
    participant Pod
    participant DB
    
    Alice->>Gateway: GET /api/projects/{id}/runs?user_id=bob
    Gateway->>Gateway: 验证Alice是项目成员
    Gateway->>Pod: 转发
    Pod->>DB: SELECT * FROM runs<br/>WHERE project_id=? AND user_id="bob"
    DB-->>Pod: Bob的runs
    Pod->>Pod: 标记为readonly
    Pod-->>Alice: Bob的runs列表 (只读)
    
    Note over Alice: 可以查看历史<br/>但不能修改
```

---

## 9. 数据库迁移

### 9.1 迁移脚本

```python
# backend/app/db/migrations/add_user_isolation.py

"""
Migration: Add user isolation support
- Add user_id to existing tables
- Add user_configs table
- Add shared_artifacts table
"""

def migrate_schema(conn: sqlite3.Connection) -> None:
    """执行schema迁移"""
    
    # 1. 为runs表添加user_id列
    try:
        conn.execute("ALTER TABLE runs ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass  # 列已存在
    
    # 2. 为threads表添加user_id列
    try:
        conn.execute("ALTER TABLE threads ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # 3. 为messages表添加user_id列
    try:
        conn.execute("ALTER TABLE messages ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # 4. 为events表添加user_id列
    try:
        conn.execute("ALTER TABLE events ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # 5. 为tool_approvals表添加user_id列
    try:
        conn.execute("ALTER TABLE tool_approvals ADD COLUMN user_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # 6. 创建user_configs表
    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_configs (
            user_id TEXT PRIMARY KEY,
            llm_profile_id TEXT,
            llm_api_key_encrypted TEXT,
            llm_base_url TEXT,
            llm_model TEXT,
            llm_temperature REAL,
            llm_max_tokens INTEGER,
            preferences_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    
    # 7. 创建shared_artifacts表
    conn.execute("""
        CREATE TABLE IF NOT EXISTS shared_artifacts (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            created_by_user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            description TEXT,
            content_ref TEXT,
            metadata_json TEXT,
            visibility TEXT NOT NULL DEFAULT 'project',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
    """)
    
    # 8. 创建索引
    conn.execute("CREATE INDEX IF NOT EXISTS idx_runs_user ON runs(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_runs_project_user ON runs(project_id, user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_threads_user ON threads(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tool_approvals_user ON tool_approvals(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shared_artifacts_project ON shared_artifacts(project_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shared_artifacts_creator ON shared_artifacts(created_by_user_id)")
    
    conn.commit()


def migrate_data(conn: sqlite3.Connection, owner_id: str) -> None:
    """迁移已有数据（为现有记录填充owner_id）"""
    
    # 获取project的owner_id
    row = conn.execute("SELECT owner_id FROM projects LIMIT 1").fetchone()
    if row:
        owner_id = row[0]
    
    # 为已有的runs填充user_id（设为owner）
    conn.execute("""
        UPDATE runs 
        SET user_id = ? 
        WHERE user_id IS NULL
    """, (owner_id,))
    
    # 为已有的threads填充user_id
    conn.execute("""
        UPDATE threads 
        SET user_id = ? 
        WHERE user_id IS NULL
    """, (owner_id,))
    
    # 为已有的messages填充user_id
    conn.execute("""
        UPDATE messages 
        SET user_id = ? 
        WHERE user_id IS NULL
    """, (owner_id,))
    
    # 为已有的events填充user_id
    conn.execute("""
        UPDATE events 
        SET user_id = ? 
        WHERE user_id IS NULL
    """, (owner_id,))
    
    conn.commit()
```

### 9.2 Gateway数据库迁移

```python
# gateway/app/db/migrations/add_project_members.py

def migrate_gateway_db(conn: sqlite3.Connection) -> None:
    """Gateway数据库迁移"""
    
    # 创建project_members表
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_members (
            project_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            role TEXT NOT NULL,
            joined_at TEXT NOT NULL,
            PRIMARY KEY(project_id, user_id),
            FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
        )
    """)
    
    # 创建索引
    conn.execute("CREATE INDEX IF NOT EXISTS idx_project_members_user ON project_members(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_project_members_project ON project_members(project_id)")
    
    # 为现有项目添加owner记录
    conn.execute("""
        INSERT OR IGNORE INTO project_members (project_id, user_id, role, joined_at)
        SELECT project_id, owner_id, 'owner', created_at
        FROM projects
    """)
    
    conn.commit()
```

---

## 10. 实施路线图

### Phase 1: 数据模型扩展（2天）

**Gateway层**
- [ ] 添加 `project_members` 表到 `projects_index.db`
- [ ] 编写Gateway数据库迁移脚本
- [ ] 测试迁移脚本

**Pod层**
- [ ] 扩展 `schema.sql`：为现有表添加 `user_id` 列
- [ ] 添加 `user_configs` 表
- [ ] 添加 `shared_artifacts` 表
- [ ] 编写Pod数据库迁移脚本
- [ ] 测试迁移脚本

**共享库**
- [ ] 创建 `atoms_common/crypto.py`（加密工具）
- [ ] 创建 `atoms_common/models.py`（新增数据模型）

### Phase 2: Gateway层成员管理（2天）

- [ ] 扩展 `ProjectIndex` 类：
  - [ ] `add_member()`
  - [ ] `remove_member()`
  - [ ] `get_member()`
  - [ ] `list_members()`
  - [ ] `update_member_role()`
- [ ] 新增依赖注入：`verify_project_member()`
- [ ] 新增API：
  - [ ] `GET /api/projects/{id}/members`
  - [ ] `POST /api/projects/{id}/members`
  - [ ] `DELETE /api/projects/{id}/members/{user_id}`
  - [ ] `PUT /api/projects/{id}/members/{user_id}/role`
  - [ ] `GET /api/my/projects`（包括joined项目）
- [ ] 编写单元测试

### Phase 3: Pod层用户配置（3天）

**数据层**
- [ ] 创建 `UserConfigStore` 类：
  - [ ] `get_config()`
  - [ ] `update_config()`
  - [ ] `create_default_config()`
- [ ] 集成 `ConfigEncryption`
- [ ] 修改 `DbStore`：所有查询添加 `user_id` 过滤

**服务层**
- [ ] 创建 `LLMConfigResolver` 类
- [ ] 实现配置继承逻辑（Run > User > Project > Global）
- [ ] 修改 `create_run()` 自动关联 `user_id`

**API层**
- [ ] 新增API：
  - [ ] `GET /api/projects/{id}/my/config`
  - [ ] `PUT /api/projects/{id}/my/config`
  - [ ] `DELETE /api/projects/{id}/my/config/api-key`
- [ ] 修改API：
  - [ ] `GET /api/projects/{id}/my/runs`（只返回当前用户的）
  - [ ] `GET /api/projects/{id}/runs?user_id={uid}`（查看他人的，只读）
- [ ] 编写单元测试

### Phase 4: Run隔离与协作（2天）

- [ ] 修改所有Run相关查询：添加 `user_id` 过滤
- [ ] 修改 `create_run()`：自动填充 `user_id`
- [ ] 实现Run归属验证：`verify_run_owner()`
- [ ] 实现协作查看：允许查看他人的runs（只读）
- [ ] 修改SSE事件流：带 `user_id` 标识
- [ ] 编写集成测试

### Phase 5: 共享产物（可选，1天）

- [ ] 创建 `SharedArtifactStore` 类
- [ ] 新增API：
  - [ ] `POST /api/projects/{id}/artifacts`
  - [ ] `GET /api/projects/{id}/artifacts`
  - [ ] `GET /api/projects/{id}/artifacts/{aid}`
- [ ] 编写测试

### Phase 6: 测试与文档（2天）

**测试**
- [ ] 多用户协作端到端测试
- [ ] 权限验证测试
- [ ] 数据隔离测试
- [ ] API key加密/解密测试
- [ ] 配置继承测试

**文档**
- [ ] API文档更新
- [ ] 用户手册（如何配置LLM）
- [ ] 管理员手册（如何管理成员）
- [ ] 迁移指南（旧数据迁移）

### Phase 7: 前端适配（3天）

- [ ] 项目成员管理UI
- [ ] 用户配置UI（LLM设置）
- [ ] Run列表UI（显示创建者）
- [ ] 协作查看UI（查看他人的runs）
- [ ] API client适配

**总计：约 2-3 周**

---

## 11. 安全考虑

### 11.1 API Key安全

```python
# ✅ 最佳实践
1. 使用Fernet加密存储
2. 环境变量提供加密密钥（CONFIG_ENCRYPTION_KEY）
3. 密钥至少32字节
4. 生产环境必须配置密钥（不使用默认值）
5. 前端显示时脱敏（sk-****）

# ❌ 不要做
1. 明文存储API key
2. 在日志中输出完整key
3. 在URL参数中传递key
4. 在前端localStorage中存储明文key
```

### 11.2 权限验证

```python
# ✅ 最佳实践
1. Gateway层：验证project member身份
2. Pod层：验证run归属（user_id匹配）
3. 双重验证：Gateway + Pod
4. 使用依赖注入统一权限检查
5. 所有查询强制user_id过滤

# ❌ 不要做
1. 仅在前端做权限检查
2. 信任客户端传递的user_id
3. 跳过权限验证（即使是调试）
```

### 11.3 SQL注入防护

```python
# ✅ 参数化查询
conn.execute(
    "SELECT * FROM runs WHERE user_id = ? AND project_id = ?",
    (user_id, project_id)
)

# ❌ 字符串拼接
conn.execute(f"SELECT * FROM runs WHERE user_id = '{user_id}'")
```

---

## 12. 监控与运维

### 12.1 关键指标

```python
# 业务指标
- 项目数量
- 用户数量
- 每个项目的成员数量
- 活跃用户数
- Run创建数量（按用户统计）
- 共享产物数量

# 性能指标
- API响应时间（按endpoint）
- LLM调用延迟（按用户）
- 数据库查询时间
- 加密/解密耗时

# 安全指标
- 失败的权限验证次数
- API key解密失败次数
- 异常的user_id访问模式
```

### 12.2 日志记录

```python
# 关键事件
logger.info("member_added", project_id=project_id, user_id=user_id, role=role)
logger.info("config_updated", project_id=project_id, user_id=user_id, fields=fields)
logger.info("run_created", project_id=project_id, user_id=user_id, run_id=run_id)
logger.warning("permission_denied", project_id=project_id, user_id=user_id, resource=resource)
logger.error("config_decrypt_failed", project_id=project_id, user_id=user_id)
```

---

## 13. 未来扩展

### 13.1 短期扩展（3-6个月）

- [ ] **更多用户级别配置**：
  - 通知设置（邮件、Webhook）
  - UI偏好（主题、语言）
  - 默认工具集

- [ ] **Project级别默认配置**：
  - 项目默认LLM配置
  - 项目级别的共享API key pool

- [ ] **更细粒度的权限**：
  - 自定义角色（除owner/member/viewer外）
  - 资源级别权限（特定Run、Artifact）

### 13.2 长期扩展（6-12个月）

- [ ] **团队管理**：
  - Team概念（一组用户）
  - Team级别的配置和权限

- [ ] **实时协作**：
  - 多用户同时编辑同一个Run
  - 实时光标显示
  - 协作编辑冲突解决

- [ ] **配额管理**：
  - 用户级别的API调用配额
  - 项目级别的存储配额
  - 计费和用量统计

---

## 14. FAQ

### Q1: 现有项目如何迁移？

**A**: 运行迁移脚本，所有现有数据会自动关联到项目owner。owner可以添加其他成员。

### Q2: 用户不配置API key能否使用？

**A**: 可以。系统会回退到全局配置（Gateway的LLM_PROFILES_JSON）。

### Q3: 如何确保API key不泄露？

**A**: 
1. 数据库中加密存储
2. 前端显示时脱敏
3. 日志中不输出完整key
4. 其他用户无法访问

### Q4: 成员能否看到owner的对话历史？

**A**: 可以查看（只读），但不能修改。这是为了协作场景。

### Q5: 如何防止成员滥用共享API key？

**A**: 
1. 鼓励成员使用自己的key
2. 监控使用量
3. 设置配额限制（未来扩展）

### Q6: Workspace文件是否也隔离？

**A**: 否。Workspace是项目共享的，所有成员可见。如果需要私有文件，可以使用 `workspace/users/{user_id}/` 目录。

### Q7: 迁移后性能会受影响吗？

**A**: 影响很小。所有查询都有索引支持（`idx_runs_user` 等），性能开销可忽略。

---

## 15. 参考资料

- [project-pod-isolation_v2.md](./project-pod-isolation_v2.md) - Pod隔离架构
- [gateway-layered-design.md](./gateway-layered-design.md) - Gateway分层设计
- [cryptography库文档](https://cryptography.io/) - Fernet加密
- [SQLite外键约束](https://www.sqlite.org/foreignkeys.html)

---

**文档结束**
