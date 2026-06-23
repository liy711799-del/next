#!/usr/bin/env python3
"""
Hook: session_start（示例）
说明：用于演示“项目级上下文文件”的存在与可被加载。
注意：当前后端运行时尚未集成 hooks 自动触发；此文件主要作为模板与未来对接占位。
"""

from __future__ import annotations

import os


def main() -> None:
    print("--- [HOOK: Session Start] 注入项目上下文（示例） ---")
    context_files = [
        "ATOMS.md",
        "atoms/skills/industrial-modeling/SKILL.md",
    ]

    for f in context_files:
        if os.path.exists(f):
            print(f"Loaded: {f}")
        else:
            print(f"Missing: {f}")
    print("--- [HOOK: Done] ---")


if __name__ == "__main__":
    main()

