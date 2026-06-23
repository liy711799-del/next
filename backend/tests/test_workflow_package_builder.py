"""
TDD - TC-V3-PKG-001 ~ 008
测试 workflow_package_builder 模块。

模块：app.agentbase.tools.workflow_package_builder

zip 内部结构规范（LaunchPad V3 _validate_package）：
  package/workflow.yaml          ← tasks[].script 改写为 basename
  package/scripts/{basename}.py  ← 从 workspace_root/{task.script} 读取
  package/scripts/reference/*    ← workflow_dir/scripts/reference/ 若存在则打入
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
import yaml

from app.agentbase.tools.workflow_package_builder import build_workflow_package_zip


@pytest.fixture()
def workspace(tmp_path: Path) -> tuple[Path, Path]:
    """构造标准 workspace：lab/scripts/ 下的脚本 + lab/workflows/mes_casting/ 的 workflow.yaml。"""
    ws = tmp_path
    lab_scripts = ws / "lab" / "scripts"
    wf_dir = ws / "lab" / "workflows" / "mes_casting"
    ref_dir = wf_dir / "scripts" / "reference"

    lab_scripts.mkdir(parents=True)
    wf_dir.mkdir(parents=True)
    ref_dir.mkdir(parents=True)

    (wf_dir / "workflow.yaml").write_text(
        "name: mes_casting\nversion: v1\ntasks:\n"
        "  - name: extract\n    script: lab/scripts/extract.py\n"
        "  - name: transform\n    script: lab/scripts/transform.py\n"
        "    depends_on: [extract]\n",
        encoding="utf-8",
    )
    (lab_scripts / "extract.py").write_text("def run(i, o): return {}\n", encoding="utf-8")
    (lab_scripts / "transform.py").write_text("def run(i, o): return {}\n", encoding="utf-8")
    (ref_dir / "tools_reference.json").write_text('{"tools": []}\n', encoding="utf-8")

    return wf_dir, ws


class TestBuildWorkflowPackageZip:
    def test_zip_contains_package_workflow_yaml(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-001: zip 必须包含 package/workflow.yaml（LaunchPad V3 规范）。"""
        wf_dir, ws = workspace
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert "package/workflow.yaml" in zf.namelist()

    def test_script_path_rewritten_to_basename(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-002: package/workflow.yaml 中 tasks[].script 必须改写为 basename。"""
        wf_dir, ws = workspace
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            spec = yaml.safe_load(zf.read("package/workflow.yaml").decode("utf-8"))
        tasks = spec.get("tasks") or []
        assert tasks[0]["script"] == "extract.py"
        assert tasks[1]["script"] == "transform.py"

    def test_scripts_packed_under_package_scripts(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-003: 所有 task 脚本文件必须在 package/scripts/ 下。"""
        wf_dir, ws = workspace
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
        assert "package/scripts/extract.py" in names
        assert "package/scripts/transform.py" in names

    def test_script_content_matches_source(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-004: zip 内脚本内容必须与 workspace 原文件完全一致。"""
        wf_dir, ws = workspace
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            content = zf.read("package/scripts/extract.py").decode("utf-8")
        assert content == (ws / "lab" / "scripts" / "extract.py").read_text(encoding="utf-8")

    def test_reference_files_packed(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-005: workflow_dir/scripts/reference/ 必须打入 package/scripts/reference/。"""
        wf_dir, ws = workspace
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
        assert "package/scripts/reference/tools_reference.json" in names

    def test_missing_script_raises_file_not_found(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-006: task script 文件不存在时必须抛 FileNotFoundError。"""
        wf_dir, ws = workspace
        (wf_dir / "workflow.yaml").write_text(
            "name: mes_casting\nversion: v1\ntasks:\n"
            "  - name: missing\n    script: lab/scripts/missing.py\n",
            encoding="utf-8",
        )
        with pytest.raises(FileNotFoundError, match="missing.py"):
            build_workflow_package_zip(wf_dir, workspace_root=ws)

    def test_no_reference_dir_still_works(self, tmp_path: Path):
        """TC-V3-PKG-007: workflow_dir/scripts/reference/ 不存在时正常打包，不报错。"""
        ws = tmp_path
        wf_dir = ws / "lab" / "workflows" / "wf"
        scripts = ws / "lab" / "scripts"
        wf_dir.mkdir(parents=True)
        scripts.mkdir(parents=True)
        (wf_dir / "workflow.yaml").write_text(
            "name: wf\nversion: v1\ntasks:\n  - name: step\n    script: lab/scripts/step.py\n",
            encoding="utf-8",
        )
        (scripts / "step.py").write_text("def run(i, o): return {}\n", encoding="utf-8")

        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert "package/workflow.yaml" in zf.namelist()
            assert "package/scripts/step.py" in zf.namelist()

    def test_workflow_relative_script_path(self, tmp_path: Path):
        """TC-V3-PKG-009: script 路径相对于 workflow_dir 时（如 scripts/xxx.py）应能正确打包。"""
        ws = tmp_path
        wf_dir = ws / "lab" / "workflow"
        wf_dir.mkdir(parents=True)
        (wf_dir / "scripts").mkdir()
        (wf_dir / "scripts" / "extract.py").write_text("def run(i, o): return {}\n", encoding="utf-8")
        (wf_dir / "workflow.yaml").write_text(
            "name: wf\nversion: v1\ntasks:\n  - name: extract\n    script: scripts/extract.py\n",
            encoding="utf-8",
        )

        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            assert "package/workflow.yaml" in zf.namelist()
            assert "package/scripts/extract.py" in zf.namelist()
            spec = yaml.safe_load(zf.read("package/workflow.yaml").decode("utf-8"))
        assert spec["tasks"][0]["script"] == "extract.py"

    def test_auxiliary_scripts_in_subdirectory_are_bundled(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-010: task 脚本同级子目录下的辅助脚本应按相对路径打入 package/scripts/。

        场景：
          lab/scripts/tool_extraction.py          ← task 脚本（basename 打包）
          lab/scripts/workflow/run_helper.py      ← 辅助脚本（相对路径打包）

        期望 zip 包含：
          package/scripts/tool_extraction.py
          package/scripts/workflow/run_helper.py  ← 相对路径保留
        """
        wf_dir, ws = workspace
        lab_scripts = ws / "lab" / "scripts"
        (lab_scripts / "tool_extraction.py").write_text("def run(inputs, outputs): pass\n", encoding="utf-8")
        helper_dir = lab_scripts / "workflow"
        helper_dir.mkdir(parents=True, exist_ok=True)
        (helper_dir / "run_helper.py").write_text("def main(): pass\n", encoding="utf-8")
        (wf_dir / "workflow.yaml").write_text(
            "name: wf\nversion: v1\ntasks:\n  - name: tool\n    script: lab/scripts/tool_extraction.py\n",
            encoding="utf-8",
        )

        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
        assert "package/scripts/tool_extraction.py" in names, "task 脚本应在 zip 中"
        assert "package/scripts/workflow/run_helper.py" in names, "辅助脚本应按相对路径打入 zip"

    def test_hidden_reference_files_excluded(self, workspace: tuple[Path, Path]):
        """TC-V3-PKG-008: reference/ 下以 . 开头的隐藏文件不得打入 zip。"""
        wf_dir, ws = workspace
        (wf_dir / "scripts" / "reference" / ".DS_Store").write_bytes(b"\x00" * 4)
        data = build_workflow_package_zip(wf_dir, workspace_root=ws)
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for name in zf.namelist():
                assert not Path(name).name.startswith("."), f"隐藏文件不应在 zip 中: {name}"
