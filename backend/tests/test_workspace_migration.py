import unittest
import shutil
import tempfile
from pathlib import Path
from backend.app.settings import settings
from backend.app.workspace.paths import ensure_workspace_layout, workspace_root
from backend.app.context.assembler import assemble_context

class TestWorkspaceMigration(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.old_data_root = settings.atoms_data_root
        settings.atoms_data_root = self.tmp_dir
        self.project_id = "test_project"

    def tearDown(self):
        shutil.rmtree(self.tmp_dir)
        settings.atoms_data_root = self.old_data_root

    def test_new_workspace_creation(self):
        ws = ensure_workspace_layout(self.project_id)
        root = ws.workspace_root
        
        self.assertTrue((root / "ATOMS.md").exists())
        self.assertTrue((root / "atoms" / "skills").exists())
        self.assertTrue((root / "atoms" / "memory").exists())
        self.assertTrue((root / "solutions").exists())
        self.assertFalse((root / ".atoms").exists())

    def test_legacy_migration(self):
        # Setup legacy structure
        pp_root = Path(self.tmp_dir) / "projects" / self.project_id
        ws_root = pp_root / "workspace"
        ws_root.mkdir(parents=True)
        
        legacy_dir = ws_root / ".atoms"
        legacy_dir.mkdir()
        (legacy_dir / "atoms.md").write_text("Legacy Constitution", encoding="utf-8")
        (legacy_dir / "skills").mkdir()
        (legacy_dir / "skills" / "old_skill.md").write_text("Old Skill", encoding="utf-8")

        # Run ensure_workspace_layout
        ensure_workspace_layout(self.project_id)

        # Check migration results
        self.assertFalse(legacy_dir.exists()) # Should be renamed to atoms
        self.assertTrue((ws_root / "atoms").exists())
        self.assertTrue((ws_root / "atoms" / "atoms.md").exists())
        self.assertTrue((ws_root / "atoms" / "skills" / "old_skill.md").exists())
        
        # Check ATOMS.md migration
        atoms_md = ws_root / "ATOMS.md"
        self.assertTrue(atoms_md.exists())
        self.assertEqual(atoms_md.read_text(encoding="utf-8"), "Legacy Constitution")

    def test_assemble_context_anchor_only(self):
        ensure_workspace_layout(self.project_id)
        root = workspace_root(self.project_id)
        (root / "ATOMS.md").write_text("Very long constitution content " * 100, encoding="utf-8")
        
        # Mock thread and run IDs
        ctx = assemble_context(
            project_id=self.project_id,
            run_id="run_123",
            user_text="hello",
            thread_id="thread_123"
        )
        
        sys_msg = ctx.messages[0]["content"]
        self.assertIn("【项目宪法在 ATOMS.md。如需规则细节，请 ReadFile('ATOMS.md')。】", sys_msg)
        self.assertNotIn("Very long constitution content", sys_msg)
        self.assertTrue(ctx.context_manifest["atoms_anchor_injected"])
        self.assertEqual(ctx.context_manifest["atoms_source"], "ATOMS.md")

    def test_write_policy_atoms(self):
        from backend.app.agentbase.tools.runtime import _enforce_write_allowlist, ToolError
        
        # Should allow
        _enforce_write_allowlist(rel_path="atoms/skills/test.md")
        _enforce_write_allowlist(rel_path="/atoms/memory/test.json")
        _enforce_write_allowlist(rel_path="ATOMS.md")
        _enforce_write_allowlist(rel_path="/ATOMS.md")
        
        # Should still allow others
        _enforce_write_allowlist(rel_path="solutions/test.py")
        
        # Should deny
        with self.assertRaises(ToolError):
            _enforce_write_allowlist(rel_path="root_file.txt")
        with self.assertRaises(ToolError):
            _enforce_write_allowlist(rel_path=".atoms/old.md")

if __name__ == "__main__":
    unittest.main()
