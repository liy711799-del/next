import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.context.token_estimator import estimate_tokens_text  # noqa: E402


def test_estimate_tokens_monotonic_mixed_text():
    a = "hello world"
    b = "hello world" * 100
    assert estimate_tokens_text(b).tokens > estimate_tokens_text(a).tokens

    c = "中文"
    d = "中文" * 200
    assert estimate_tokens_text(d).tokens > estimate_tokens_text(c).tokens

