"""飞书链接解析、预扫、diff 与同步落盘。"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from app.config import Settings
from app import feishu_drive

logger = logging.getLogger(__name__)

# 单条 link 同步锁，防止 add 后台任务与 trigger_sync 并发写 meta 导致卡在 syncing。
_link_sync_locks: dict[str, asyncio.Lock] = {}

NATIVE_TYPES = feishu_drive.NATIVE_TYPES
WIKI_MAX_DEPTH = 5


class FeishuResourceType(str, Enum):
    WIKI = "wiki"
    FOLDER = "folder"
    DOCX = "docx"
    SHEET = "sheet"
    BITABLE = "bitable"
    UNKNOWN = "unknown"


@dataclass
class FeishuResource:
    resource_type: FeishuResourceType
    token: str
    original_url: str


def parse_feishu_url(url: str) -> FeishuResource:
    patterns = [
        (FeishuResourceType.WIKI, r"/wiki/([A-Za-z0-9_-]+)"),
        (FeishuResourceType.FOLDER, r"/drive/folder/([A-Za-z0-9_-]+)"),
        (FeishuResourceType.DOCX, r"/docx/([A-Za-z0-9_-]+)"),
        (FeishuResourceType.SHEET, r"/sheets/([A-Za-z0-9_-]+)"),
        (FeishuResourceType.BITABLE, r"/base/([A-Za-z0-9_-]+)"),
    ]
    for rtype, pattern in patterns:
        m = re.search(pattern, url)
        if m:
            return FeishuResource(resource_type=rtype, token=m.group(1), original_url=url)
    return FeishuResource(resource_type=FeishuResourceType.UNKNOWN, token="", original_url=url)


def project_root(cfg: Settings, project_id: str) -> Path:
    return Path(cfg.data_root) / "projects" / project_id


def feishu_links_dir(cfg: Settings, project_id: str) -> Path:
    return project_root(cfg, project_id) / "feishu_links"


def feishu_input_dir(cfg: Settings, project_id: str) -> Path:
    return project_root(cfg, project_id) / "workspace" / "input" / "feishu"


def link_meta_path(cfg: Settings, project_id: str, link_id: str) -> Path:
    return feishu_links_dir(cfg, project_id) / f"{link_id}.json"


def new_link_id() -> str:
    return f"lk_{uuid.uuid4().hex[:12]}"


def read_link_meta(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("read_link_meta corrupt %s: %s", path, exc)
        try:
            path.rename(path.with_name(f"{path.name}.corrupt"))
        except OSError:
            pass
        return {}


def write_link_meta(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _link_sync_lock(project_id: str, link_id: str) -> asyncio.Lock:
    key = f"{project_id}:{link_id}"
    if key not in _link_sync_locks:
        _link_sync_locks[key] = asyncio.Lock()
    return _link_sync_locks[key]


def _manifest_fully_synced(meta: dict[str, Any], feishu_dir: Path) -> bool:
    """manifest 中每个 token 均已落盘且本地文件存在。"""
    manifest = meta.get("file_manifest") or []
    if not manifest:
        return False
    synced_files = meta.get("files") or {}
    for entry in manifest:
        token = str(entry.get("token") or "")
        if not token or token not in synced_files:
            return False
        if not _local_file_exists(feishu_dir, synced_files[token]):
            return False
    return True


def reconcile_stale_sync_meta(
    cfg: Settings, project_id: str, meta: dict[str, Any], *, persist: bool = True
) -> dict[str, Any]:
    """读 status 时自愈：文件已全部落盘但 sync_status 仍 syncing → idle。"""
    if meta.get("sync_status") != "syncing":
        return meta

    link_id = str(meta.get("link_id") or "")
    meta_path = link_meta_path(cfg, project_id, link_id) if link_id else None
    feishu_dir = feishu_input_dir(cfg, project_id)

    if _manifest_fully_synced(meta, feishu_dir):
        fixed = {
            **meta,
            "sync_status": "idle",
            "sync_started_at": None,
            "last_error": None,
        }
        if not fixed.get("last_synced_at"):
            fixed["last_synced_at"] = _now_iso()
        if persist and meta_path:
            write_link_meta(meta_path, fixed)
            logger.info("reconcile feishu link %s: syncing -> idle (all files present)", link_id)
        return fixed

    started_raw = meta.get("sync_started_at")
    timeout_sec = int(meta.get("timeout_seconds") or 0)
    if started_raw and timeout_sec > 0:
        try:
            started_dt = datetime.fromisoformat(str(started_raw).replace("Z", "+00:00"))
            elapsed = (datetime.now(timezone.utc) - started_dt).total_seconds()
            if elapsed > timeout_sec:
                fixed = {
                    **meta,
                    "sync_status": "failed",
                    "sync_started_at": None,
                    "last_error": meta.get("last_error") or "同步超时，请重试",
                }
                if persist and meta_path:
                    write_link_meta(meta_path, fixed)
                    logger.warning("reconcile feishu link %s: syncing -> failed (timeout)", link_id)
                return fixed
        except ValueError:
            pass

    return meta


def list_all_link_metas(cfg: Settings, project_id: str, *, reconcile: bool = False) -> list[dict[str, Any]]:
    d = feishu_links_dir(cfg, project_id)
    if not d.exists():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(d.glob("*.json")):
        meta = read_link_meta(p)
        if not meta:
            continue
        if reconcile:
            meta = reconcile_stale_sync_meta(cfg, project_id, meta)
        out.append(meta)
    return out


def aggregate_global_sync_status(links: list[dict[str, Any]]) -> str:
    if any(l.get("sync_status") == "syncing" for l in links):
        return "syncing"
    if links and all(l.get("sync_status") == "failed" for l in links):
        return "failed"
    if any(l.get("sync_status") == "failed" for l in links):
        return "failed"
    return "idle"


def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "untitled"


def _guess_single_title(resource: FeishuResource) -> str:
    labels = {
        FeishuResourceType.DOCX: "飞书文档",
        FeishuResourceType.SHEET: "飞书表格",
        FeishuResourceType.BITABLE: "飞书多维表格",
        FeishuResourceType.FOLDER: "飞书文件夹",
        FeishuResourceType.WIKI: "飞书知识库",
    }
    return labels.get(resource.resource_type, "飞书链接")


def _wiki_node_syncable(node: dict) -> bool:
    """wiki 节点是否可同步：有 obj_token 即视为可下载/导出的文件或文档。"""
    return bool(node.get("obj_token"))


def _wiki_node_to_remote_file(node: dict) -> dict:
    return {
        "token": node["obj_token"],
        "name": node.get("title", "untitled"),
        "type": node.get("obj_type", "file"),
        "modified_time": str(node.get("obj_edit_time", "0")),
    }


async def _collect_wiki_nodes_recursive(
    parent_token: str,
    access_token: str,
    depth: int = 0,
) -> list[dict]:
    if depth > WIKI_MAX_DEPTH:
        return []
    children = await feishu_drive.list_wiki_children(parent_token, access_token)
    result: list[dict] = []
    for node in children:
        if _wiki_node_syncable(node):
            result.append(node)
        if node.get("has_child") and node.get("node_token"):
            result.extend(
                await _collect_wiki_nodes_recursive(
                    node["node_token"], access_token, depth + 1
                )
            )
    return result


async def _list_wiki_remote_files(node_token: str, access_token: str) -> list[dict]:
    """列出 wiki 链接节点自身 + 全部子树中可同步的文件。"""
    seen_tokens: set[str] = set()
    remote_files: list[dict] = []

    def _append_node(node: dict) -> None:
        if not _wiki_node_syncable(node):
            return
        token = str(node["obj_token"])
        if token in seen_tokens:
            return
        seen_tokens.add(token)
        remote_files.append(_wiki_node_to_remote_file(node))

    root = await feishu_drive.get_wiki_node(node_token, access_token)
    if root:
        _append_node(root)

    for child in await _collect_wiki_nodes_recursive(node_token, access_token):
        _append_node(child)

    return remote_files


async def _list_remote_files(resource: FeishuResource, access_token: str) -> list[dict]:
    if resource.resource_type == FeishuResourceType.WIKI:
        return await _list_wiki_remote_files(resource.token, access_token)
    if resource.resource_type == FeishuResourceType.FOLDER:
        files = await feishu_drive.list_folder_files(resource.token, access_token)
        return [
            {
                "token": f.get("token", ""),
                "name": f.get("name", "untitled"),
                "type": f.get("type", "file"),
                "modified_time": str(f.get("modified_time", "0")),
            }
            for f in files
            if f.get("token")
        ]
    if resource.resource_type in (
        FeishuResourceType.DOCX,
        FeishuResourceType.SHEET,
        FeishuResourceType.BITABLE,
    ):
        return [
            {
                "token": resource.token,
                "name": _guess_single_title(resource),
                "type": resource.resource_type.value,
                "modified_time": "0",
            }
        ]
    return []


def _estimate_timing(remote_files: list[dict]) -> tuple[int, int, int]:
    native_count = sum(1 for f in remote_files if f.get("type") in NATIVE_TYPES)
    binary_count = len(remote_files) - native_count
    estimated_seconds = int(native_count * 6 + binary_count * 2)
    timeout_seconds = estimated_seconds * 2
    return len(remote_files), estimated_seconds, timeout_seconds


def _manifest_from_remote(remote_files: list[dict]) -> list[dict]:
    return [
        {
            "token": f["token"],
            "name": f.get("name", "untitled"),
            "type": f.get("type", "file"),
        }
        for f in remote_files
        if f.get("token")
    ]


def build_file_items(meta: dict[str, Any]) -> list[dict[str, str]]:
    """根据 file_manifest 与已同步 files 构建 per-file 状态列表。"""
    manifest = meta.get("file_manifest") or []
    synced = meta.get("files") or {}
    link_syncing = meta.get("sync_status") == "syncing"
    items: list[dict[str, str]] = []
    syncing_assigned = False
    for entry in manifest:
        token = str(entry.get("token") or "")
        if not token:
            continue
        if token in synced:
            status = "synced"
        elif link_syncing and not syncing_assigned:
            status = "syncing"
            syncing_assigned = True
        else:
            status = "pending"
        items.append(
            {
                "token": token,
                "name": str(entry.get("name") or "untitled"),
                "type": str(entry.get("type") or "file"),
                "status": status,
            }
        )
    return items


async def _resolve_title(resource: FeishuResource, access_token: str, remote_files: list[dict] | None = None) -> str:
    """按链接类型探测访问权限并解析真实标题。"""
    title = _guess_single_title(resource)
    rtype = resource.resource_type

    if rtype == FeishuResourceType.WIKI:
        root = await feishu_drive.get_wiki_node(resource.token, access_token)
        if root and root.get("title"):
            return str(root["title"])
        if remote_files:
            return str(remote_files[0].get("name") or title)
        return title

    if rtype == FeishuResourceType.FOLDER:
        files = remote_files if remote_files is not None else await feishu_drive.list_folder_files(
            resource.token, access_token
        )
        if files and files[0].get("name"):
            return str(files[0]["name"])
        return title

    if rtype in (FeishuResourceType.DOCX, FeishuResourceType.SHEET, FeishuResourceType.BITABLE):
        doc_title = await feishu_drive.get_single_doc_title(rtype.value, resource.token, access_token)
        return doc_title or title

    return title


async def preview_link(url: str, cfg: Settings, user_token: str) -> str:
    """轻量预览：解析链接并探测访问权限，返回真实标题。

    不递归列 wiki 子节点、不下载文件，供新建项目时快速展示「标题 + 链接」。
    """
    resource = parse_feishu_url(url)
    if resource.resource_type == FeishuResourceType.UNKNOWN:
        raise ValueError(f"unsupported_feishu_url: {url}")
    access_token = await feishu_drive.get_tenant_token(cfg, user_token)
    return await _resolve_title(resource, access_token)


async def prescan_link(
    url: str, cfg: Settings, user_token: str
) -> tuple[FeishuResource, str, int, int, int, list[dict]]:
    resource = parse_feishu_url(url)
    if resource.resource_type == FeishuResourceType.UNKNOWN:
        raise ValueError(f"unsupported_feishu_url: {url}")
    access_token = await feishu_drive.get_tenant_token(cfg, user_token)
    remote_files = await _list_remote_files(resource, access_token)
    title = await _resolve_title(resource, access_token, remote_files)
    estimated_files, estimated_seconds, timeout_seconds = _estimate_timing(remote_files)
    return resource, title, estimated_files, estimated_seconds, timeout_seconds, remote_files


def _local_file_exists(feishu_dir: Path | None, local: dict[str, Any]) -> bool:
    """meta 记录的本地文件在磁盘上是否仍真实存在。feishu_dir 为 None 时跳过该校验。"""
    if feishu_dir is None:
        return True
    name = Path(str(local.get("local_path") or local.get("name") or "")).name
    if not name:
        return False
    return (feishu_dir / name).exists()


def compute_has_diff(
    local_meta: dict[str, Any],
    remote_files: list[dict],
    feishu_dir: Path | None = None,
) -> bool:
    local_files = local_meta.get("files") or {}
    remote_tokens = {f["token"] for f in remote_files if f.get("token")}
    for f in remote_files:
        token = f.get("token")
        if not token:
            continue
        local = local_files.get(token)
        if local is None:
            return True
        if str(f.get("modified_time", "0")) != str(local.get("modified_time", "0")):
            return True
        # 用户在 Next 侧删除了本地文件：远端仍存在则需重新下载恢复
        if not _local_file_exists(feishu_dir, local):
            return True
    for token in local_files:
        if token not in remote_tokens:
            return True
    return False


def _build_name_to_token(cfg: Settings, project_id: str) -> dict[str, str]:
    """读取项目全部链接 meta，构建 filename → token 的全局映射。
    用于判断一个文件名是否已被某个 token 合法占用，
    避免把孤儿磁盘文件（meta 已不引用）误判为冲突。
    """
    name_map: dict[str, str] = {}
    for m in list_all_link_metas(cfg, project_id):
        for tok, info in (m.get("files") or {}).items():
            n = info.get("name")
            if n:
                name_map[n] = tok
    return name_map


def _unique_dest(feishu_dir: Path, name: str, file_token: str, name_to_token: dict[str, str]) -> Path:
    """选择落盘路径，避免跨 token 文件名冲突。

    判断规则：
    - 名字未被任何 token 占用           → 直接使用（即使磁盘有同名孤儿文件，直接覆盖）
    - 名字被当前 file_token 自身占用    → 直接使用（恢复/覆盖自己的文件）
    - 名字被其他 token 占用             → 加 token 前6位后缀避免冲突
    磁盘存在与否不再作为冲突判断依据。
    """
    owner = name_to_token.get(name)
    if owner is not None and owner != file_token:
        stem = Path(name).stem
        suffix = Path(name).suffix
        return feishu_dir / f"{stem}_{file_token[:6]}{suffix}"
    return feishu_dir / name


async def run_feishu_sync_for_link(
    cfg: Settings,
    project_id: str,
    link_id: str,
    *,
    user_token: str,
    force: bool = False,
) -> dict[str, Any]:
    """同步单条链接；更新 feishu_links/{link_id}.json。"""
    async with _link_sync_lock(project_id, link_id):
        return await _run_feishu_sync_for_link_locked(
            cfg, project_id, link_id, user_token=user_token, force=force
        )


async def _run_feishu_sync_for_link_locked(
    cfg: Settings,
    project_id: str,
    link_id: str,
    *,
    user_token: str,
    force: bool = False,
) -> dict[str, Any]:
    meta_path = link_meta_path(cfg, project_id, link_id)
    feishu_dir = feishu_input_dir(cfg, project_id)
    feishu_dir.mkdir(parents=True, exist_ok=True)

    local_meta = read_link_meta(meta_path)
    url = local_meta.get("url", "")
    if not url:
        return {"has_diff": False, "synced_files": [], "error": "missing_url"}

    local_meta["sync_status"] = "syncing"
    local_meta["sync_started_at"] = _now_iso()
    local_meta["last_error"] = None
    write_link_meta(meta_path, local_meta)

    synced: list[str] = []
    new_files: list[str] = []
    updated_files: list[str] = []
    try:
        access_token = await feishu_drive.get_tenant_token(cfg, user_token)
        resource = parse_feishu_url(url)
        if resource.resource_type == FeishuResourceType.UNKNOWN:
            raise ValueError(f"unsupported_feishu_url: {url}")

        remote_files = await _list_remote_files(resource, access_token)
        # 每次同步都用最新 remote 覆盖 manifest，使 status/per-file 列表反映远端新增/删除
        local_meta["file_manifest"] = _manifest_from_remote(remote_files)
        write_link_meta(meta_path, local_meta)

        has_diff = force or compute_has_diff(local_meta, remote_files, feishu_dir)

        if not has_diff and not force:
            local_meta["sync_status"] = "idle"
            local_meta["sync_started_at"] = None
            local_meta["last_synced_at"] = _now_iso()
            write_link_meta(meta_path, local_meta)
            return {"has_diff": False, "synced_files": [], "new_files": [], "updated_files": [], "error": None}

        # 记录同步前已存在的 token 集合，用于区分新增 vs 更新
        existing_tokens: set[str] = set((local_meta.get("files") or {}).keys())

        # 构建全项目 filename->token 映射，用于判断重名冲突
        # 每写完一个文件就更新，确保同一次同步内的多文件也能正确去重
        name_to_token = _build_name_to_token(cfg, project_id)

        for file in remote_files:
            file_token = file.get("token", "")
            if not file_token:
                continue
            file_name = file.get("name", "untitled")
            obj_type = file.get("type", "file")
            remote_mtime = str(file.get("modified_time", "0"))

            local_file = (local_meta.get("files") or {}).get(file_token)
            if not force and local_file:
                # 未变更且本地文件仍存在才跳过；本地被删则重新下载恢复
                if (
                    str(local_file.get("modified_time")) == remote_mtime
                    and _local_file_exists(feishu_dir, local_file)
                ):
                    continue

            if obj_type in NATIVE_TYPES:
                content, ext = await feishu_drive.export_doc(file_token, obj_type, access_token)
                save_name = f"{_safe_filename(Path(file_name).stem)}.{ext}"
            else:
                content = await feishu_drive.download_binary(file_token, access_token)
                save_name = _safe_filename(file_name)

            dest = _unique_dest(feishu_dir, save_name, file_token, name_to_token)

            # 若该 token 之前落盘名与新名不同，删除旧文件防止残留孤儿
            prev_info = (local_meta.get("files") or {}).get(file_token)
            if prev_info and prev_info.get("name") and prev_info["name"] != dest.name:
                old_path = feishu_dir / prev_info["name"]
                if old_path.exists():
                    old_path.unlink()
                    logger.info("removed renamed file: %s -> %s", prev_info["name"], dest.name)

            dest.write_bytes(content)

            local_meta.setdefault("files", {})[file_token] = {
                "name": dest.name,
                "local_path": f"input/feishu/{dest.name}",
                "modified_time": remote_mtime,
                "size": len(content),
            }
            # 写完后立即更新映射，让后续文件能检测到本次已落盘的名字
            name_to_token[dest.name] = file_token
            synced.append(dest.name)
            if file_token in existing_tokens:
                updated_files.append(dest.name)
            else:
                new_files.append(dest.name)
            write_link_meta(meta_path, local_meta)

        local_meta["sync_status"] = "idle"
        local_meta["sync_started_at"] = None
        local_meta["last_synced_at"] = _now_iso()
        local_meta["last_error"] = None
        write_link_meta(meta_path, local_meta)
        return {
            "has_diff": len(synced) > 0,
            "synced_files": synced,
            "new_files": new_files,
            "updated_files": updated_files,
            "error": None,
        }

    except Exception as exc:
        logger.exception("feishu sync failed project=%s link=%s", project_id, link_id)
        local_meta["sync_status"] = "failed"
        local_meta["sync_started_at"] = None
        err = str(exc).strip()
        if not err:
            err = type(exc).__name__
        if "403" in err or "permission" in err.lower():
            local_meta["last_error"] = "permission_denied"
        elif "internal_server_error" in err.lower() or "500:" in err:
            local_meta["last_error"] = "feishu_token_unavailable"
        else:
            local_meta["last_error"] = err
        write_link_meta(meta_path, local_meta)
        return {"has_diff": False, "synced_files": [], "new_files": [], "updated_files": [], "error": local_meta["last_error"]}


async def trigger_sync(
    cfg: Settings,
    project_id: str,
    *,
    user_token: str,
    link_id: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """检测 diff 并同步；返回聚合结果。"""
    metas = list_all_link_metas(cfg, project_id)
    if link_id:
        metas = [m for m in metas if m.get("link_id") == link_id]
    triggered: list[str] = []
    changed_files: list[str] = []
    new_files: list[str] = []
    updated_files: list[str] = []
    failed_links: list[dict[str, str]] = []
    any_diff = False

    for meta in metas:
        lid = meta.get("link_id")
        if not lid:
            continue
        result = await run_feishu_sync_for_link(cfg, project_id, lid, user_token=user_token, force=force)
        triggered.append(lid)
        if result.get("error"):
            failed_links.append({"link_id": lid, "error": str(result["error"])})
        if result.get("has_diff"):
            any_diff = True
        changed_files.extend(result.get("synced_files") or [])
        new_files.extend(result.get("new_files") or [])
        updated_files.extend(result.get("updated_files") or [])

    return {
        "triggered": triggered,
        "has_diff": any_diff,
        "changed_files": changed_files,
        "new_files": new_files,
        "updated_files": updated_files,
        "failed_links": failed_links,
    }


def delete_link_files(cfg: Settings, project_id: str, link_id: str) -> None:
    meta_path = link_meta_path(cfg, project_id, link_id)
    meta = read_link_meta(meta_path)
    feishu_dir = feishu_input_dir(cfg, project_id)
    for info in (meta.get("files") or {}).values():
        local_path = info.get("local_path", "")
        if not local_path:
            continue
        name = Path(local_path).name
        target = feishu_dir / name
        if target.exists():
            try:
                target.unlink()
            except OSError as exc:
                logger.warning("unlink failed %s: %s", target, exc)
    if meta_path.exists():
        meta_path.unlink()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
