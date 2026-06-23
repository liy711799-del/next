# 环境搭建与运行

## 基础依赖

- Python >= 3.10
- Node.js >= 18
- uv（Python 依赖管理）

## 安装

```bash
make install
```

等价命令：

```bash
uv sync --no-install-project
cd frontend && npm install
```

## 本地开发

```bash
make dev
```

等价命令：

```bash
./.venv/bin/python backend/run.py
cd frontend && npm run dev
```

## 环境变量

- 参考 `.env.example` 配置本地环境。
- 后端运行依赖 `ATOMS_DATA_ROOT` 与 LLM 配置项；具体字段见 `backend/app/settings.py`。
