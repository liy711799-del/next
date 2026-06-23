from __future__ import annotations

import platform
from datetime import datetime
from .prompt_assembler import default_assembler
from .prompt_modules import (
    CORE_IDENTITY,
    OPERATIONAL_PHASES,
    EXECUTION_PARADIGM,
    PLAN_PROTOCOL,
    TOOL_PROTOCOL,
    CODING_STANDARDS,
    PYTHON_EXECUTION_PROTOCOL,
)

# -------------------------------------------------------------------------
# Keep existing constants for backward compatibility (referenced by tests or other modules)
# -------------------------------------------------------------------------

def get_system_prompt() -> str:
    """
    Phase 2: Use PromptAssembler to compose the system prompt.
    Maintains compatibility with the existing caller API.
    """
    return default_assembler.assemble()
