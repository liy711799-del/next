"""回收站：软删除元数据、还原与彻底删除。"""
from __future__ import annotations

import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from app.workspace.jail import resolve_path

TRASH_REL = "archive/trash"
META_DIR = ".meta"


def _trash_base(project_id: str) -> Path:
    return resolve_path(project_id=project_id, input_path=TRASH_REL)


def _meta_path(trash_base: Path, trash_name: str) -> Path:
    return trash_base / META_DIR / f"{trash_name}.json"


def _normalize_api_path(path: str) -> str:
    raw = (path or "").strip() or "/"
    if not raw.startswith("/"):
        raw = f"/{raw}"
    return raw


def write_trash_meta(*, project_id: str, trash_name: str, original_path: str) -> None:
    trash_base = _trash_base(project_id)
    meta_dir = trash_base / META_DIR
    meta_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "original_path": _normalize_api_path(original_path),
        "deleted_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    _meta_path(trash_base, trash_name).write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def read_trash_meta(*, project_id: str, trash_name: str) -> dict | None:
    meta_file = _meta_path(_trash_base(project_id), trash_name)
    if not meta_file.is_file():
        return None
    try:
        return json.loads(meta_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def delete_trash_meta(*, project_id: str, trash_name: str) -> None:
    meta_file = _meta_path(_trash_base(project_id), trash_name)
    if meta_file.is_file():
        meta_file.unlink()


def validate_soft_delete_source(*, project_id: str, input_path: str) -> Path:
    """Resolve a workspace path that is allowed as a soft-delete source (not already in trash)."""
    p = resolve_path(project_id=project_id, input_path=input_path)
    trash_base = _trash_base(project_id).resolve()
    try:
        p.resolve().relative_to(trash_base)
    except ValueError:
        return p
    raise HTTPException(status_code=400, detail="cannot_delete_trash_item")


def soft_delete_item(*, project_id: str, input_path: str) -> dict:
    p = validate_soft_delete_source(project_id=project_id, input_path=input_path)
    norm_path = _normalize_api_path(input_path)
    if not p.exists():
        return {"path": norm_path, "status": "already_deleted"}

    trash_base = _trash_base(project_id)
    trash_base.mkdir(parents=True, exist_ok=True)
    unique_name = f"{int(time.time())}_{uuid.uuid4().hex[:6]}_{p.name}"
    dst = trash_base / unique_name

    shutil.move(str(p), str(dst))
    write_trash_meta(
        project_id=project_id,
        trash_name=unique_name,
        original_path=input_path,
    )
    return {
        "path": norm_path,
        "trash_path": f"{TRASH_REL}/{unique_name}",
        "status": "ok",
    }


def resolve_trash_item(*, project_id: str, input_path: str) -> tuple[Path, str]:
    """解析回收站内的文件/目录；返回 (绝对路径, trash 内相对名)。"""
    item = resolve_path(project_id=project_id, input_path=input_path)
    trash_base = _trash_base(project_id).resolve()
    try:
        rel = item.resolve().relative_to(trash_base)
    except ValueError as e:
        raise HTTPException(status_code=400, detail="not_in_trash") from e

    if not rel.parts or rel.parts[0] == META_DIR or META_DIR in rel.parts:
        raise HTTPException(status_code=400, detail="not_in_trash")

    trash_name = rel.as_posix()
    if not trash_name:
        raise HTTPException(status_code=400, detail="not_in_trash")
    return item, trash_name


def infer_restore_path(*, trash_name: str, meta: dict | None) -> str:
    if meta and meta.get("original_path"):
        return _normalize_api_path(str(meta["original_path"]))
    parts = trash_name.split("_", 2)
    if len(parts) == 3 and parts[2]:
        return f"/archive/restored/{parts[2]}"
    raise HTTPException(status_code=400, detail="trash_metadata_missing")


def restore_trash_item(*, project_id: str, input_path: str) -> dict:
    item, trash_name = resolve_trash_item(project_id=project_id, input_path=input_path)
    if not item.exists():
        raise HTTPException(status_code=404, detail="trash_item_not_found")

    meta = read_trash_meta(project_id=project_id, trash_name=trash_name)
    restored_path = infer_restore_path(trash_name=trash_name, meta=meta)
    dst = resolve_path(project_id=project_id, input_path=restored_path.lstrip("/"))

    if dst.exists():
        raise HTTPException(status_code=409, detail="restore_path_exists")

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(item), str(dst))
    delete_trash_meta(project_id=project_id, trash_name=trash_name)

    return {
        "path": _normalize_api_path(input_path),
        "restored_path": restored_path,
        "status": "ok",
    }


def permanently_delete_trash_item(*, project_id: str, input_path: str) -> dict:
    item, trash_name = resolve_trash_item(project_id=project_id, input_path=input_path)
    if not item.exists():
        delete_trash_meta(project_id=project_id, trash_name=trash_name)
        return {"path": _normalize_api_path(input_path), "status": "already_deleted"}

    if item.is_dir():
        shutil.rmtree(item)
    else:
        item.unlink()

    delete_trash_meta(project_id=project_id, trash_name=trash_name)
    return {"path": _normalize_api_path(input_path), "status": "ok"}
