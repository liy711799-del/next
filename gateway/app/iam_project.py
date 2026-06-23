"""IAM project lifecycle helpers (create rollback / delete chain)."""
from __future__ import annotations

import logging

from . import iam_api
from .config import Settings

logger = logging.getLogger(__name__)


async def rollback_iam_created_project(
    settings: Settings,
    token: str,
    tenant_id: str,
    project_id: str,
    owner_member_id: str,
    role_id: str | None,
) -> None:
    """创建项目失败时的 IAM 回收顺序：移出成员 → 删项目级角色 → 删项目。"""
    if owner_member_id:
        try:
            await iam_api.iam_remove_project_member(
                settings, token, project_id=project_id, member_id=owner_member_id
            )
        except Exception as e:
            logger.warning("rollback: remove project member failed pid=%s: %s", project_id, e)
    if role_id:
        try:
            await iam_api.iam_delete_role(settings, token, role_id=role_id)
        except Exception as e:
            logger.warning("rollback: delete role failed pid=%s: %s", project_id, e)
    else:
        try:
            await delete_iam_project_roles_for_project(settings, token, tenant_id, project_id)
        except Exception as e:
            logger.warning("rollback: delete project roles failed pid=%s: %s", project_id, e)
    try:
        await iam_api.iam_delete_project(settings, token, project_id=project_id)
    except Exception as e:
        logger.warning("rollback: delete project failed pid=%s: %s", project_id, e)


async def delete_iam_project_roles_for_project(
    settings: Settings, token: str, tenant_id: str, project_id: str
) -> None:
    page = 1
    page_size = 100
    while True:
        rdata = await iam_api.iam_list_roles(
            settings, token, tenant_id=tenant_id, role_level="PROJECT", page=page, page_size=page_size
        )
        batch = rdata.get("list") or []
        for role in batch:
            rid = str(role.get("roleId") or "")
            rpid = role.get("projectId")
            rpid_str = str(rpid) if rpid is not None else ""
            if rpid_str == str(project_id) and rid:
                try:
                    await iam_api.iam_delete_role(settings, token, role_id=rid)
                except Exception as e:
                    logger.warning("delete roles: failed roleId=%s: %s", rid, e)
        total = int(rdata.get("total") or 0)
        if page * page_size >= total:
            break
        page += 1


async def delete_iam_project_full_chain(
    settings: Settings, token: str, tenant_id: str, project_id: str
) -> None:
    """删除项目前在 IAM 侧：移出所有成员 → 删除项目级角色 → 删除项目。"""
    data = await iam_api.iam_list_project_members(settings, token, project_id)
    for m in data.get("list") or []:
        mid = str(m.get("memberId") or "")
        if not mid:
            continue
        try:
            await iam_api.iam_remove_project_member(settings, token, project_id=project_id, member_id=mid)
        except Exception as e:
            logger.warning("delete project: remove member %s err=%s", mid, e)
    await delete_iam_project_roles_for_project(settings, token, tenant_id, project_id)
    await iam_api.iam_delete_project(settings, token, project_id=project_id)
