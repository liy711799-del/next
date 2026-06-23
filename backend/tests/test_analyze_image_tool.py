"""
TDD - AnalyzeImage tool schema tests.

Run: pytest backend/tests/test_analyze_image_tool.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.registry import assert_system_tools_have_parallel_metadata, system_tools  # noqa: E402


def _analyze_image_schema() -> dict:
    return next(t for t in system_tools() if t["function"]["name"] == "AnalyzeImage")


class TestAnalyzeImageSchema:
    def test_register_in_system_tools(self):
        names = {t["function"]["name"] for t in system_tools()}
        assert "AnalyzeImage" in names
        assert_system_tools_have_parallel_metadata()

    def test_required_fields(self):
        params = _analyze_image_schema()["function"]["parameters"]
        assert params["required"] == ["path", "prompt"]

    def test_description_covers_lab_diagrams_and_anti_vague_prompt(self):
        desc = _analyze_image_schema()["function"]["description"]
        assert "lab/diagrams" in desc
        assert "describe this image" in desc
        assert "matplotlib" in desc

    def test_prompt_param_required_and_chart_qa(self):
        prompt_desc = _analyze_image_schema()["function"]["parameters"]["properties"]["prompt"]["description"]
        assert prompt_desc.startswith("Required")
        assert "Chart QA" in prompt_desc
        assert "CJK" in prompt_desc

    def test_parallel_safe(self):
        assert _analyze_image_schema()["function"]["x_parallel_safe"] is True
