"""Cross-platform matplotlib CJK font setup for ATOMS workspace scripts.

Usage (from workspace root via Bash):

    import sys
    sys.path.insert(0, "lab/scripts")
    from matplotlib_cjk import setup_cjk
    setup_cjk()
    import matplotlib.pyplot as plt
"""
from __future__ import annotations

_CJK_CANDIDATES: tuple[str, ...] = (
    # macOS
    "PingFang SC",
    "Heiti SC",
    "STHeiti",
    "Songti SC",
    "Hiragino Sans GB",
    # Linux / Docker
    "Noto Sans CJK SC",
    "Noto Sans CJK JP",
    "WenQuanYi Micro Hei",
    "Source Han Sans SC",
    # Windows
    "Microsoft YaHei",
    "SimHei",
    "Arial Unicode MS",
)


def _available_font_names() -> set[str]:
    from matplotlib import font_manager

    return {f.name for f in font_manager.fontManager.ttflist}


def _pick_cjk_font(available: set[str]) -> str | None:
    for candidate in _CJK_CANDIDATES:
        if candidate in available:
            return candidate
    for name in sorted(available):
        lower = name.lower()
        if "noto sans cjk" in lower or "pingfang" in lower or "heiti" in lower:
            return name
    return None


def setup_cjk() -> str:
    """Configure matplotlib for CJK text; fail fast if no suitable font exists."""
    import matplotlib

    available = _available_font_names()
    chosen = _pick_cjk_font(available)
    if chosen is None:
        raise RuntimeError(
            "cjk_font_unavailable: no CJK font found for matplotlib. "
            "macOS: use system fonts (PingFang SC); "
            "Linux/Docker: install fontconfig + fonts-noto-cjk. "
            f"Tried candidates: {list(_CJK_CANDIDATES)}"
        )

    matplotlib.rcParams["font.sans-serif"] = [chosen, "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    return chosen
