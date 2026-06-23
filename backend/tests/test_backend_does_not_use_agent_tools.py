"""锁定 backend 与 agent_tools 的依赖边界。"""
from __future__ import annotations

import ast
import pathlib

_BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1] / "app"

_ALLOWED_PREFIX = "agent_tools.core"
_FORBIDDEN_PREFIXES = ("agent_tools.trigger_workflow", "agent_tools.mcp")


def _scan(py_file: pathlib.Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    violations: list[str] = []
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
        elif isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        try:
            display_path = py_file.relative_to(_BACKEND_ROOT.parent)
        except ValueError:
            display_path = py_file

        for m in modules:
            for bad in _FORBIDDEN_PREFIXES:
                if m == bad or m.startswith(bad + "."):
                    violations.append(f"{display_path}:{node.lineno}: '{m}'")
            if m.startswith("agent_tools.") and not m.startswith(_ALLOWED_PREFIX + ".") and m != _ALLOWED_PREFIX:
                if not any(m == bad or m.startswith(bad + ".") for bad in _FORBIDDEN_PREFIXES):
                    violations.append(
                        f"{display_path}:{node.lineno}: '{m}' (只允许 {_ALLOWED_PREFIX}.*)"
                    )
    return violations


def test_backend_only_imports_allowed_agent_tools_subpackages() -> None:
    assert _BACKEND_ROOT.is_dir(), f"backend app/ 不存在: {_BACKEND_ROOT}"

    violations: list[str] = []
    for py in _BACKEND_ROOT.rglob("*.py"):
        violations.extend(_scan(py))

    assert not violations, (
        "backend 只允许 import agent_tools.core.*：\n  "
        + "\n  ".join(violations)
    )
