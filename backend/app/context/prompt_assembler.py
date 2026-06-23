from __future__ import annotations
from typing import List
from .prompt_modules import (
    PromptModule,
    CoreIdentityModule,
    EnvironmentModule,
    ExecutionParadigmModule,
    PlanProtocolModule,
    MemoryProtocolModule,
    ToolProtocolModule,
    CodingStandardsModule,
    PythonExecutionProtocolModule,
    LaunchPadWorkflowProtocolModule,
)

class PromptAssembler:
    def __init__(self):
        self.kernel_modules: List[PromptModule] = [
            CoreIdentityModule(),
            EnvironmentModule(),
            ExecutionParadigmModule(),
            PlanProtocolModule(),
            MemoryProtocolModule(),
            ToolProtocolModule(),
            CodingStandardsModule(),
            PythonExecutionProtocolModule(),
            LaunchPadWorkflowProtocolModule(),
        ]

    def assemble(self, extra_modules: List[PromptModule] | None = None) -> str:
        all_modules = self.kernel_modules + (extra_modules or [])
        parts = []
        for mod in all_modules:
            parts.append(mod.assemble())
        return "\n\n".join(parts)

# Singleton instance for standard use
default_assembler = PromptAssembler()
