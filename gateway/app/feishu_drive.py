"""飞书 Drive / Wiki API 封装。"""
from __future__ import annotations

import asyncio
import logging

import httpx

from app.config import Settings
from app import iam_api

logger = logging.getLogger(__name__)

FEISHU_BASE = "https://open.feishu.cn"

NATIVE_TYPES = frozenset({"doc", "docx", "sheet", "bitable"})
TYPE_EXT = {"docx": "docx", "doc": "docx", "sheet": "xlsx", "bitable": "xlsx"}
_EXPORT_TYPE_MAP = {
    "docx": ("docx", "docx"),
    "doc": ("docx", "doc"),
    "sheet": ("xlsx", "sheet"),
    "bitable": ("xlsx", "bitable"),
}


class FeishuError(RuntimeError):
    """飞书 API 业务错误（非权限）。"""


class FeishuPermissionError(FeishuError):
    """飞书 API 权限不足。"""


def _is_permission_error(msg: str | None, *, http_status: int | None = None) -> bool:
    if http_status == 403:
        return True
    lower = (msg or "").lower()
    return "permission" in lower or "forbidden" in lower or "无权限" in lower


def _raise_for_feishu_api(code: int, msg: str | None, context: str) -> None:
    """根据飞书 envelope code/msg 抛出结构化异常。"""
    text = f"{context}: {msg or code}"
    if _is_permission_error(msg):
        raise FeishuPermissionError(text)
    raise FeishuError(text)


def _raise_for_http_status(status_code: int, text: str, context: str) -> None:
    if _is_permission_error(text, http_status=status_code):
        raise FeishuPermissionError(f"{context}: {status_code} {text[:200]}")
    raise FeishuError(f"{context}: {status_code} {text[:200]}")


async def get_tenant_token(cfg: Settings, user_token: str) -> str:
    return await iam_api.iam_get_feishu_token(cfg, user_token)


async def list_folder_files(folder_token: str, access_token: str) -> list[dict]:
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "folder_token": folder_token,
        "order_by": "EditedTime",
        "direction": "DESC",
        "page_size": 200,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{FEISHU_BASE}/open-apis/drive/v1/files",
            headers=headers,
            params=params,
        )
    body = resp.json()
    if body.get("code") != 0:
        _raise_for_feishu_api(int(body.get("code") or -1), str(body.get("msg") or ""), "feishu_list_files_failed")
    return body.get("data", {}).get("files", []) or []


async def get_wiki_node(node_token: str, access_token: str) -> dict | None:
    """获取 wiki 节点自身信息（含 obj_token / obj_type / title）。"""
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{FEISHU_BASE}/open-apis/wiki/v2/spaces/get_node",
            headers=headers,
            params={"token": node_token},
        )
    body = resp.json()
    if body.get("code") != 0:
        _raise_for_feishu_api(
            int(body.get("code") or -1), str(body.get("msg") or ""), "feishu_get_wiki_node_failed"
        )
    node = body.get("data", {}).get("node")
    return node if isinstance(node, dict) else None


async def list_wiki_children(parent_node_token: str, access_token: str) -> list[dict]:
    headers = {"Authorization": f"Bearer {access_token}"}
    items: list[dict] = []
    page_token: str | None = None
    async with httpx.AsyncClient(timeout=15.0) as client:
        while True:
            params: dict[str, str | int] = {
                "parent_node_token": parent_node_token,
                "page_size": 50,
            }
            if page_token:
                params["page_token"] = page_token
            resp = await client.get(
                f"{FEISHU_BASE}/open-apis/wiki/v2/spaces/my_library/nodes",
                headers=headers,
                params=params,
            )
            body = resp.json()
            if body.get("code") != 0:
                _raise_for_feishu_api(
                    int(body.get("code") or -1), str(body.get("msg") or ""), "feishu_list_wiki_failed"
                )
            data = body.get("data") or {}
            items.extend(data.get("items") or [])
            page_token = data.get("page_token") or None
            if not page_token:
                break
    return items


async def get_single_doc_title(resource_type: str, token: str, access_token: str) -> str:
    """轻量 GET 单文档元数据：校验访问权限并返回真实标题。"""
    headers = {"Authorization": f"Bearer {access_token}"}
    if resource_type == "docx":
        url = f"{FEISHU_BASE}/open-apis/docx/v1/documents/{token}"
        title_path = ("document", "title")
    elif resource_type == "sheet":
        url = f"{FEISHU_BASE}/open-apis/sheets/v3/spreadsheets/{token}"
        title_path = ("spreadsheet", "title")
    elif resource_type == "bitable":
        url = f"{FEISHU_BASE}/open-apis/bitable/v1/apps/{token}"
        title_path = ("app", "name")
    else:
        raise FeishuError(f"unsupported_single_doc_type: {resource_type}")

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, headers=headers)
    body = resp.json()
    if body.get("code") != 0:
        _raise_for_feishu_api(
            int(body.get("code") or -1), str(body.get("msg") or ""), f"feishu_get_{resource_type}_meta_failed"
        )
    data = body.get("data") or {}
    node = data.get(title_path[0]) or {}
    if isinstance(node, dict):
        title = node.get(title_path[1])
        if title:
            return str(title)
    return ""


async def download_binary(file_token: str, access_token: str) -> bytes:
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        resp = await client.get(
            f"{FEISHU_BASE}/open-apis/drive/v1/files/{file_token}/download",
            headers=headers,
        )
    if not resp.is_success:
        _raise_for_http_status(resp.status_code, resp.text, "feishu_download_failed")
    return resp.content


async def export_doc(obj_token: str, obj_type: str, access_token: str) -> tuple[bytes, str]:
    headers = {"Authorization": f"Bearer {access_token}"}
    file_extension, src_type = _EXPORT_TYPE_MAP.get(obj_type, ("docx", obj_type))

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{FEISHU_BASE}/open-apis/drive/v1/export_tasks",
            headers=headers,
            json={"file_extension": file_extension, "token": obj_token, "type": src_type},
        )
    body = resp.json()
    if body.get("code") != 0:
        _raise_for_feishu_api(
            int(body.get("code") or -1), str(body.get("msg") or ""), "feishu_export_submit_failed"
        )

    ticket = body["data"]["ticket"]
    file_token_exported: str | None = None
    for _ in range(20):
        await asyncio.sleep(2)
        async with httpx.AsyncClient(timeout=10.0) as client:
            poll = await client.get(
                f"{FEISHU_BASE}/open-apis/drive/v1/export_tasks/{ticket}",
                headers=headers,
                params={"token": obj_token},
            )
        poll_body = poll.json()
        if poll_body.get("code") != 0:
            _raise_for_feishu_api(
                int(poll_body.get("code") or -1),
                str(poll_body.get("msg") or ""),
                "feishu_export_poll_failed",
            )
        result = poll_body.get("data", {}).get("result", {})
        status = result.get("job_status")
        if status == 0:
            file_token_exported = result["file_token"]
            break
        if status not in (1, 2):
            raise FeishuError(f"feishu_export_failed: {result}")

    if not file_token_exported:
        raise FeishuError("feishu_export_timeout")

    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        dr = await client.get(
            f"{FEISHU_BASE}/open-apis/drive/v1/export_tasks/file/{file_token_exported}/download",
            headers=headers,
        )
    if not dr.is_success:
        _raise_for_http_status(dr.status_code, dr.text, "feishu_export_download_failed")
    return dr.content, file_extension
