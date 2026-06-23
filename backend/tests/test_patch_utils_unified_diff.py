from __future__ import annotations

import pytest

from app.agentbase.tools.patch_utils import PatchError, apply_unified_diff


def test_apply_unified_diff_line_numbers_can_drift():
    original = "alpha\nbeta\ngamma\n"
    diff = "\n".join(
        [
            "@@ -99,3 +99,3 @@",
            " alpha",
            "-beta",
            "+beta2",
            " gamma",
            "",
        ]
    )
    updated = apply_unified_diff(original_text=original, diff_text=diff)
    assert updated == "alpha\nbeta2\ngamma\n"


def test_apply_unified_diff_ambiguous_hunk_raises():
    original = "alpha\nbeta\ngamma\n\nalpha\nbeta\ngamma\n"
    diff = "\n".join(
        [
            "@@ -1,3 +1,3 @@",
            " alpha",
            "-beta",
            "+beta2",
            " gamma",
            "",
        ]
    )
    with pytest.raises(PatchError) as e:
        _ = apply_unified_diff(original_text=original, diff_text=diff)
    assert str(e.value) == "multiple_matches_found"
    assert "match_line_numbers" in (getattr(e.value, "details", {}) or {})


def test_apply_unified_diff_invalid_diff_raises():
    original = "x\ny\n"
    diff = "+z\n"
    with pytest.raises(PatchError) as e:
        _ = apply_unified_diff(original_text=original, diff_text=diff)
    assert str(e.value) in ("no_hunks", "empty_diff")
