#!/usr/bin/env python3
"""
Manual smoke test for GenerateImage (Wan 2.7) against real DashScope API.

Requires IMAGE_GEN_API_KEY or DASHSCOPE_API_KEY in environment / .env.

Usage:
  PYTHONPATH=backend uv run python backend/scripts/test_wan_image_live.py
  PYTHONPATH=backend uv run python backend/scripts/test_wan_image_live.py --skip-edit
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.agentbase.tools.image_generation import execute_generate_image  # noqa: E402
from app.agentbase.tools.runtime import _image_data_url  # noqa: E402
from app.workspace.jail import resolve_path  # noqa: E402
from app.settings import settings  # noqa: E402

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-edit", action="store_true", help="Skip image edit smoke test")
    args = parser.parse_args()

    api_key = settings.image_gen_api_key or settings.dashscope_api_key
    if not api_key:
        print("FAIL: set IMAGE_GEN_API_KEY or DASHSCOPE_API_KEY")
        return 1
    if not settings.image_gen_model:
        print("FAIL: set IMAGE_GEN_MODEL")
        return 1

    print(f"model={settings.image_gen_model} base_url={settings.image_gen_base_url}")

    with tempfile.TemporaryDirectory() as tmp:
        from unittest.mock import patch

        project_id = "live-smoke"
        ws = Path(tmp)

        # 1) Text-to-image
        print("\n[1] text-to-image...")
        with patch("app.workspace.paths.workspace_root", return_value=ws):
            r1 = execute_generate_image(
                project_id=project_id,
                args={
                    "prompt": "简约工业风架构示意图，中文标注「数据层」「应用层」",
                    "path": "lab/diagrams/smoke_t2i.png",
                    "size": "1K",
                    "thinking_mode": True,
                },
                resolve_path_fn=resolve_path,
                image_data_url_fn=_image_data_url,
            )
            out1 = ws / "lab" / "diagrams" / "smoke_t2i.png"
            assert r1["ok"] and out1.exists() and out1.stat().st_size > 0
            print(f"OK: {out1} ({out1.stat().st_size} bytes)")

            if args.skip_edit:
                print("\nAll requested smoke tests passed.")
                return 0

            # 2) Edit using generated image as reference
            print("\n[2] image edit...")
            r2 = execute_generate_image(
                project_id=project_id,
                args={
                    "prompt": "在图1基础上增加蓝色标题栏，保持整体风格",
                    "images": ["lab/diagrams/smoke_t2i.png"],
                    "path": "lab/diagrams/smoke_edit.png",
                    "size": "1K",
                },
                resolve_path_fn=resolve_path,
                image_data_url_fn=_image_data_url,
            )
            out2 = ws / "lab" / "diagrams" / "smoke_edit.png"
            assert r2["ok"] and out2.exists() and out2.stat().st_size > 0
            print(f"OK: {out2} ({out2.stat().st_size} bytes)")

    print("\nAll smoke tests passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
