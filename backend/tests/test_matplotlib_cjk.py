"""
Tests for workspace matplotlib CJK helper.

Run: pytest backend/tests/test_matplotlib_cjk.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_HELPER_DIR = (
    _BACKEND_ROOT
    / "app"
    / "workspace"
    / "workspace_template"
    / "lab"
    / "scripts"
)
if str(_HELPER_DIR) not in sys.path:
    sys.path.insert(0, str(_HELPER_DIR))

import matplotlib_cjk  # noqa: E402


def test_pick_cjk_font_prefers_pingfang():
    available = {"DejaVu Sans", "PingFang SC", "Arial"}
    assert matplotlib_cjk._pick_cjk_font(available) == "PingFang SC"


def test_pick_cjk_font_fuzzy_noto():
    available = {"DejaVu Sans", "Noto Sans CJK SC Regular"}
    assert matplotlib_cjk._pick_cjk_font(available) == "Noto Sans CJK SC Regular"


def test_pick_cjk_font_none_when_missing():
    assert matplotlib_cjk._pick_cjk_font({"DejaVu Sans", "Helvetica"}) is None


def test_setup_cjk_raises_when_unavailable():
    with patch.object(matplotlib_cjk, "_available_font_names", return_value={"DejaVu Sans"}):
        with pytest.raises(RuntimeError, match="cjk_font_unavailable"):
            matplotlib_cjk.setup_cjk()


def test_setup_cjk_sets_rcparams():
    import matplotlib

    matplotlib.rcParams.update({"font.sans-serif": ["DejaVu Sans"], "axes.unicode_minus": True})
    with patch.object(matplotlib_cjk, "_available_font_names", return_value={"PingFang SC", "DejaVu Sans"}):
        chosen = matplotlib_cjk.setup_cjk()
    assert chosen == "PingFang SC"
    assert matplotlib.rcParams["font.sans-serif"][0] == "PingFang SC"
    assert matplotlib.rcParams["axes.unicode_minus"] is False


def test_workspace_template_helper_exists():
    helper = _HELPER_DIR / "matplotlib_cjk.py"
    assert helper.is_file(), "workspace_template matplotlib_cjk.py must exist"


def test_seed_workspace_helpers_copies_helper(tmp_path, monkeypatch):
    from app.settings import settings
    from app.workspace import paths as wp

    data_root = tmp_path / "data"
    monkeypatch.setattr(settings, "atoms_data_root", str(data_root))
    monkeypatch.setattr(settings, "project_id", None)

    wp.ensure_workspace_layout("cjk_seed_test")
    dst = (
        data_root
        / "projects"
        / "cjk_seed_test"
        / "workspace"
        / "lab"
        / "scripts"
        / "matplotlib_cjk.py"
    )
    assert dst.is_file()
    assert "setup_cjk" in dst.read_text(encoding="utf-8")


def test_prompt_modules_mentions_setup_cjk():
    from app.context import prompt_modules

    assert "setup_cjk" in prompt_modules.PYTHON_EXECUTION_PROTOCOL
    assert "cjk_font_unavailable" in prompt_modules.PYTHON_EXECUTION_PROTOCOL
    assert "SimHei" in prompt_modules.PYTHON_EXECUTION_PROTOCOL
