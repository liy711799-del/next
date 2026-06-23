"""Shared fixtures for backend BDD tests."""
from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

# Ensure agent-tools is importable (monorepo sibling)
_AGENT_TOOLS = _BACKEND_ROOT.parent.parent / "Atoms-next" / "agent-tools"
if _AGENT_TOOLS.is_dir() and str(_AGENT_TOOLS) not in sys.path:
    sys.path.insert(0, str(_AGENT_TOOLS))
