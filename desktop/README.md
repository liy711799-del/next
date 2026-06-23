# ATOMS 桌面版打包指南

把 ATOMS 打包成 macOS 一键安装的 `.dmg`：双击安装 → 自动进入 → 填 API Key 即用。
内置完整 Python 运行时（含科学栈）+ 前端 + 后端字节码，用户无需安装任何依赖。

---

## 前提条件（仅打包者需要）

| 工具 | 版本 | 安装 |
|------|------|------|
| Node.js | 18+ | https://nodejs.org |
| uv | 最新 | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| curl | 系统自带 | — |

> **目标平台：Mac ARM64（Apple Silicon）**。Windows x64 见文末。

---

## 打包：三步出包

### ① 准备资源

```bash
# 仓库根目录执行
bash desktop/build/prepare-backend.sh
```

脚本依次完成（全程自动，含自检）：

1. 下载 python-build-standalone（macOS arm64，约 30MB，缓存于 `desktop/.cache/`）
2. 解压为 `desktop/resources/venv/` —— **一个自包含、可重定位的完整 Python**
3. 用 `uv pip install` 把后端依赖直接装进该 Python 的 site-packages（约 500MB）
4. **校验关键依赖**已装上（uvicorn / fastapi / matplotlib / pandas / markitdown）
5. 拷贝后端 → 编译为字节码 `.pyc` 并删除 `.py`（保护业务逻辑）→ `resources/backend/`
6. 构建前端 → `resources/frontend/`
7. **冒烟测试**：模拟 Electron 启动后端，断言 `/health` 返回 200 且 `/` 返回前端 HTML

> 任何一步失败脚本会**立即报错退出**（含依赖校验和冒烟测试），不会产出半成品。
> 首次运行约 10–20 分钟（pip 装科学栈最慢）；后续重跑复用下载缓存。

### ② 安装 Electron 依赖

```bash
cd desktop
npm install
```

### ③ 出包

```bash
npm run dist:mac      # → desktop/dist-electron/ATOMS-0.1.0-arm64.dmg（约 300MB）
```

**分发只需 `.dmg` 这一个文件**，其余产物（`.blockmap`、`builder-*.yml`、`mac-arm64/`）是构建副产物，可忽略。

---

## 重新打包 / 清理

资源更新后想干净重打：

```bash
rm -rf desktop/resources desktop/dist desktop/dist-electron   # 保留 desktop/.cache 省去重新下载
bash desktop/build/prepare-backend.sh
cd desktop && npm run dist:mac
```

---

## 本地开发调试（不出 dmg，直接跑 Electron）

```bash
bash desktop/build/prepare-backend.sh   # 需要 resources/ 存在
cd desktop && npm run dev
```

---

## 目录结构

```
desktop/
├── src/
│   ├── main.ts               # Electron 主进程：拉起后端、轮询 /health、开窗
│   └── preload.ts            # 渲染进程安全桥
├── build/
│   └── prepare-backend.sh    # 资源准备脚本（出包前必跑）
├── build-assets/
│   ├── logo.png              # 原始图标
│   └── icon.icns             # macOS 图标（由 logo.png 生成）
├── resources/                # 构建产物（gitignore）
│   ├── venv/                 # 自包含 Python + 全部依赖（约 500MB）
│   ├── backend/              # 后端字节码（仅 .pyc，无源码）
│   └── frontend/             # 前端 dist
├── .cache/                   # python-standalone 下载缓存（gitignore）
├── dist-electron/            # 打包输出（gitignore）
├── package.json              # electron-builder 配置 + extraResources
└── tsconfig.json
```

---

## 运行时：Electron → 后端注入的环境变量

`src/main.ts` 启动后端子进程时注入：

| 变量 | 值 | 作用 |
|------|----|----|
| `PORT` | `8001` | 后端端口 |
| `APP_ENV` | `dev` | 单用户模式，跳过 Gateway/Docker，自动登录 |
| `ATOMS_BACKEND_RELOAD` | `0` | 关闭热重载 |
| `ATOMS_DATA_ROOT` | `~/Library/Application Support/ATOMS` | 用户数据（.env、数据库、项目） |
| `ATOMS_FRONTEND_DIST` | `<app>/Resources/frontend` | 后端同源托管前端（SPA 兜底） |
| `ATOMS_VENV_DIR` | `<app>/Resources/venv` | 内置 Python，供 agent 的 Bash 工具调用 |

---

## 终端用户：首次使用

1. 双击 `ATOMS-x.x.x-arm64.dmg`，将 ATOMS 拖入 Applications
2. 首次打开若提示"无法验证开发者" → **右键 ATOMS → 打开**，或 **系统设置 → 隐私与安全性 → 仍要打开**
   （应用已做 ad-hoc 签名，此手动放行流程可正常工作；详见下方「代码签名」）
3. 启动后**自动登录**，直接进入主界面（无需账号密码）
4. 右上角模型选择器 → **管理模型** → 添加一个对话模型（Base URL / 模型 / API Key）
5. 同一弹窗底部「工具密钥（DashScope）」填一个 DashScope SK → 启用联网搜索 / 生图 / 识图
6. 保存后即可使用（未配置模型时主界面顶部会有引导提示）

配置存于本机，不随安装包分发：

| 系统 | 路径 |
|------|------|
| macOS | `~/Library/Application Support/ATOMS/.env` |
| Windows | `%APPDATA%\ATOMS\.env` |

---

## 常见问题

**Q：打开只显示 `{"detail": "Not Found"}`**
后端起来了但前端没托管，或后端依赖缺失导致 FastAPI 未拉起。
正常情况下 `prepare-backend.sh` 的冒烟测试会拦截此类问题。若仍出现，按「重新打包 / 清理」完整重打一次。

**Q：启动后白屏 / 一直转圈**
后端可能未起来。打开 Console.app，过滤 `ATOMS` 看 backend 日志。
也可手动复现：
```bash
cd "/Applications/ATOMS.app/Contents/Resources"
APP_ENV=dev PORT=8099 ATOMS_DATA_ROOT=/tmp/atoms-dbg \
  ATOMS_FRONTEND_DIST="$PWD/frontend" ATOMS_VENV_DIR="$PWD/venv" \
  ./venv/bin/python backend/run.py
# 另开终端：curl http://127.0.0.1:8099/health
```

**Q：`python not found` / `ModuleNotFoundError`**
`resources/venv` 不完整或依赖没装进去。重跑 `prepare-backend.sh`（它会校验关键 import）。

**Q：配置模型后不生效**
`.env` 写入后需重启 App（后端子进程重新读环境变量）。完全退出再打开 ATOMS。

**Q：agent 跑 Python 脚本（matplotlib 等）报错**
验证内置 Python 科学栈：
```bash
desktop/resources/venv/bin/python -c "import matplotlib; matplotlib.use('Agg'); print('ok')"
```

**Q：换台机器打开提示"已损坏，无法打开"**
极少数情况下，从网络下载的 dmg 会被 macOS 加上隔离属性，叠加未公证导致此报错。
让用户在终端执行（一次即可）：
```bash
xattr -dr com.apple.quarantine /Applications/ATOMS.app
```
然后正常打开。或走「右键 → 打开」/「系统设置 → 隐私与安全性 → 仍要打开」。

---

## Windows x64（待做，计划阶段 2）

- `runtime.py` 的 Bash 工具去 pty，改用管道读取
- 内置 Git for Windows（PortableGit）提供 bash/git/coreutils
- python-build-standalone win x64（依赖装进 `Scripts/` 而非 `bin/`）
- electron-builder `--win --x64` 出 NSIS `.exe`

---

## 代码签名

### 当前：ad-hoc 签名（已内置，免证书）

`build/afterPack.js` 钩子在打包时自动做两件事：
1. `xattr -cr` 清除包内扩展属性（否则 codesign 报 "detritus not allowed"）
2. `codesign --force --deep --sign -` 对整个 .app（含内置 Python）做 ad-hoc 签名

ad-hoc 签名免费、无需 Apple 账号，作用是：
- 满足 Apple Silicon "可执行文件必须签名" 的要求，让内置 Python 能正常运行
- 避免未签名应用在部分机器上直接报 "已损坏"
- 让用户能通过 **右键打开** / **系统设置 → 隐私与安全性 → 仍要打开** 手动放行

> ⚠️ ad-hoc ≠ Apple 公证。对外大规模分发时首次打开仍有一次安全提示，需用户手动批准。

### 正式分发（对外）

- **macOS**：Apple Developer 账号（$99/年），把 afterPack 的 `-s -` 换成 Developer ID
  身份，并做 notarize（公证）+ staple，用户双击即开、无任何提示
- **Windows**：代码签名证书（EV/OV），配 `win.certificateFile`
