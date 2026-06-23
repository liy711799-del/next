"""
TDD - GenerateImage 工具测试（万相 2.7）

运行：
  PYTHONPATH=backend uv run python -m pytest backend/tests/test_generate_image_tool.py -v
"""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agentbase.tools.image_generation import _validate_diagram_output_path  # noqa: E402
from app.agentbase.tools.registry import system_tools  # noqa: E402
from app.agentbase.tools.runtime import ToolCall, ToolError, tool_runtime  # noqa: E402
from app.settings import settings  # noqa: E402

_MIN_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _wan_response(urls: list[str]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.code = None
    resp.message = ""
    resp.request_id = "req-test"
    resp.output = {
        "choices": [
            {
                "message": {
                    "content": [{"image": u, "type": "image"} for u in urls],
                }
            }
        ]
    }
    resp.usage = {"size": "1280*720", "image_count": len(urls)}
    return resp


def _make_patches(tmp_path: Path):
    return [
        patch("app.agentbase.tools.runtime.db_store"),
        patch("app.agentbase.tools.runtime.workspace_root", return_value=tmp_path),
        patch("app.agentbase.tools.runtime.event_bus"),
        patch("app.agentbase.tools.runtime.emit_tool_stream"),
        patch.object(settings, "image_gen_api_key", "sk-test"),
        patch.object(settings, "image_gen_model", "wan2.7-image"),
        patch.object(settings, "image_gen_base_url", "https://dashscope.aliyuncs.com/api/v1"),
        patch.object(settings, "image_gen_default_size", "2K"),
        patch.object(settings, "image_gen_timeout_s", 300.0),
    ]


def _mock_download():
    mock_img_resp = MagicMock()
    mock_img_resp.content = _MIN_PNG
    mock_img_resp.raise_for_status = MagicMock()
    mock_client = MagicMock()
    mock_client.__enter__ = MagicMock(return_value=mock_client)
    mock_client.__exit__ = MagicMock(return_value=False)
    mock_client.get.return_value = mock_img_resp
    return patch("app.agentbase.tools.image_generation.httpx.Client", return_value=mock_client)


def _run_inner(tmp_path: Path, args: dict, *, wan_urls: list[str] | None = None, call_side_effect=None):
    patches = _make_patches(tmp_path)
    with contextlib.ExitStack() as stack:
        mock_db = stack.enter_context(patches[0])
        for p in patches[1:]:
            stack.enter_context(p)
        mock_db.get_thread_id.return_value = "thread-001"
        stack.enter_context(_mock_download())
        if call_side_effect is not None:
            stack.enter_context(
                patch(
                    "app.agentbase.tools.image_generation.ImageGeneration.call",
                    side_effect=call_side_effect,
                )
            )
        else:
            urls = wan_urls or ["https://example.com/generated.png"]
            stack.enter_context(
                patch(
                    "app.agentbase.tools.image_generation.ImageGeneration.call",
                    return_value=_wan_response(urls),
                )
            )
        return tool_runtime._execute_inner(
            project_id="proj-test",
            run_id="run-test",
            call=ToolCall(
                tool_call_id="tc-test",
                name="GenerateImage",
                arguments=args,
            ),
            assistant_message_id="msg-test",
        )


def _call_generate_image(tmp_path: Path, **kwargs) -> dict:
    args = {
        "prompt": "工业架构示意图，中文标注",
        "path": "lab/diagrams/arch_overview.png",
        **kwargs,
    }
    return _run_inner(tmp_path, args)


class TestGenerateImageSchema:
    def test_register_in_system_tools(self):
        names = {t["function"]["name"] for t in system_tools()}
        assert "GenerateImage" in names

    def test_schema_required_fields(self):
        schema = next(t for t in system_tools() if t["function"]["name"] == "GenerateImage")
        params = schema["function"]["parameters"]
        assert params["required"] == ["prompt"]
        assert "prompt_extend" not in params["properties"]
        assert "images" in params["properties"]
        assert "paths" in params["properties"]
        assert schema["function"]["x_parallel_safe"] is True

    def test_schema_size_description_no_4k_recommendation(self):
        schema = next(t for t in system_tools() if t["function"]["name"] == "GenerateImage")
        size_desc = schema["function"]["parameters"]["properties"]["size"]["description"]
        tool_desc = schema["function"]["description"]
        assert "4K（推荐）" not in size_desc
        assert "不支持 4K" in size_desc
        assert "不支持 4K" in tool_desc

    def test_schema_path_description_forbids_products_reports(self):
        schema = next(t for t in system_tools() if t["function"]["name"] == "GenerateImage")
        path_desc = schema["function"]["parameters"]["properties"]["path"]["description"]
        tool_desc = schema["function"]["description"]
        assert "lab/diagrams/" in path_desc
        assert "products/reports/" in path_desc
        assert "lab/diagrams/" in tool_desc
        assert "products/reports/" in tool_desc


class TestGenerateImageValidation:
    def test_diagram_path_error_includes_got_path(self):
        bad = "products/reports/weiqiao-alumina_pfd.png"
        with pytest.raises(ToolError) as exc:
            _validate_diagram_output_path(bad)
        msg = str(exc.value)
        assert "diagram_path_required" in msg
        assert bad in msg
        assert "lab/diagrams/" in msg

    def test_non_diagram_path_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="diagram_path_required"):
            _call_generate_image(tmp_path, path="lab/scripts/foo.png")

    def test_products_reports_path_raises_with_got(self, tmp_path: Path):
        bad = "products/reports/weiqiao-alumina_pfd.png"
        with pytest.raises(ToolError) as exc:
            _call_generate_image(tmp_path, path=bad)
        msg = str(exc.value)
        assert "diagram_path_required" in msg
        assert bad in msg

    def test_non_png_suffix_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="invalid_image_path"):
            _call_generate_image(tmp_path, path="lab/diagrams/foo.jpg")

    def test_empty_prompt_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="image_prompt_required"):
            _call_generate_image(tmp_path, prompt="")

    def test_multi_output_without_paths_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="paths_required_for_multi_output"):
            _call_generate_image(tmp_path, n=2, path="lab/diagrams/a.png")

    def test_missing_input_image_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="file_not_found"):
            _call_generate_image(
                tmp_path,
                images=["lab/diagrams/missing.png"],
                prompt="编辑图1",
            )

    def test_4k_rejected_before_api(self, tmp_path: Path):
        with patch("app.agentbase.tools.image_generation.ImageGeneration.call") as mock_call:
            with pytest.raises(ToolError, match="invalid_size"):
                _call_generate_image(tmp_path, size="4K")
            mock_call.assert_not_called()

    def test_oversized_custom_pixels_rejected(self, tmp_path: Path):
        with pytest.raises(ToolError, match="invalid_size"):
            _call_generate_image(tmp_path, size="4096*4096")

    def test_undersized_custom_pixels_rejected(self, tmp_path: Path):
        with pytest.raises(ToolError, match="invalid_size"):
            _call_generate_image(tmp_path, size="500*500")


class TestGenerateImageExecution:
    def test_2k_size_passes(self, tmp_path: Path):
        result = _call_generate_image(tmp_path, size="2K")
        assert result["ok"] is True

    def test_custom_2688_1536_passes(self, tmp_path: Path):
        captured: dict = {}

        def _capture_call(**kwargs):
            captured.update(kwargs)
            return _wan_response(["https://example.com/generated.png"])

        result = _run_inner(
            tmp_path,
            {
                "prompt": "横版信息图",
                "path": "lab/diagrams/wide.png",
                "size": "2688*1536",
            },
            call_side_effect=_capture_call,
        )
        assert result["ok"] is True
        assert captured.get("size") == "2688*1536"

    def test_mock_success_writes_png(self, tmp_path: Path):
        result = _call_generate_image(tmp_path)
        assert result["ok"] is True
        assert result["path"] == "lab/diagrams/arch_overview.png"
        assert result["image_count"] == 1
        assert result["bytes"] == len(_MIN_PNG)
        out = tmp_path / "lab" / "diagrams" / "arch_overview.png"
        assert out.exists()
        assert out.read_bytes() == _MIN_PNG

    def test_prompt_truncation(self, tmp_path: Path):
        long_prompt = "x" * 6000
        result = _call_generate_image(tmp_path, prompt=long_prompt)
        assert result["prompt_truncated"] is True
        assert len(result["prompt_used"]) == 5000

    def test_edit_with_images(self, tmp_path: Path):
        src = tmp_path / "lab" / "diagrams" / "source.png"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(_MIN_PNG)

        captured: dict = {}

        def _capture_call(**kwargs):
            captured.update(kwargs)
            return _wan_response(["https://example.com/edited.png"])

        result = _run_inner(
            tmp_path,
            {
                "prompt": "在图1上加中文标题",
                "images": ["lab/diagrams/source.png"],
                "path": "lab/diagrams/edited.png",
            },
            call_side_effect=_capture_call,
        )
        assert result["path"] == "lab/diagrams/edited.png"
        messages = captured.get("messages") or []
        content = messages[0].content if messages else []
        assert "image" in content[0]
        assert "text" in content[-1]
        assert "不要重新绘制整张图" in content[-1]["text"]
        assert "用户编辑要求：在图1上加中文标题" in content[-1]["text"]

    def test_n2_writes_two_files(self, tmp_path: Path):
        result = _run_inner(
            tmp_path,
            {
                "prompt": "两张示意图",
                "n": 2,
                "paths": ["lab/diagrams/a.png", "lab/diagrams/b.png"],
            },
            wan_urls=["https://example.com/a.png", "https://example.com/b.png"],
        )
        assert result["image_count"] == 2
        assert (tmp_path / "lab" / "diagrams" / "a.png").exists()
        assert (tmp_path / "lab" / "diagrams" / "b.png").exists()

    def test_sequential_writes_multiple(self, tmp_path: Path):
        captured: dict = {}

        def _capture_call(**kwargs):
            captured.update(kwargs)
            return _wan_response(
                [
                    "https://example.com/1.png",
                    "https://example.com/2.png",
                    "https://example.com/3.png",
                ]
            )

        result = _run_inner(
            tmp_path,
            {
                "prompt": "四季组图",
                "enable_sequential": True,
                "n": 3,
                "paths": [
                    "lab/diagrams/s1.png",
                    "lab/diagrams/s2.png",
                    "lab/diagrams/s3.png",
                ],
            },
            call_side_effect=_capture_call,
        )
        assert captured.get("enable_sequential") is True
        assert result["image_count"] == 3

    def test_image_count_mismatch_raises(self, tmp_path: Path):
        with pytest.raises(ToolError, match="image_count_mismatch"):
            _run_inner(
                tmp_path,
                {
                    "prompt": "两张",
                    "paths": ["lab/diagrams/a.png", "lab/diagrams/b.png"],
                },
                wan_urls=["https://example.com/only.png"],
            )

    def test_api_error_raises(self, tmp_path: Path):
        fail = MagicMock()
        fail.status_code = 400
        fail.code = "DataInspectionFailed"
        fail.message = "content blocked"

        with pytest.raises(ToolError, match="image_gen_failed"):
            _run_inner(
                tmp_path,
                {"prompt": "测试", "path": "lab/diagrams/test.png"},
                call_side_effect=lambda **_kw: fail,
            )
