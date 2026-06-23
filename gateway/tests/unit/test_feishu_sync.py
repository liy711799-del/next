"""feishu_sync 单元测试（从 Atoms-next 迁入，接口已与 next-legacy 对齐）。"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.config import Settings
from app.feishu_sync import (
    FeishuResourceType,
    _collect_wiki_nodes_recursive,
    _estimate_timing,
    build_file_items,
    compute_has_diff,
    parse_feishu_url,
    read_link_meta,
    run_feishu_sync_for_link,
    write_link_meta,
)


def test_parse_feishu_url_wiki():
    r = parse_feishu_url("https://alignbase.feishu.cn/wiki/Abc123")
    assert r.resource_type == FeishuResourceType.WIKI
    assert r.token == "Abc123"


def test_parse_feishu_url_folder():
    r = parse_feishu_url("https://x.feishu.cn/drive/folder/Fold99")
    assert r.resource_type == FeishuResourceType.FOLDER


def test_parse_feishu_url_docx_sheet_bitable():
    assert parse_feishu_url("https://x.feishu.cn/docx/D1").resource_type == FeishuResourceType.DOCX
    assert parse_feishu_url("https://x.feishu.cn/sheets/S1").resource_type == FeishuResourceType.SHEET
    assert parse_feishu_url("https://x.feishu.cn/base/B1").resource_type == FeishuResourceType.BITABLE


def test_parse_feishu_url_unknown():
    assert parse_feishu_url("https://example.com/foo").resource_type == FeishuResourceType.UNKNOWN


def test_estimate_timing():
    files = [{"type": "docx"}, {"type": "file"}]
    n, est, timeout = _estimate_timing(files)
    assert n == 2
    assert est == 8
    assert timeout == 16


def test_compute_has_diff_new_file():
    local = {"files": {}}
    remote = [{"token": "t1", "modified_time": "1"}]
    assert compute_has_diff(local, remote) is True


def test_compute_has_diff_modified():
    local = {"files": {"t1": {"modified_time": "1"}}}
    remote = [{"token": "t1", "modified_time": "2"}]
    assert compute_has_diff(local, remote) is True


def test_compute_has_diff_no_change():
    local = {"files": {"t1": {"modified_time": "1"}}}
    remote = [{"token": "t1", "modified_time": "1"}]
    assert compute_has_diff(local, remote) is False


def test_compute_has_diff_local_file_missing(tmp_path: Path):
    """用户在 Next 删除本地文件后，应判定为需重新下载恢复。"""
    feishu_dir = tmp_path
    local = {
        "files": {
            "t1": {
                "modified_time": "1",
                "local_path": "input/feishu/a.docx",
                "name": "a.docx",
            }
        }
    }
    remote = [{"token": "t1", "modified_time": "1"}]
    # 磁盘上文件不存在 → 需要恢复
    assert compute_has_diff(local, remote, feishu_dir) is True
    # 文件存在且未变更 → 无 diff
    (feishu_dir / "a.docx").write_bytes(b"x")
    assert compute_has_diff(local, remote, feishu_dir) is False


def test_build_file_items_reflects_sync_progress():
    meta = {
        "sync_status": "syncing",
        "file_manifest": [
            {"token": "t1", "name": "父文档", "type": "docx"},
            {"token": "t2", "name": "附件.pdf", "type": "file"},
            {"token": "t3", "name": "说明", "type": "docx"},
        ],
        "files": {"t1": {"name": "父文档.docx"}},
    }
    items = build_file_items(meta)
    assert [i["status"] for i in items] == ["synced", "syncing", "pending"]
    assert items[1]["name"] == "附件.pdf"


def test_link_meta_read_write(tmp_path: Path):
    p = tmp_path / "lk_001.json"
    write_link_meta(p, {"link_id": "lk_001", "sync_status": "idle"})
    assert read_link_meta(p)["link_id"] == "lk_001"


def test_write_link_meta_atomic_no_tmp_leftover(tmp_path: Path):
    p = tmp_path / "lk_atomic.json"
    payload = {"link_id": "lk_atomic", "sync_status": "syncing", "files": {"t1": {"name": "a.docx"}}}
    write_link_meta(p, payload)
    assert read_link_meta(p) == payload
    assert p.exists()
    assert list(tmp_path.glob(".*.tmp")) == []


def test_read_link_meta_corrupt_renames_and_returns_empty(tmp_path: Path):
    p = tmp_path / "lk_bad.json"
    p.write_text('{"link_id": "lk_bad", "url": "https://x.feishu.cn/docx/X", invalid', encoding="utf-8")
    assert read_link_meta(p) == {}
    assert not p.exists()
    corrupt = tmp_path / "lk_bad.json.corrupt"
    assert corrupt.exists()
    assert "invalid" in corrupt.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_collect_wiki_nodes_recursive_depth_limit():
    with patch(
        "app.feishu_sync.feishu_drive.list_wiki_children",
        new_callable=AsyncMock,
        return_value=[{"node_token": "n1", "has_child": True, "obj_type": "docx", "obj_token": "o1", "title": "T"}],
    ) as mock_list:
        nodes = await _collect_wiki_nodes_recursive("root", "tok", depth=6)
    assert mock_list.call_count == 0
    assert nodes == []


@pytest.mark.asyncio
async def test_collect_wiki_nodes_includes_file_type():
    children = [
        {"node_token": "n1", "has_child": False, "obj_type": "file", "obj_token": "f1", "title": "a.pdf"},
        {"node_token": "n2", "has_child": False, "obj_type": "docx", "obj_token": "d1", "title": "Doc"},
    ]
    with patch(
        "app.feishu_sync.feishu_drive.list_wiki_children",
        new_callable=AsyncMock,
        return_value=children,
    ):
        nodes = await _collect_wiki_nodes_recursive("root", "tok")
    assert len(nodes) == 2
    assert {n["obj_token"] for n in nodes} == {"f1", "d1"}


@pytest.mark.asyncio
async def test_list_wiki_remote_files_includes_root_and_children():
    from app.feishu_sync import _list_wiki_remote_files

    root = {
        "node_token": "root",
        "title": "父文档",
        "obj_type": "docx",
        "obj_token": "root-doc",
        "obj_edit_time": "1",
    }
    children = [
        {"node_token": "c1", "has_child": False, "obj_type": "file", "obj_token": "f1", "title": "x.pdf", "obj_edit_time": "2"},
    ]
    with patch("app.feishu_sync.feishu_drive.get_wiki_node", new_callable=AsyncMock, return_value=root):
        with patch(
            "app.feishu_sync.feishu_drive.list_wiki_children",
            new_callable=AsyncMock,
            return_value=children,
        ):
            files = await _list_wiki_remote_files("root", "tok")
    assert len(files) == 2
    assert files[0]["token"] == "root-doc"
    assert files[1]["token"] == "f1"


@pytest.mark.asyncio
async def test_run_feishu_sync_for_link_writes_binary_file(tmp_path: Path):
    cfg = Settings()
    cfg.data_root = str(tmp_path)
    project_id = "proj3"
    link_id = "lk_bin"
    meta_path = tmp_path / "projects" / project_id / "feishu_links" / f"{link_id}.json"
    write_link_meta(
        meta_path,
        {
            "link_id": link_id,
            "url": "https://x.feishu.cn/wiki/WikiRoot",
            "sync_status": "idle",
            "files": {},
        },
    )
    remote = [{"token": "filetok", "name": "report.pdf", "type": "file", "modified_time": "100"}]

    with patch("app.feishu_sync.feishu_drive.get_tenant_token", new_callable=AsyncMock, return_value="t-access"):
        with patch("app.feishu_sync._list_remote_files", new_callable=AsyncMock, return_value=remote):
            with patch(
                "app.feishu_sync.feishu_drive.download_binary",
                new_callable=AsyncMock,
                return_value=b"pdf-bytes",
            ):
                result = await run_feishu_sync_for_link(cfg, project_id, link_id, user_token="t-user-jwt", force=True)

    assert result["error"] is None
    assert result["synced_files"] == ["report.pdf"]
    out_file = tmp_path / "projects" / project_id / "workspace" / "input" / "feishu" / "report.pdf"
    assert out_file.read_bytes() == b"pdf-bytes"


@pytest.mark.asyncio
async def test_run_feishu_sync_for_link_writes_files(tmp_path: Path):
    cfg = Settings()
    cfg.data_root = str(tmp_path)
    project_id = "proj1"
    link_id = "lk_test"
    meta_path = tmp_path / "projects" / project_id / "feishu_links" / f"{link_id}.json"
    write_link_meta(
        meta_path,
        {
            "link_id": link_id,
            "url": "https://x.feishu.cn/docx/DocToken1",
            "sync_status": "idle",
            "files": {},
        },
    )

    remote = [
        {"token": "DocToken1", "name": "说明", "type": "docx", "modified_time": "100"},
    ]

    with patch("app.feishu_sync.feishu_drive.get_tenant_token", new_callable=AsyncMock, return_value="t-access"):
        with patch("app.feishu_sync._list_remote_files", new_callable=AsyncMock, return_value=remote):
            with patch(
                "app.feishu_sync.feishu_drive.export_doc",
                new_callable=AsyncMock,
                return_value=(b"content", "docx"),
            ):
                result = await run_feishu_sync_for_link(cfg, project_id, link_id, user_token="t-user-jwt", force=True)

    assert result["error"] is None
    assert len(result["synced_files"]) == 1
    meta = read_link_meta(meta_path)
    assert meta["sync_status"] == "idle"
    assert "DocToken1" in meta["files"]
    out_file = tmp_path / "projects" / project_id / "workspace" / "input" / "feishu"
    assert any(out_file.iterdir())


@pytest.mark.asyncio
async def test_run_feishu_sync_failed_writes_status(tmp_path: Path):
    cfg = Settings()
    cfg.data_root = str(tmp_path)
    project_id = "proj2"
    link_id = "lk_fail"
    meta_path = tmp_path / "projects" / project_id / "feishu_links" / f"{link_id}.json"
    write_link_meta(meta_path, {"link_id": link_id, "url": "https://x.feishu.cn/docx/X", "files": {}})

    with patch("app.feishu_sync.feishu_drive.get_tenant_token", new_callable=AsyncMock, side_effect=RuntimeError("403 denied")):
        result = await run_feishu_sync_for_link(cfg, project_id, link_id, user_token="t-user-jwt", force=True)

    assert result["error"]
    meta = read_link_meta(meta_path)
    assert meta["sync_status"] == "failed"


@pytest.mark.asyncio
async def test_preview_link_docx_permission_denied():
    from app import feishu_drive
    from app.feishu_sync import preview_link

    cfg = Settings()
    with patch("app.feishu_sync.feishu_drive.get_tenant_token", new_callable=AsyncMock, return_value="t-access"):
        with patch(
            "app.feishu_sync.feishu_drive.get_single_doc_title",
            new_callable=AsyncMock,
            side_effect=feishu_drive.FeishuPermissionError("permission denied"),
        ):
            with pytest.raises(feishu_drive.FeishuPermissionError):
                await preview_link("https://x.feishu.cn/docx/DocTok1", cfg, "jwt")


@pytest.mark.asyncio
async def test_prescan_link_docx_resolves_title():
    from app.feishu_sync import prescan_link

    cfg = Settings()
    with patch("app.feishu_sync.feishu_drive.get_tenant_token", new_callable=AsyncMock, return_value="t-access"):
        with patch(
            "app.feishu_sync.feishu_drive.get_single_doc_title",
            new_callable=AsyncMock,
            return_value="真实标题",
        ):
            _resource, title, est_files, _est, _timeout, remote = await prescan_link(
                "https://x.feishu.cn/docx/DocTok1", cfg, "jwt"
            )
    assert title == "真实标题"
    assert est_files == 1
    assert remote[0]["token"] == "DocTok1"
