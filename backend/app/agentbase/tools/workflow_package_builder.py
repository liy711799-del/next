"""
Workflow Package 构建模块。

职责（单一职责原则）：
  将 atoms-next workspace 中的 workflow 目录打包为 LaunchPad 规范的 package.zip。

zip 内部结构（LaunchPad _validate_package 规范）：
  package/workflow.yaml              ← tasks[].script 路径改写为 basename
  package/scripts/{basename}.py      ← 从 workspace_root/{task.script} 读取（task 脚本）
  package/scripts/{subdir}/{file}    ← task 脚本所在目录的辅助脚本（子目录递归包含）
  package/scripts/reference/*        ← reference_dir 若提供则优先使用，
                                        否则回退到 workflow_dir/scripts/reference/

workflow.yaml 中 tasks[].script 路径解析顺序：
  1. workspace_root / script（workspace-relative，如 lab/scripts/extract.py）
  2. workflow_dir / script（workflow-relative，如 scripts/extract.py）
basename 自动提取，在 package/workflow.yaml 中改写（如 extract.py）。

辅助脚本自动发现规则：
  对每个 task 脚本所在目录，递归包含该目录下的所有文件（非 task 脚本本身），
  保留相对路径结构打入 package/scripts/。
  例：lab/scripts/workflow/run_tool_extraction_unified.py
      → package/scripts/workflow/run_tool_extraction_unified.py

设计来源：LaunchPad §5 Workflow Package 格式
"""
from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path
from typing import Optional

import yaml


def build_workflow_package_zip(
    workflow_dir: Path,
    *,
    workspace_root: Path,
    reference_dir: Optional[Path] = None,
) -> bytes:
    """
    将 workflow 目录打包为 LaunchPad package.zip。

    Args:
        workflow_dir:  workflow Package 根目录（含 workflow.yaml）的绝对路径。
        workspace_root: workspace 根目录绝对路径，用于解析 tasks[].script 路径。
        reference_dir: reference 文件目录的绝对路径（可选）。
                       若提供，优先使用；否则回退到 workflow_dir/scripts/reference/。

    Returns:
        zip 文件字节（bytes）。

    Raises:
        FileNotFoundError: tasks[].script 指向的脚本文件在 workspace 中不存在。
    """
    wf_spec = yaml.safe_load((workflow_dir / "workflow.yaml").read_text(encoding="utf-8")) or {}
    wf_spec_out = copy.deepcopy(wf_spec)

    scripts_to_pack: list[tuple[Path, str]] = []
    seen_basenames: set[str] = set()

    for task_in, task_out in zip(
        wf_spec.get("tasks") or [], wf_spec_out.get("tasks") or []
    ):
        script = task_in.get("script")
        if not script:
            continue

        # 优先按 workspace-relative 路径查找，找不到则尝试相对于 workflow_dir
        candidate_ws = workspace_root / script
        candidate_wf = workflow_dir / script
        if candidate_ws.exists():
            source_file = candidate_ws
        elif candidate_wf.exists():
            source_file = candidate_wf
        else:
            raise FileNotFoundError(
                f"task '{task_in.get('name')}' 的脚本文件 '{script}' 不存在。"
                f"已尝试路径：{candidate_ws}，{candidate_wf}。"
                f"请检查 workflow.yaml 中 script: 路径是否正确。"
            )

        basename = Path(script).name
        task_out["script"] = basename

        if basename not in seen_basenames:
            scripts_to_pack.append((source_file, basename))
            seen_basenames.add(basename)

    rewritten_yaml = yaml.dump(wf_spec_out, allow_unicode=True, sort_keys=False)

    # 收集 task 脚本所在目录，用于递归发现辅助脚本
    task_script_paths: frozenset[Path] = frozenset(sf for sf, _ in scripts_to_pack)
    source_dirs: set[Path] = {sf.parent for sf, _ in scripts_to_pack}

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("package/workflow.yaml", rewritten_yaml)

        for source_file, basename in scripts_to_pack:
            zf.write(source_file, arcname=f"package/scripts/{basename}")

        # 辅助脚本：task 脚本所在目录下的所有其他文件（子目录递归），保留相对路径
        # already_added 跨所有打包阶段共享，避免重复写入同一 arcname
        already_added: set[str] = set()
        for src_dir in sorted(source_dirs):
            for f in sorted(src_dir.rglob("*")):
                if not f.is_file():
                    continue
                if f in task_script_paths:
                    continue  # task 脚本已按 basename 打包，跳过
                if any(part.startswith(".") for part in f.parts):
                    continue
                arcname = f"package/scripts/{f.relative_to(src_dir)}"
                if arcname not in already_added:
                    zf.write(f, arcname=arcname)
                    already_added.add(arcname)

        # reference_dir 优先级：参数传入 > workflow_dir/scripts/reference/
        # 若 reference 文件已由辅助脚本扫描写入，跳过（避免 Duplicate name 警告）
        effective_ref_dir = reference_dir if reference_dir is not None else workflow_dir / "scripts" / "reference"
        if effective_ref_dir.exists() and effective_ref_dir.is_dir():
            for ref_file in sorted(effective_ref_dir.rglob("*")):
                if not ref_file.is_file():
                    continue
                if any(part.startswith(".") for part in ref_file.parts):
                    continue
                rel = ref_file.relative_to(effective_ref_dir)
                arcname = f"package/scripts/reference/{rel}"
                if arcname not in already_added:
                    zf.write(ref_file, arcname=arcname)
                    already_added.add(arcname)

    return buf.getvalue()
