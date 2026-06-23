import unittest
from backend.app.context.prompt_assembler import PromptAssembler, default_assembler
from backend.app.context.prompt_modules import (
    StaticModule,
    CoreIdentityModule,
    EnvironmentModule,
)

class TestPromptAssembler(unittest.TestCase):
    def test_default_assembler_content(self):
        prompt = default_assembler.assemble()
        self.assertIn("ATOMS 智能全要素建模专家", prompt)
        self.assertIn("# 环境信息", prompt)
        self.assertIn("## 任务治理", prompt)
        self.assertIn("Plan 门禁", prompt)
        self.assertIn("Skill SOP 必须先 Plan", prompt)
        self.assertIn("防漂移公理", prompt)
        self.assertIn("## 记忆协议", prompt)
        self.assertIn("## 工具使用守则", prompt)
        self.assertIn("## 代码交付标准", prompt)
        self.assertIn("## Python 执行守则", prompt)

    def test_custom_assembler_composition(self):
        assembler = PromptAssembler()
        # Test basic kernel
        prompt_kernel = assembler.assemble()
        self.assertIn("ATOMS 智能全要素建模专家", prompt_kernel)
        
        # Test extra module
        extra = StaticModule("Extra", "This is an extra rule.")
        prompt_with_extra = assembler.assemble(extra_modules=[extra])
        self.assertIn("This is an extra rule.", prompt_with_extra)
        self.assertTrue(prompt_with_extra.endswith("This is an extra rule."))

    def test_environment_module_dynamic(self):
        env_mod = EnvironmentModule()
        content = env_mod.assemble()
        self.assertIn("当前时间", content)
        self.assertIn("操作系统", content)

if __name__ == "__main__":
    unittest.main()
