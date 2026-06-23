"""IAM 租户/项目角色判定 — 语义对齐 admin-biz-service-mvp internal/constants + converter/iam_role.go。

IAM members/detail 的 tenantRoles 可能是 roleId（\"1\"–\"5\"）、英文 roleName 或中文展示名。
项目级管理员：Gateway 创建项目时在 IAM 登记的项目级角色名固定为
`project_admin_role_name(projectName)`（见 `3. API文档.md` §2.3.6 与 Gateway `create_project`）。
鉴权时仅以 IAM `projects/members/list` 返回的 `roleName` 与该期望值**完全一致**为准（并严格校验文档列出的 `roleId`/`roleName` 结构）。
"""

from __future__ import annotations

# 与 MVP constants.IAMRoleID* 一致（字符串）
IAM_ROLE_ID_ROOT = "1"
IAM_ROLE_ID_SYS_OWNER = "2"
IAM_ROLE_ID_OWNER = "3"
IAM_ROLE_ID_ADMIN = "4"
IAM_ROLE_ID_MEMBER = "5"

TENANT_ROLE_ROOT = "root"
TENANT_ROLE_SYS_OWNER = "sys_owner"
TENANT_ROLE_OWNER = "owner"
TENANT_ROLE_ADMIN = "admin"
TENANT_ROLE_MEMBER = "member"

# Gateway 侧「可管理租户/项目（require_admin）」的租户角色集合（规范化后）
ADMIN_MVP_ROLES = frozenset({TENANT_ROLE_ROOT, TENANT_ROLE_SYS_OWNER, TENANT_ROLE_OWNER, TENANT_ROLE_ADMIN})


def _id_to_mvp(role_id: str) -> str:
    return {
        IAM_ROLE_ID_ROOT: TENANT_ROLE_ROOT,
        IAM_ROLE_ID_SYS_OWNER: TENANT_ROLE_SYS_OWNER,
        IAM_ROLE_ID_OWNER: TENANT_ROLE_OWNER,
        IAM_ROLE_ID_ADMIN: TENANT_ROLE_ADMIN,
        IAM_ROLE_ID_MEMBER: TENANT_ROLE_MEMBER,
    }.get(role_id.strip(), TENANT_ROLE_MEMBER)


def tenant_role_tokens_from_iam(tenant_roles_raw: list) -> list[str]:
    """从 IAM members/detail 的 tenantRoles 提取 roleId / roleName（对齐 admin-biz TenantRoleNames + roleId）。"""
    tokens: list[str] = []
    for r in tenant_roles_raw or []:
        if isinstance(r, dict):
            rid = str(r.get("roleId") or "").strip()
            rname = str(r.get("roleName") or "").strip()
            if rid:
                tokens.append(rid)
            if rname:
                tokens.append(rname)
        elif r is not None:
            s = str(r).strip()
            if s:
                tokens.append(s)
    return tokens


def single_tenant_role_token_to_mvp(s: str) -> str:
    """将 IAM 返回的一条角色 token 规范为小写 MVP 角色名（root/sys_owner/owner/admin/member）。"""
    t = (s or "").strip()
    if not t:
        return ""
    if t.isdigit():
        return _id_to_mvp(t)
    ls = t.lower()
    if ls in (TENANT_ROLE_ROOT, TENANT_ROLE_SYS_OWNER, TENANT_ROLE_OWNER, TENANT_ROLE_ADMIN, TENANT_ROLE_MEMBER, "viewer"):
        return ls
    if "根" in t:
        return TENANT_ROLE_ROOT
    if "系统负责人" in t:
        return TENANT_ROLE_SYS_OWNER
    if "所有者" in t:
        return TENANT_ROLE_OWNER
    if "管理员" in t:
        return TENANT_ROLE_ADMIN
    if "成员" in t or "只读" in t:
        return TENANT_ROLE_MEMBER
    # 其它英文：尽量映射到 member
    return TENANT_ROLE_MEMBER


def _mvp_role_sort_weight(mvp: str) -> int:
    m = (mvp or "").lower().strip()
    return {
        TENANT_ROLE_ROOT: 100,
        TENANT_ROLE_SYS_OWNER: 90,
        TENANT_ROLE_OWNER: 80,
        TENANT_ROLE_ADMIN: 50,
        TENANT_ROLE_MEMBER: 10,
        "viewer": 10,
    }.get(mvp, 0)


def tenant_roles_to_best_mvp_string(tenant_roles: list[str]) -> str | None:
    """多条 tenantRoles 中取权限最高的一条，作为 account_role 展示/存储。"""
    if not tenant_roles:
        return None
    best = ""
    best_w = -1
    for r in tenant_roles:
        mvp = single_tenant_role_token_to_mvp(r)
        if not mvp:
            continue
        w = _mvp_role_sort_weight(mvp)
        if w > best_w:
            best_w = w
            best = mvp
    return best or None


def is_tenant_admin_for_gateway(tenant_roles: list[str]) -> bool:
    """是否具备 Gateway require_admin（创建项目等租户级管理）。"""
    for r in tenant_roles or []:
        mvp = single_tenant_role_token_to_mvp(r)
        if mvp in ADMIN_MVP_ROLES:
            return True
    return False


def project_admin_role_name(project_name: str) -> str:
    return f"{project_name}项目的管理员"


def project_admin_role_description(project_name: str) -> str:
    return f"{project_name} 项目管理员角色"


def is_iam_project_admin_role(role: dict, project_id: str) -> bool:
    """与 admin-biz-service-mvp middleware.isIAMProjectAdminRole 一致。"""
    if not isinstance(role, dict):
        return False
    pid = str(role.get("projectId") or role.get("projectID") or "").strip()
    if pid and pid != str(project_id):
        return False
    return "管理员" in str(role.get("roleName") or "")
