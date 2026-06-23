"""Gateway deps 鉴权单测。

next-legacy 的项目成员判定改用 IAM members/detail.joinedProjects（不再拉
projects/members/list + project/detail），本测试按该架构编写，覆盖：
token 过期、租户管理员识别、项目成员/管理员判定、joinedProjects 结构异常 502。
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from fastapi import HTTPException

from app.config import Settings
from app.deps import (
    get_current_user_from_token,
    require_project_access,
    require_project_admin,
    user_has_project_access,
)
from app.models import AuthUserPublic

SECRET = "unit-test-jwt-secret-key-32bytes!"


def _cfg() -> Settings:
    return Settings(
        app_env="prod",
        iam_jwt_secret_key=SECRET,
        iam_jwt_algorithm="HS256",
        iam_base_url="http://iam.test",
    )


def _access_token(*, sub: str = "7", tenant_id: str = "1", exp_hours: int = 1) -> str:
    now = datetime.now(tz=UTC)
    payload = {
        "sub": sub,
        "tenant_id": tenant_id,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=exp_hours)).timestamp()),
    }
    return jwt.encode(payload, SECRET, algorithm="HS256")


def _member(*, is_admin: bool = False) -> AuthUserPublic:
    return AuthUserPublic(
        id="7",
        username="alice",
        is_admin=is_admin,
        tenant_id="1",
        account_id="7",
        account_role="admin" if is_admin else "member",
        raw_token="tok",
    )


def _detail_with_project(
    project_id: str, *, project_roles: list | None = None
) -> dict:
    return {
        "account": "alice",
        "tenantRoles": [{"roleId": "5"}],
        "joinedProjects": [
            {
                "projectId": project_id,
                "projectName": "某项目",
                "projectRoles": project_roles if project_roles is not None else [],
            }
        ],
    }


async def test_expired_token_401():
    tok = _access_token(exp_hours=-1)
    with pytest.raises(HTTPException) as ctx:
        await get_current_user_from_token(tok, cfg=_cfg())
    assert ctx.value.status_code == 401


async def test_member_detail_builds_admin():
    tok = _access_token(sub="7", tenant_id="1")
    detail = {"account": "alice", "tenantRoles": [{"roleId": "4"}], "joinedProjects": []}
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        u = await get_current_user_from_token(tok, cfg=_cfg())
    assert u.id == "7"
    assert u.username == "alice"
    assert u.is_admin is True
    assert u.account_role == "admin"


async def test_member_detail_plain_member_not_admin():
    tok = _access_token(sub="7", tenant_id="1")
    detail = {"account": "alice", "tenantRoles": [{"roleId": "5"}], "joinedProjects": []}
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        u = await get_current_user_from_token(tok, cfg=_cfg())
    assert u.is_admin is False
    assert u.account_role == "member"


async def test_require_project_access_member_ok():
    u = _member()
    detail = _detail_with_project("201", project_roles=[{"roleName": "巡检员", "roleId": "9"}])
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        await require_project_access("201", u, _cfg())


async def test_require_project_access_forbidden_when_not_joined():
    u = _member()
    detail = _detail_with_project("999", project_roles=[])  # joined 仅 999，访问 203
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        with pytest.raises(HTTPException) as ctx:
            await require_project_access("203", u, _cfg())
    assert ctx.value.status_code == 403


async def test_require_project_admin_by_role_name_contains_admin():
    u = _member()
    detail = _detail_with_project(
        "202", project_roles=[{"roleName": "某项目项目的管理员", "roleId": "11"}]
    )
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        await require_project_admin("202", u, _cfg())


async def test_require_project_admin_forbidden_plain_member():
    u = _member()
    detail = _detail_with_project("202", project_roles=[{"roleName": "巡检员", "roleId": "9"}])
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        with pytest.raises(HTTPException) as ctx:
            await require_project_admin("202", u, _cfg())
    assert ctx.value.status_code == 403


async def test_project_roles_invalid_type_502():
    u = _member()
    detail = {
        "account": "alice",
        "tenantRoles": [{"roleId": "5"}],
        "joinedProjects": [
            {"projectId": "201", "projectName": "某项目", "projectRoles": "not-a-list"}
        ],
    }
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        with pytest.raises(HTTPException) as ctx:
            await require_project_access("201", u, _cfg())
    assert ctx.value.status_code == 502


async def test_user_has_project_access_admin_short_circuit():
    u = _member(is_admin=True)
    # 管理员短路：不应触发任何 IAM 调用
    with patch(
        "app.deps.iam_api.iam_member_detail",
        new=AsyncMock(side_effect=AssertionError("should not be called")),
    ):
        ok = await user_has_project_access("999", u, _cfg())
    assert ok is True


async def test_user_has_project_access_member_true():
    u = _member()
    detail = _detail_with_project("201", project_roles=[{"roleId": "9", "roleName": "x"}])
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        ok = await user_has_project_access("201", u, _cfg())
    assert ok is True


async def test_user_has_project_access_not_member_false():
    u = _member()
    detail = _detail_with_project("999")
    with patch("app.deps.iam_api.iam_member_detail", new=AsyncMock(return_value=detail)):
        ok = await user_has_project_access("203", u, _cfg())
    assert ok is False
