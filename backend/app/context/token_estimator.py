from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3040-\u30ff\uac00-\ud7af]")

# tiktoken is optional. Probe + build the encoder once, then cache \u2014 the previous code
# re-imported and called get_encoding on every estimate, raising/catching ImportError per
# call when tiktoken is absent (hundreds of times per turn). Sentinel: False = not yet
# probed, None = probed & unavailable, otherwise the cached Encoding.
_TIKTOKEN_ENC: Any = False


def _tiktoken_encoder() -> Any:
    global _TIKTOKEN_ENC
    if _TIKTOKEN_ENC is not False:
        return _TIKTOKEN_ENC
    try:
        import tiktoken  # type: ignore

        _TIKTOKEN_ENC = tiktoken.get_encoding("cl100k_base")
    except Exception:
        _TIKTOKEN_ENC = None
    return _TIKTOKEN_ENC


@dataclass(frozen=True)
class TokenEstimate:
    tokens: int
    method: str  # "tiktoken" | "heuristic"


def _estimate_tokens_heuristic(text: str) -> int:
    """
    Fast, deterministic estimator tuned for mixed CJK/ASCII.
    Not exact, but monotonic and stable for governance thresholds.
    """
    if not text:
        return 0
    # Count CJK chars
    cjk = len(_CJK_RE.findall(text))
    total = len(text)
    ascii_ = 0
    try:
        ascii_ = sum(1 for ch in text if ord(ch) < 128)
    except Exception:
        ascii_ = 0
    # Rough: CJK ~ 1.5 token/char, ASCII ~ 0.25 token/char, rest ~ 0.5 token/char
    other = max(0, total - cjk - ascii_)
    est = int(cjk * 1.5 + ascii_ * 0.25 + other * 0.5)
    return max(est, 0)


def estimate_tokens_text(text: str) -> TokenEstimate:
    """
    Best-effort token estimator:
    - If tiktoken is available, use cl100k_base.
    - Else fall back to deterministic heuristic.
    Never raises.
    """
    s = text if isinstance(text, str) else str(text)
    s = s or ""
    enc = _tiktoken_encoder()
    if enc is not None:
        try:
            return TokenEstimate(tokens=int(len(enc.encode(s))), method="tiktoken")
        except Exception:
            pass
    return TokenEstimate(tokens=_estimate_tokens_heuristic(s), method="heuristic")


def estimate_tokens_message(msg: dict[str, Any]) -> int:
    """
    Estimate tokens for an OpenAI-style message dict used by our runner.
    """
    if not isinstance(msg, dict):
        return 0
    total = 0
    c = msg.get("content")
    if isinstance(c, str) and c:
        total += estimate_tokens_text(c).tokens
    tc = msg.get("tool_calls")
    if tc is not None:
        # JSON-serialize for stable estimate.
        try:
            import json

            total += estimate_tokens_text(json.dumps(tc, ensure_ascii=False)).tokens
        except Exception:
            total += estimate_tokens_text(str(tc)).tokens
    if msg.get("role") == "tool":
        total += estimate_tokens_text(str(msg.get("tool_call_id") or "")).tokens
    return int(total)

