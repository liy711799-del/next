#!/usr/bin/env bash
# prepare-backend.sh  — 构建桌面包所需的自包含 Python 运行时（Mac ARM64）
# 用法:  bash desktop/build/prepare-backend.sh
# 输出:  desktop/resources/venv/      自包含、可重定位的 Python + 全部依赖
#        desktop/resources/backend/   后端字节码（仅 .pyc）
#        desktop/resources/frontend/  前端构建产物
#
# 依赖: curl, uv (pip install uv)
#
# 设计要点：
#   python-build-standalone 本身就是一个完整、可重定位的 Python（内部只有相对
#   符号链接，不引用外部路径）。我们把依赖直接装进它的 site-packages，整包作为
#   "venv" 交付。不再单独 `uv venv`（其 python 是指向外部的绝对符号链接，换机即崩；
#   且 `uv sync` 会误装到仓库 .venv 而非目标 venv —— 这是上一版空依赖的根因）。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RESOURCES_DIR="$SCRIPT_DIR/../resources"
VENV_DIR="$RESOURCES_DIR/venv"

# ── 1. 下载 python-build-standalone (macOS arm64) ────────────────────────────
PYTHON_VERSION="3.11.9"
PBS_TAG="20240814"
PBS_FILENAME="cpython-${PYTHON_VERSION}+${PBS_TAG}-aarch64-apple-darwin-install_only.tar.gz"
PBS_URL="https://github.com/indygreg/python-build-standalone/releases/download/${PBS_TAG}/${PBS_FILENAME}"
PBS_CACHE="$SCRIPT_DIR/../.cache/${PBS_FILENAME}"

mkdir -p "$(dirname "$PBS_CACHE")"
if [[ ! -f "$PBS_CACHE" ]]; then
  echo ">>> Downloading standalone Python..."
  curl -fsSL -o "$PBS_CACHE" "$PBS_URL"
fi

# ── 2. 解压成 resources/venv（整包即运行时）──────────────────────────────────
echo ">>> Extracting standalone Python → $VENV_DIR ..."
rm -rf "$VENV_DIR"
mkdir -p "$VENV_DIR"
# 归档内顶层是 python/，--strip-components=1 去掉它
tar -xzf "$PBS_CACHE" -C "$VENV_DIR" --strip-components=1

PYTHON_BIN="$VENV_DIR/bin/python3"
# 确保 bin/python 存在（Electron main.ts 以 bin/python 启动）
if [[ ! -e "$VENV_DIR/bin/python" ]]; then
  ln -s python3 "$VENV_DIR/bin/python"
fi

# ── 3. 安装后端依赖到该运行时的 site-packages ────────────────────────────────
echo ">>> Installing backend dependencies into bundled runtime..."
# -r pyproject.toml: uv 读取 [project.dependencies] 安装；--python 指定目标解释器，
# 直接装进 python-standalone 自己的 site-packages（无 venv 间接层）。
uv pip install --python "$PYTHON_BIN" -r "$REPO_ROOT/pyproject.toml"

# 校验关键依赖确实装上了（防止再次出现空依赖静默通过）
echo ">>> Verifying critical imports..."
"$PYTHON_BIN" -c "import uvicorn, fastapi, pydantic, matplotlib, pandas, markitdown; print('  deps OK')"

# ── 4. 拷贝后端源码到 resources ──────────────────────────────────────────────
echo ">>> Copying backend to resources..."
DEST_BACKEND="$RESOURCES_DIR/backend"
rm -rf "$DEST_BACKEND"
rsync -a --exclude="__pycache__" --exclude="*.pyc" --exclude=".venv" \
  --exclude="data" --exclude=".runs" \
  --exclude="/tests" --exclude="/Dockerfile" --exclude="/scripts" \
  "$REPO_ROOT/backend/" "$DEST_BACKEND/"
# 注意：上面三个排除用前导 "/" 锚定到 backend 根，仅排除顶层 backend/{tests,scripts,Dockerfile}。
# 绝不能写成 "scripts"（无锚定），否则会连 atoms_template/skills/*/scripts/ 里的
# skill 脚本一起排除掉 —— 那是 agent 运行时要 `python xxx.py` 调用的关键文件。

# ── 5. 编译 Python 源码为字节码，删除 .py（保护业务逻辑）────────────────────
echo ">>> Compiling Python source to bytecode..."
# -b: 把 .pyc 放在与 .py 相同目录（而非 __pycache__），Python 可直接 import。
# ⚠️ 关键：workspace/atoms_template 是“项目种子”，含 hooks/session_start.py 与
# 各 skill 的可运行脚本（agent 会 `python xxx.py` 调用、hooks 需 .py 触发）。
# 这些必须保持 .py 原样，绝不能编译删除，否则桌面版 Skills/Hooks 全失效。
TEMPLATE_REL="workspace/atoms_template"
"$PYTHON_BIN" -m compileall -b -q -x "$TEMPLATE_REL" "$DEST_BACKEND/app"
# 删除 .py，但排除模板目录
find "$DEST_BACKEND/app" -name "*.py" -not -path "*/atoms_template/*" -delete
# 清掉 compileall 可能在模板里留下的 .pyc（-x 已排除，这里兜底）
find "$DEST_BACKEND/app/$TEMPLATE_REL" -name "*.pyc" -delete 2>/dev/null || true

# run.py 是入口：编译后重命名覆盖原文件
"$PYTHON_BIN" -m compileall -b -q "$DEST_BACKEND/run.py"
mv "$DEST_BACKEND/run.pyc" "$DEST_BACKEND/run.py"

# 回归断言：模板里的 .py 必须存活（hooks/skills 脚本）
_src_tpl_py=$(find "$REPO_ROOT/backend/app/$TEMPLATE_REL" -name "*.py" | wc -l | tr -d ' ')
_dst_tpl_py=$(find "$DEST_BACKEND/app/$TEMPLATE_REL" -name "*.py" | wc -l | tr -d ' ')
if [[ "$_src_tpl_py" != "$_dst_tpl_py" ]]; then
  echo "❌  模板 .py 数量不一致（源 $_src_tpl_py / 打包 $_dst_tpl_py）—— hooks/skills 脚本被误删"; exit 1
fi
echo ">>> Python source protected (only .pyc shipped); template scripts preserved ($_dst_tpl_py .py)"

# ── 6. 构建前端 ───────────────────────────────────────────────────────────────
echo ">>> Building frontend..."
cd "$REPO_ROOT/frontend"
npm ci
npm run build

rm -rf "$RESOURCES_DIR/frontend"
mkdir -p "$RESOURCES_DIR/frontend"
cp -r dist/. "$RESOURCES_DIR/frontend/"

# ── 7. 自检：模拟 Electron 启动后端，确认 /health 与 SPA 兜底就绪 ─────────────
echo ">>> Smoke-testing packaged backend..."
SMOKE_PORT=8019
SMOKE_DATA="$(mktemp -d)"
APP_ENV=dev ATOMS_BACKEND_RELOAD=0 PORT="$SMOKE_PORT" \
  ATOMS_DATA_ROOT="$SMOKE_DATA" \
  ATOMS_FRONTEND_DIST="$RESOURCES_DIR/frontend" \
  ATOMS_VENV_DIR="$VENV_DIR" \
  "$PYTHON_BIN" "$DEST_BACKEND/run.py" >/tmp/atoms-smoke.log 2>&1 &
SMOKE_PID=$!
# 轮询 /health
ok=0
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$SMOKE_PORT/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
# 验证根路径返回 HTML（SPA），而非 {"detail":"Not Found"}
root_ok=0
if [[ "$ok" == "1" ]]; then
  if curl -fsS "http://127.0.0.1:$SMOKE_PORT/" 2>/dev/null | grep -qi "<!doctype html\|<html"; then
    root_ok=1
  fi
fi
kill "$SMOKE_PID" 2>/dev/null || true
rm -rf "$SMOKE_DATA"
if [[ "$ok" != "1" ]]; then
  echo "❌  backend failed to start — see /tmp/atoms-smoke.log"; tail -20 /tmp/atoms-smoke.log; exit 1
fi
if [[ "$root_ok" != "1" ]]; then
  echo "❌  / did not return frontend HTML (SPA 兜底未生效) — see /tmp/atoms-smoke.log"; tail -20 /tmp/atoms-smoke.log; exit 1
fi
echo "  smoke test passed (/health 200, / serves SPA)"

echo ""
echo "✅  prepare-backend done."
echo "   runtime  → $VENV_DIR  (self-contained python + deps)"
echo "   backend  → $DEST_BACKEND  (pyc only)"
echo "   frontend → $RESOURCES_DIR/frontend"
