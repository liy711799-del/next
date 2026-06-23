#!/usr/bin/env python3
"""One-off: ask LLM to CreatePlan and print brief + validation result."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT / "backend"))

from app.agentbase.plan_brief import validate_plan_brief
from app.agentbase.tools.registry import system_tools
from app.context import prompt_modules
from app.llm.client import LLMClient
from app.settings import get_llm_profile, settings


class _NoopAudit:
    def append_llm_call(self, *_a, **_k) -> None:
        return


USER_TASK = """\
请为以下任务调用 CreatePlan（只调用 CreatePlan，不要其他工具，不要额外解释）：

任务：围绕乙二醇（EG）制造工艺开展深度调研，覆盖煤制草酸酯路线与环氧乙烷水合路线；
采用矛盾驱动框架，最终交付 `products/reports/ethylene-glycol_process_report.md`（含 PFD、图表、来源标注）。

计划标题建议：乙二醇工艺深度调研
步骤自拟 4–6 步，每步有 done_criteria。
brief 必须严格符合系统对 Markdown 计划摘要的要求。
"""


def _create_plan_tool() -> dict:
    for t in system_tools():
        if (t.get("function") or {}).get("name") == "CreatePlan":
            return t
    raise RuntimeError("CreatePlan tool not found")


def main() -> int:
    profile = get_llm_profile(settings.llm_default_profile_id)
    llm = LLMClient(profile=profile)
    tool = _create_plan_tool()

    messages = [
        {"role": "system", "content": prompt_modules.PLAN_PROTOCOL.strip()},
        {"role": "user", "content": USER_TASK},
    ]

    print(f"LLM: {profile.label} / {profile.model}\n")
    print("=" * 60)
    print("Calling CreatePlan via LLM...\n")

    resp = llm.chat(
        run_id="preview_plan_brief",
        audit=_NoopAudit(),
        messages=messages,
        tools=[tool],
        parallel_tool_calls=False,
    )

    tool_calls = resp.get("tool_calls") or []
    if not tool_calls:
        print("No tool call returned.")
        print("Content:", resp.get("content") or "")
        return 1

    tc = tool_calls[0]
    if tc.get("name") != "CreatePlan":
        print("Unexpected tool:", tc.get("name"))
        return 1

    raw_args = tc.get("arguments") or "{}"
    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
    title = args.get("title", "")
    brief = args.get("brief", "")
    steps = args.get("steps") or []

    print(f"TITLE: {title}\n")
    print("=" * 60)
    print("BRIEF:\n")
    print(brief)
    print("\n" + "=" * 60)

    err = validate_plan_brief(brief)
    if err:
        print(f"VALIDATION: FAIL — {err}")
    else:
        print("VALIDATION: PASS")

    print(f"\nSTEPS: {len(steps)}")
    for i, st in enumerate(steps, 1):
        if isinstance(st, dict):
            print(f"  {i}. {st.get('title', '')}")

    return 0 if not err else 2


if __name__ == "__main__":
    raise SystemExit(main())
