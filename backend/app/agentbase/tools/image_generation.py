"""Wan 2.7 image generation via DashScope SDK (sync only)."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import dashscope
import httpx
from dashscope.aigc.image_generation import ImageGeneration
from dashscope.api_entities.dashscope_response import Message
from PIL import Image

from ...settings import settings

_DIAGRAM_PATH_PREFIX = "lab/diagrams/"
_PROMPT_MAX_CHARS = 5000
_MAX_INPUT_IMAGES = 9
_MAX_INPUT_IMAGE_BYTES = 20 * 1024 * 1024
_EDIT_PROMPT_PREFIX = (
    "请基于输入图片进行局部编辑，不要重新绘制整张图。"
    "优先保留原图的构图、主体身份、姿态、镜头、光照、背景和整体风格；"
    "只修改用户明确要求的部分。"
)
_WRITE_ALLOWED_PREFIXES = (
    "lab/",
    "products/",
    "solutions/",
    "archive/",
    "atoms/",
)


def _tool_error(message: str) -> RuntimeError:
    from .runtime import ToolError

    return ToolError(message)


def _diagram_path_hint(got: str) -> str:
    return (
        f"diagram_path_required:got={got!r}; "
        f"path/paths must be workspace-relative, start with {_DIAGRAM_PATH_PREFIX!r}, "
        "end with .png (e.g. lab/diagrams/weiqiao-alumina_pfd.png). "
        "Do not use products/reports/, report subdirs, diagrams/ without lab/, "
        "or markdown-relative paths like ../../lab/diagrams/... — "
        "reference those in the report only after saving under lab/diagrams/."
    )


def _validate_diagram_output_path(rel_path: str) -> str:
    rp = (rel_path or "").strip().lstrip("/")
    if not rp:
        raise _tool_error(
            "invalid_path:path or paths required for GenerateImage output; "
            f"use {_DIAGRAM_PATH_PREFIX}*.png"
        )
    if not rp.startswith(_DIAGRAM_PATH_PREFIX):
        raise _tool_error(_diagram_path_hint(rp))
    if not rp.lower().endswith(".png"):
        raise _tool_error(
            f"invalid_image_path:got={rp!r}; GenerateImage output must end with .png"
        )
    if rp != "ATOMS.md" and not any(rp.startswith(p) for p in _WRITE_ALLOWED_PREFIXES):
        raise _tool_error("write_path_not_allowed")
    return rp


def _image_gen_api_key() -> str | None:
    return settings.image_gen_api_key or settings.dashscope_api_key


def _truncate_prompt(prompt: str) -> tuple[str, bool]:
    if len(prompt) <= _PROMPT_MAX_CHARS:
        return prompt, False
    return prompt[:_PROMPT_MAX_CHARS], True


def _compose_prompt(*, prompt: str, has_input_images: bool) -> str:
    if not has_input_images:
        return prompt
    return f"{_EDIT_PROMPT_PREFIX}\n\n用户编辑要求：{prompt}"


def _parse_size_string(size_str: str | None) -> tuple[int | None, int | None]:
    if not size_str or not isinstance(size_str, str):
        return None, None
    m = re.match(r"^(\d+)\*(\d+)$", size_str.strip())
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


_MIN_SIDE = 768
_MIN_TOTAL_PIXELS = 768 * 768
_MAX_TOTAL_PIXELS_WAN27 = 2048 * 2048
_MAX_TOTAL_PIXELS_WAN27_PRO = 4096 * 4096
_ASPECT_MIN = 1 / 8
_ASPECT_MAX = 8


def _is_wan_pro_model(model: str) -> bool:
    return "image-pro" in (model or "").lower()


def _validate_size(size: str, *, model: str) -> str:
    """Validate size per Aliyun wan2.7-image / wan2.7-image-pro docs before API call."""
    raw = (size or "").strip()
    if not raw:
        raise _tool_error("invalid_size:empty")

    upper = raw.upper()
    if upper in ("1K", "2K"):
        return upper

    if upper == "4K":
        if _is_wan_pro_model(model):
            return "4K"
        raise _tool_error(
            "invalid_size:4K not supported for wan2.7-image; use 1K, 2K, or custom up to 2048*2048"
        )

    w, h = _parse_size_string(raw)
    if w is None or h is None:
        raise _tool_error(
            f"invalid_size:{raw!r}; use 1K, 2K, or width*height (e.g. 2688*1536)"
        )

    max_total = _MAX_TOTAL_PIXELS_WAN27_PRO if _is_wan_pro_model(model) else _MAX_TOTAL_PIXELS_WAN27
    model_label = model or "wan2.7-image"
    total = w * h
    if w < _MIN_SIDE or h < _MIN_SIDE:
        raise _tool_error(
            f"invalid_size:{w}*{h} out of range for {model_label}; "
            f"each side must be at least {_MIN_SIDE}"
        )
    if total < _MIN_TOTAL_PIXELS or total > max_total:
        raise _tool_error(
            f"invalid_size:{w}*{h} out of range for {model_label}; "
            f"total pixels must be between {_MIN_TOTAL_PIXELS} and {max_total}"
        )

    ratio = w / h
    if ratio < _ASPECT_MIN or ratio > _ASPECT_MAX:
        raise _tool_error(
            f"invalid_size:{w}*{h} aspect ratio must be between 1:8 and 8:1"
        )

    return raw


def resolve_output_paths(args: dict[str, Any]) -> list[str]:
    n = int(args.get("n") or 1)
    enable_sequential = bool(args.get("enable_sequential", False))
    multi_output = n > 1 or enable_sequential

    raw_paths = args.get("paths")
    if isinstance(raw_paths, list) and raw_paths:
        paths = [_validate_diagram_output_path(str(p)) for p in raw_paths if str(p).strip()]
        if not paths:
            raise _tool_error("invalid_paths")
        return paths

    if multi_output:
        raise _tool_error("paths_required_for_multi_output")

    single = str(args.get("path") or "").strip()
    if not single:
        raise _tool_error(
            "invalid_path:path required for single-image output; "
            f"use {_DIAGRAM_PATH_PREFIX}*.png (n>1 or enable_sequential needs paths[])"
        )
    return [_validate_diagram_output_path(single)]


def build_wan_content(
    *,
    prompt: str,
    image_paths: list[str],
    project_id: str,
    resolve_path_fn: Callable[..., Path],
    image_data_url_fn: Callable[..., tuple[str, str]],
) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = []
    for rel in image_paths:
        p = resolve_path_fn(project_id=project_id, input_path=rel)
        if not p.exists() or not p.is_file():
            raise _tool_error("file_not_found")
        if p.stat().st_size > _MAX_INPUT_IMAGE_BYTES:
            raise _tool_error("image_too_large")
        data_url, _mime = image_data_url_fn(p)
        content.append({"image": data_url})
    content.append({"text": prompt})
    return content


def _extract_image_urls(response: Any) -> list[str]:
    urls: list[str] = []
    try:
        output = response.output if hasattr(response, "output") else response.get("output")
        choices = output.get("choices") if isinstance(output, dict) else getattr(output, "choices", None)
        if not choices:
            return urls
        message = choices[0].get("message") if isinstance(choices[0], dict) else choices[0]["message"]
        items = message.get("content") if isinstance(message, dict) else message["content"]
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "image" or "image" in item:
                url = item.get("image")
                if url:
                    urls.append(str(url))
    except Exception as e:
        raise _tool_error("image_gen_no_image_url") from e
    return urls


def _usage_dict(response: Any) -> dict[str, Any]:
    usage = getattr(response, "usage", None) or {}
    if not isinstance(usage, dict):
        try:
            usage = dict(usage) if usage else {}
        except Exception:
            usage = {}
    return usage


@dataclass
class SavedImage:
    path: str
    width: int | None
    height: int | None
    bytes: int


def call_wan_image_generation(
    *,
    model: str,
    api_key: str,
    content: list[dict[str, Any]],
    size: str,
    n: int,
    enable_sequential: bool,
    thinking_mode: bool,
    watermark: bool,
    seed: int | None,
    timeout_s: float,
) -> tuple[list[str], dict[str, Any], str | None]:
    base_url = (settings.image_gen_base_url or "https://dashscope.aliyuncs.com/api/v1").rstrip("/")
    dashscope.base_http_api_url = base_url

    kwargs: dict[str, Any] = {
        "size": size,
        "n": n,
        "watermark": watermark,
    }
    if enable_sequential:
        kwargs["enable_sequential"] = True
    if seed is not None:
        kwargs["seed"] = seed
    # thinking_mode only applies when no input images and not sequential
    has_images = any("image" in c for c in content)
    if not has_images and not enable_sequential:
        kwargs["thinking_mode"] = thinking_mode

    message = Message(role="user", content=content)
    try:
        response = ImageGeneration.call(
            model=model,
            api_key=api_key,
            messages=[message],
            timeout=timeout_s,
            **kwargs,
        )
    except Exception as e:
        raise _tool_error(f"image_gen_request_failed:{type(e).__name__}:{e}") from e

    status_code = getattr(response, "status_code", None)
    code = getattr(response, "code", None) or (response.get("code") if isinstance(response, dict) else None)
    message_err = getattr(response, "message", None) or ""

    if status_code != 200 or code:
        err_code = code or str(status_code or "unknown")
        err_msg = message_err or "image_gen_failed"
        raise _tool_error(f"image_gen_failed:{err_code}:{err_msg}")

    urls = _extract_image_urls(response)
    if not urls:
        raise _tool_error("image_gen_no_image_url")

    request_id = getattr(response, "request_id", None)
    return urls, _usage_dict(response), request_id


def download_and_save_images(
    *,
    urls: list[str],
    output_paths: list[str],
    project_id: str,
    resolve_path_fn: Callable[..., Path],
    timeout_s: float,
) -> list[SavedImage]:
    if len(urls) != len(output_paths):
        raise _tool_error("image_count_mismatch")

    saved: list[SavedImage] = []
    usage_w, usage_h = None, None

    with httpx.Client(timeout=timeout_s, follow_redirects=True) as client:
        for url, rel_path in zip(urls, output_paths):
            try:
                resp = client.get(url)
                resp.raise_for_status()
                png_bytes = resp.content
            except Exception as e:
                raise _tool_error(f"image_download_failed:{type(e).__name__}:{e}") from e
            if not png_bytes:
                raise _tool_error("image_download_empty")

            p = resolve_path_fn(project_id=project_id, input_path=rel_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(png_bytes)

            width, height = usage_w, usage_h
            try:
                with Image.open(io.BytesIO(png_bytes)) as img:
                    width, height = img.size
            except Exception:
                pass

            saved.append(
                SavedImage(path=rel_path, width=width, height=height, bytes=len(png_bytes))
            )
    return saved


def execute_generate_image(
    *,
    project_id: str,
    args: dict[str, Any],
    resolve_path_fn: Callable[..., Path],
    image_data_url_fn: Callable[..., tuple[str, str]],
    on_progress: Callable[[str, dict[str, Any] | None], None] | None = None,
) -> dict[str, Any]:
    """Run GenerateImage tool; returns result dict (caller wraps in tool_result)."""
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        raise _tool_error("image_prompt_required")

    api_key = _image_gen_api_key()
    model = settings.image_gen_model
    if not api_key or not model:
        raise _tool_error("image_gen_config_missing")

    raw_images = args.get("images") or []
    if not isinstance(raw_images, list):
        raise _tool_error("invalid_images")
    image_paths = [str(p).strip() for p in raw_images if str(p).strip()]
    if len(image_paths) > _MAX_INPUT_IMAGES:
        raise _tool_error("too_many_input_images")

    prompt_used, prompt_truncated = _truncate_prompt(
        _compose_prompt(prompt=prompt, has_input_images=bool(image_paths))
    )

    n = int(args.get("n") or 1)
    enable_sequential = bool(args.get("enable_sequential", False))
    if enable_sequential:
        if n < 1 or n > 12:
            raise _tool_error("invalid_n")
    elif n < 1 or n > 4:
        raise _tool_error("invalid_n")

    if args.get("seed") is not None:
        try:
            seed = int(args["seed"])
            if seed < 0 or seed > 2147483647:
                raise _tool_error("invalid_seed")
        except (TypeError, ValueError) as e:
            raise _tool_error("invalid_seed") from e
    else:
        seed = None

    size = str(args.get("size") or settings.image_gen_default_size or "2K").strip()
    size = _validate_size(size, model=model or "")
    thinking_mode = bool(args.get("thinking_mode", True))
    watermark = bool(args.get("watermark", False))
    timeout_s = float(getattr(settings, "image_gen_timeout_s", 300) or 300)

    output_paths = resolve_output_paths(args)

    content = build_wan_content(
        prompt=prompt_used,
        image_paths=image_paths,
        project_id=project_id,
        resolve_path_fn=resolve_path_fn,
        image_data_url_fn=image_data_url_fn,
    )

    if on_progress:
        on_progress(
            f"generate_image: calling model={model} size={size} n={n}\n",
            {"stage": "request", "pct": 30, "model": model},
        )

    urls, usage, request_id = call_wan_image_generation(
        model=model,
        api_key=api_key,
        content=content,
        size=size,
        n=n,
        enable_sequential=enable_sequential,
        thinking_mode=thinking_mode,
        watermark=watermark,
        seed=seed,
        timeout_s=timeout_s,
    )

    if len(urls) != len(output_paths):
        # If user gave single path but API returned multiple, mismatch
        if len(output_paths) == 1 and len(urls) > 1:
            raise _tool_error("image_count_mismatch")
        # If paths provided as capacity (len >= n) but API returned fewer, still mismatch
        if len(urls) != len(output_paths):
            raise _tool_error("image_count_mismatch")

    if on_progress:
        on_progress(
            f"generate_image: downloading {len(urls)} image(s)\n",
            {"stage": "download", "pct": 70},
        )

    saved = download_and_save_images(
        urls=urls,
        output_paths=output_paths[: len(urls)],
        project_id=project_id,
        resolve_path_fn=resolve_path_fn,
        timeout_s=timeout_s,
    )

    size_str = usage.get("size") if isinstance(usage.get("size"), str) else None
    default_w, default_h = _parse_size_string(size_str)

    images_meta = []
    for item in saved:
        w = item.width if item.width is not None else default_w
        h = item.height if item.height is not None else default_h
        images_meta.append({
            "path": item.path,
            "width": w,
            "height": h,
            "bytes": item.bytes,
        })

    primary = saved[0]
    result: dict[str, Any] = {
        "ok": True,
        "tool_name": "GenerateImage",
        "path": primary.path,
        "paths": [s.path for s in saved],
        "images": images_meta,
        "image_count": len(saved),
        "width": primary.width or default_w,
        "height": primary.height or default_h,
        "bytes": primary.bytes,
        "prompt_used": prompt_used,
        "prompt_truncated": prompt_truncated,
        "model_used": model,
        "usage": usage,
    }
    if request_id:
        result["request_id"] = request_id
    return result
