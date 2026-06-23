"""Development server entry point"""
import os
from pathlib import Path
import uvicorn
from app.main import app

if __name__ == "__main__":
    # make dev 默认关闭 reload（见 Makefile ATOMS_BACKEND_RELOAD=0），避免双进程与重复 import。
    # 直接 `python run.py` 未设置时仍为 reload=True。
    _reload = os.environ.get("ATOMS_BACKEND_RELOAD", "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )

    kw: dict = {
        "host": "0.0.0.0",
        "port": int(os.environ.get("PORT", "8001")),
        "log_level": "info",
        "reload": _reload,
    }
    if _reload:
        # IMPORTANT:
        # Orchestrator/tools write run artifacts under repo_root/.runs/**.
        # If uvicorn reload watches the whole repo, these writes will trigger hot-reload,
        # causing SSE disconnect/reconnect and repeated timeline spam.
        # Restrict reload watching to backend source only.
        # Runtime data under backend/data/** must never trigger code reload.
        backend_dir = Path(__file__).resolve().parent
        app_dir = backend_dir / "app"
        kw["reload_dirs"] = [str(app_dir)]
        kw["reload_excludes"] = [
            ".runs/*",
            ".runs/**",
            "**/.runs/**",
            "data/projects/*",
            "data/projects/**",
            "**/data/projects/**",
        ]

    uvicorn.run("app.main:app", **kw)

