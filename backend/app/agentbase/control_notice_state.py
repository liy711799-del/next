"""Unified state_json for parts of type control_notice (P2).

Schema: { "notice_kind": str, "finish_reason": str, ...extras }
- notice_kind: stable taxonomy for UI/telemetry (not turn.finish_reason alone).
- finish_reason: aligns with turn / existing API where applicable.
"""

from __future__ import annotations

import json
from typing import Any


def dumps_control_notice_state(*, notice_kind: str, finish_reason: str, **extra: Any) -> str:
    d: dict[str, Any] = {"notice_kind": notice_kind, "finish_reason": finish_reason}
    for k, v in extra.items():
        if v is not None:
            d[k] = v
    return json.dumps(d, ensure_ascii=False)
