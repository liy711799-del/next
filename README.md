# ATOMS

> 下一代 AI Native 工业全要素建模系统

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![Node.js](https://img.shields.io/badge/Node.js-18+-green.svg)](https://nodejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104+-teal.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.2-blue.svg)](https://react.dev/)

ATOMS (All-element Tool Orchestration Modeling System) 是一个全要素 AI 原生的工业智能平台，通过将全要素建模理论与稳定可靠的智能体范式结合，实现从原始工业数据到生产级全要素资产的可审计、可恢复、可沉淀生成。

NEXT 的产品定位不是“工具最多、自动化最重”的 Agent 框架，而是一个**小内核、强状态、重证据、会收敛**的任务执行助手：让模型负责智能判断，让系统负责事实边界。Plan 管任务状态，工具提供物理证据，审批守住行动边界，`atoms/` 文档层承载长期知识，Workflow 承接确定性批处理。

## ✨ 核心特性

- 🤖 **Mission Owner Agent**：基于 Single Loop 范式执行任务，先维护计划，再基于证据行动
- 📚 **文档即代码**：业务逻辑以 Markdown SOP、知识与记忆存在，核心代码保持轻量
- 🔧 **小而稳的原子工具体系**：工具只做确定性状态转移，不承载业务推断
- 🦾 **完整感知-行动套件**：读写文件、文档解析（PDF/Word/Excel/PPT → Markdown）、联网检索（带可溯源 sources）、文生图与图像理解；相互独立的操作自动并行执行
- 🧠 **外化状态与上下文工程**：Plan、turns/parts、Compact Summary、`atoms/` 外脑共同维持连续性
- 🎯 **Skills 体系**：将建模方法论转化为可按需加载、可审计、可迭代的 SOP
- 🔒 **审批与安全边界**：写入、命令与重规划默认可审计，拒绝就是事实
- 📊 **全要素资产化**：将建模产物沉淀为可版本化、可追溯、可交付的生产级资产

## 🚀 快速开始

> **💡 新手提示**：如果你是第一次使用 Python 或 Node.js，建议先完成"环境安装指南"中的所有步骤，然后再进行项目安装。

### 前置要求

- **Python 3.10+**
- **Node.js 18+** 和 npm
- **uv** (Python 包管理器)
- **make** (可选，Windows 用户可使用替代方案)

### 环境安装指南

#### 1. 安装 Python 3.10+

**macOS:**
```bash
# 使用 Homebrew（推荐）
brew install python@3.11

# 或从官网下载安装包
# https://www.python.org/downloads/
```

**Windows:**
1. 访问 [Python 官网](https://www.python.org/downloads/)
2. 下载 Python 3.10 或更高版本
3. 运行安装程序，**务必勾选 "Add Python to PATH"**
4. 验证安装：
```powershell
python --version
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip
```

**验证 Python 安装：**
```bash
python --version  # 或 python3 --version
# 应显示 Python 3.10.x 或更高版本
```

#### 2. 安装 Node.js 和 npm

**macOS:**
```bash
# 使用 Homebrew（推荐）
brew install node

# 或从官网下载安装包
# https://nodejs.org/
```

**Windows:**
1. 访问 [Node.js 官网](https://nodejs.org/)
2. 下载 LTS 版本（推荐 18.x 或更高）
3. 运行安装程序，按默认选项安装

**Linux (Ubuntu/Debian):**
```bash
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs
```

**验证 Node.js 安装：**
```bash
node --version  # 应显示 v18.x.x 或更高
npm --version   # 应显示 9.x.x 或更高
```

#### 3. 安装 uv (Python 包管理器)

**macOS 和 Linux:**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

安装完成后，重启终端或运行：
```bash
source ~/.bashrc  # 或 source ~/.zshrc
```

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**使用 pip 安装（备选方案）：**
```bash
pip install uv
# 或
pipx install uv
```

**验证 uv 安装：**
```bash
uv --version
# 应显示 uv 版本号
```

#### 4. 安装 make (可选)

**macOS:** 通常已预装，或通过 Xcode Command Line Tools 安装：
```bash
xcode-select --install
```

**Windows:** 
- 使用 [Git for Windows](https://git-scm.com/download/win)（包含 make）
- 或使用 [Chocolatey](https://chocolatey.org/)：`choco install make`
- 或直接使用替代命令（见下方"Windows 用户说明"）

**Linux:**
```bash
sudo apt install build-essential  # Ubuntu/Debian
```

### 验证所有工具已安装

运行以下命令确认所有工具都已正确安装：

```bash
python --version  # 或 python3 --version
node --version
npm --version
uv --version
make --version    # 如果已安装 make
```

### 安装步骤

1. **克隆仓库**

```bash
git clone <repository-url>
cd Atoms-next
```

2. **安装依赖**

**macOS/Linux 用户：**
```bash
# 安装所有依赖（后端 + 前端）
make install

# 或分别安装
make install-backend  # 安装 Python 依赖
make install-frontend # 安装前端依赖
```

**Windows 用户（如果没有 make）：**
```powershell
# 安装后端依赖
uv sync --no-install-project

# 安装前端依赖
cd frontend
npm install
cd ..
```

3. **配置环境变量**

```bash
cp .env.example .env
# 编辑 .env，至少配置 LLM profile 的 api_key（如 LLM_PROFILES_JSON）
```

4. **启动应用**

**路径 A：开发者模式（推荐，0 Docker，热重载）**

```bash
make dev
```

打开 `http://localhost:5173`，**任意用户名密码即可登录**，直接进入主界面。

**路径 B：全栈 / 生产测试（Gateway + Docker）**

```bash
make setup
python backend/scripts/create_admin_user.py --username admin --password "your_password"
make up
make frontend-dev   # 另开终端
```

打开 `http://localhost:5173`，使用 `admin` 账号登录。

5. **访问应用**

浏览器访问：`http://localhost:5173`

## 🔐 登录说明

- **开发模式（make dev）**：任意用户名密码即可登录，无需创建用户。
- **生产模式（make up）**：需先创建管理员，再登录：

```bash
python backend/scripts/create_admin_user.py --username admin --password "your_password"
```

打开 `http://localhost:5173/login` 登录后，访问 `/admin/users` 创建普通用户。

### 3. SSE 注意事项

SSE 使用 `EventSource`，无法携带 Header，因此后端流接口需要 `token` query：  
`/api/projects/{project_id}/runs/{run_id}/stream?since_seq=0&token=...`

### 4. LLM Key 说明

当前 LLM Profiles 为**全局配置**（`.env` 中 `LLM_PROFILES_JSON` + `LLM_DEFAULT_PROFILE_ID`），所有用户共享。系统不会区分 cloud/local，而是按 profile 配置原样请求模型并返回真实错误。

## 📁 项目结构

```
Atoms-next/
├── backend/              # FastAPI 后端
│   ├── app/             # 应用主代码
│   │   ├── main.py      # FastAPI 应用入口
│   │   ├── agentbase/   # 智能体核心
│   │   └── workspace/   # 工作空间与 Skills
│   └── run.py           # 开发服务器入口
├── frontend/            # React + TypeScript 前端
│   ├── src/
│   │   ├── components/  # React 组件
│   │   ├── pages/       # 页面组件
│   │   └── api/         # API 客户端
│   └── package.json
├── docs/                # 项目文档
│   ├── atoms_core/      # 核心架构文档
│   ├── next_gen_concept/# 下一代概念设计
│   └── 全要素框架/      # 全要素理论文档
├── Makefile             # 便捷命令
├── pyproject.toml       # Python 项目配置
└── .env.example         # 环境变量模板
```

## 🛠️ 开发

### 可用命令

```bash
# 安装依赖
make install              # 安装后端依赖（uv sync）

# 开发模式（本地直连，端口 8001；热重载默认关闭，见 ATOMS_BACKEND_RELOAD）
make dev                  # 启动 Backend（:8001）
cd frontend && npm run dev   # 另开终端：前端 Vite 开发服务器（:5173，代理到 :8001）

# 生产模式（Gateway + Docker）
make setup                # 构建后端镜像 + 创建网络
make up                   # 启动 Gateway（:8080）
make frontend-dev         # 前端（代理到 :8080）
```

### 后端开发

- 后端使用 FastAPI
- 运行入口：`backend/run.py`
- API 文档：启动后访问 `http://localhost:8001/docs`

### 前端开发

- 前端使用 React + TypeScript + Vite
- 支持热模块替换（HMR）
- 运行入口：`frontend/src/main.tsx`

### 测试

```bash
# 前端测试
cd frontend && npm test

# 后端测试（如有）
# 多用户鉴权与隔离测试已加入：
pytest backend/tests/test_auth_isolation.py
```

## 📖 文档

详细文档位于 `docs/` 目录：

- **架构文档**：`docs/research/atoms_core/` - 核心架构与设计
- **概念设计**：`docs/research/next_gen_concept/` - 下一代系统概念
- **理论文档**：`docs/research/全要素框架/` - 全要素建模理论

推荐阅读顺序：

1. [架构总览与演进路线](./docs/research/atoms_core/00-架构总览与演进路线.md)
2. [NEXT 小而美 Agent 设计哲学](./docs/research/next_gen_concept/10-NEXT小而美Agent设计哲学.md)
3. [核心抽象与统一口径](./docs/research/next_gen_concept/01-核心抽象与统一口径.md)
4. [智能体运行范式](./docs/research/next_gen_concept/02-智能体运行范式（Single%20Loop）.md)

## 🎯 设计原则

ATOMS NEXT 的设计严格遵循以下原则：

- **让模型负责智能判断，让系统负责事实边界**：系统提供任务状态、物理证据、行动边界、上下文连续性与最小行动集。
- **小内核，强外脑**：Kernel 只负责上下文、计划、工具、证据、权限与压缩；业务能力沉淀到 Markdown、Skills、Memory 与 Workflow。
- **Plan 是导航系统**：Plan 用于防漂移与可接力，不是流程仪式；每步完成必须有证据支撑。
- **工具是状态转移算子**：工具只做确定性动作，不把行业知识和业务推断硬编码到 runtime。
- **稳定可靠优先于炫技自治**：遇到审批、风险、歧义时停下；不越权、不编造、不假装完成。

## 🔧 技术栈

### 后端
- **FastAPI** - 现代 Python Web 框架
- **uvicorn** - ASGI 服务器
- **Pydantic** - 数据验证
- **uv** - Python 包管理

### 前端
- **React 18** - UI 框架
- **TypeScript** - 类型安全
- **Vite** - 构建工具
- **Tailwind CSS** - 样式框架
- **React Router** - 路由管理

## 🤝 贡献

欢迎贡献！请遵循以下步骤：

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📝 许可证

[待补充]

## 📧 联系方式

[待补充]

---

**注意**：本项目处于活跃开发阶段，API 和配置可能会发生变化。建议查看 `docs/` 目录获取最新文档。
