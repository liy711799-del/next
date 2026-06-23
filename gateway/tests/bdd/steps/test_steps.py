"""pytest-bdd step definitions for Gateway BDD features."""
from __future__ import annotations

import httpx
import pytest
import respx
from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import IAM_BASE, iam_envelope, make_iam_token
from tests.bdd.feishu_bdd_helpers import (
    FeishuBddMocks,
    REMOTE_WITH_NEW,
    seed_project_feishu_link,
    seed_stuck_feishu_link,
)

scenarios("../features/auth_login.feature")
scenarios("../features/auth_mode.feature")
scenarios("../features/project_members.feature")
scenarios("../features/feishu_oauth.feature")
scenarios("../features/project_crud.feature")
scenarios("../features/project_list.feature")
scenarios("../features/project_access.feature")
scenarios("../features/feishu_sync.feature")
scenarios("../features/user_journey_a.feature")
scenarios("../features/user_journey_b.feature")
scenarios("../features/user_journey_c.feature")
scenarios("../features/user_journey_d.feature")


@pytest.fixture
def context():
    return {}


@pytest.fixture(autouse=True)
def _cleanup_feishu_bdd_mocks(context):
    yield
    mocks = context.get("feishu_mocks")
    if mocks is not None:
        mocks.__exit__(None, None, None)
        context.pop("feishu_mocks", None)


@given("Gateway 运行在 dev 模式")
def gateway_dev(dev_client, context):
    context["client"] = dev_client


@given("Gateway 运行在 prod 模式")
def gateway_prod(prod_client, context):
    context["client"] = prod_client


@given("IAM 登录接口返回有效 token")
def iam_login_ok():
    respx.post(f"{IAM_BASE}/api/v1/auth/login").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({
                "accessToken": make_iam_token(),
                "tokenType": "Bearer",
            }),
        )
    )


@given("IAM 登录接口返回 401")
def iam_login_401():
    respx.post(f"{IAM_BASE}/api/v1/auth/login").mock(
        return_value=httpx.Response(401, json={"code": 401, "msg": "invalid_credentials"})
    )


@given("IAM 服务不可达")
def iam_unreachable():
    respx.post(f"{IAM_BASE}/api/v1/auth/login").mock(side_effect=httpx.ConnectError("down"))


@given("IAM members detail 返回管理员用户")
def iam_member_detail():
    respx.get(f"{IAM_BASE}/api/v1/members/detail").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({
                "memberId": "member-1",
                "account": "alice",
                "tenantRoles": [{"roleId": "4", "roleName": "管理员"}],
            }),
        )
    )


@given("IAM members detail 返回普通用户及 joinedProjects")
def iam_member_detail_with_joined_projects():
    respx.get(f"{IAM_BASE}/api/v1/members/detail").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({
                "memberId": "member-1",
                "account": "alice",
                "tenantRoles": [{"roleId": "5", "roleName": "成员"}],
                "joinedProjects": [
                    {
                        "projectId": "101",
                        "projectName": "项目A",
                        "createdAt": "2026-01-01T00:00:00Z",
                        "projectRoles": [],
                    },
                    {
                        "projectId": "102",
                        "projectName": "项目B",
                        "createdAt": "2026-01-02T00:00:00Z",
                        "projectRoles": [],
                    },
                ],
            }),
        )
    )


@given("IAM members list 返回候选人")
def iam_members_list():
    respx.get(f"{IAM_BASE}/api/v1/members/list").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({
                "list": [{
                    "memberId": "member-2",
                    "account": "bob",
                    "displayName": "Bob",
                    "tenantRoles": [],
                }],
                "total": 1,
            }),
        )
    )


@given("IAM oauth login 返回 authorizeUrl")
def iam_oauth_ok():
    respx.get(f"{IAM_BASE}/api/v1/auth/oauth/feishu/login").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({"authorizeUrl": "https://open.feishu.cn/oauth/authorize?x=1"}),
        )
    )


@given("IAM oauth 服务不可达")
def iam_oauth_down():
    respx.get(f"{IAM_BASE}/api/v1/auth/oauth/feishu/login").mock(
        side_effect=httpx.ConnectError("down")
    )


@when(parsers.parse('用户使用租户 "{tenant_id}" 账密 "{account}" "{password}" 登录'))
def do_login(context, prod_client, tenant_id, account, password):
    client = context.get("client") or prod_client
    context["response"] = client.post(
        "/api/auth/login",
        json={"tenantId": tenant_id, "username": account, "password": password},
    )


@when("用户使用有效 IAM token 访问 /api/auth/me")
def do_me_with_token(context, prod_client, auth_headers):
    client = context.get("client") or prod_client
    context["response"] = client.get("/api/auth/me", headers=auth_headers)


@when("无 token 访问 /api/auth/me")
def do_me_no_token(context):
    client = context["client"]
    context["response"] = client.get("/api/auth/me")


@when(parsers.parse('用户使用有效 IAM token 搜索租户 "{tenant_id}" 成员 keyword "{keyword}"'))
def search_members(context, prod_client, auth_headers, tenant_id, keyword):
    client = context.get("client") or prod_client
    context["response"] = client.get(
        f"/api/v1/tenants/{tenant_id}/users?keyword={keyword}",
        headers=auth_headers,
    )


@when(parsers.parse('无 token 搜索租户 "{tenant_id}" 成员'))
def search_members_no_auth(context, prod_client, tenant_id):
    client = context.get("client") or prod_client
    context["response"] = client.get(f"/api/v1/tenants/{tenant_id}/users")


@when(parsers.parse('请求飞书登录 tenantId "{tenant_id}" callbackUrl "{callback_url}"'))
def feishu_oauth(context, prod_client, tenant_id, callback_url):
    context["response"] = prod_client.get(
        "/api/auth/oauth/feishu/login",
        params={"tenantId": tenant_id, "callbackUrl": callback_url},
    )


@then(parsers.parse("响应状态码为 {status_code:d}"))
def check_status(context, status_code):
    assert context["response"].status_code == status_code


@then("响应包含 access_token")
def check_access_token(context):
    data = context["response"].json()
    assert data.get("access_token")


@then(parsers.parse('响应 user 包含 tenant_id "{tenant_id}"'))
def check_user_tenant(context, tenant_id):
    data = context["response"].json()
    assert data["user"]["tenant_id"] == tenant_id


@then(parsers.parse('响应包含 tenant_id "{tenant_id}"'))
def check_me_tenant(context, tenant_id):
    data = context["response"].json()
    assert data.get("tenant_id") == tenant_id


@then("响应 items 非空")
def check_items(context):
    data = context["response"].json()
    assert len(data.get("items", [])) > 0


@then(parsers.parse('响应项目列表包含 "{name}"'))
def check_project_list_contains(context, name):
    data = context["response"].json()
    names = [p.get("name") for p in data if isinstance(p, dict)]
    assert name in names


@then("IAM 未调用 projects/list")
def iam_not_called_projects_list():
    called = [str(c.request.url) for c in respx.calls]
    assert not any("/api/v1/projects/list" in u for u in called)


@then("IAM 未调用 projects/members/list")
def iam_not_called_project_members_list():
    called = [str(c.request.url) for c in respx.calls]
    assert not any("/api/v1/projects/members/list" in u for u in called)


@then("响应包含 authorize_url")
def check_authorize_url(context):
    data = context["response"].json()
    assert data.get("authorize_url")


@when(parsers.parse('无 token 创建项目 "{name}"'))
def create_project_no_auth(context, prod_client, name):
    client = context.get("client") or prod_client
    context["response"] = client.post("/api/projects", json={"name": name})


@when("用户使用有效 IAM token 获取项目列表")
def list_projects_with_token(context, prod_client, auth_headers):
    client = context.get("client") or prod_client
    context["response"] = client.get("/api/projects?limit=200", headers=auth_headers)


@when(parsers.parse("用户使用有效 IAM token 请求项目 {project_id} 的飞书同步状态"))
def get_feishu_status_with_token(context, prod_client, auth_headers, project_id):
    client = context.get("client") or prod_client
    context["response"] = client.get(
        f"/api/projects/{project_id}/feishu/status",
        headers=auth_headers,
    )


@when(parsers.parse('用户使用有效 IAM token 预览飞书链接 "{url}"'))
def preview_feishu(context, prod_client, auth_headers, url):
    client = context.get("client") or prod_client
    context["response"] = client.post("/api/feishu/preview", json={"url": url}, headers=auth_headers)


@given("飞书 prescan 返回可同步文件列表")
def feishu_prescan_mock(context):
    mocks = FeishuBddMocks()
    mocks.__enter__()
    context["feishu_mocks"] = mocks


@given("IAM 飞书 token 接口可用")
def iam_feishu_token_ok():
    respx.get(f"{IAM_BASE}/api/v1/internal/credentials/feishu/token").mock(
        return_value=httpx.Response(
            200,
            json=iam_envelope({"tenant_access_token": "feishu-tenant-token"}),
        )
    )


@given(parsers.parse("项目 {project_id} 已有飞书链接且本地已同步 2 个文件"))
def seed_feishu_link(prod_settings, project_id):
    seed_project_feishu_link(prod_settings, project_id)


@given(parsers.parse("项目 {project_id} 存在 sync_status 卡在 syncing 但文件已全部落盘的飞书链接"))
def seed_stuck_feishu_link_step(prod_settings, project_id):
    seed_stuck_feishu_link(prod_settings, project_id)


@given("飞书远端列表新增 1 个文件")
def feishu_remote_has_new_file(context):
    old = context.get("feishu_mocks")
    if old is not None:
        old.__exit__(None, None, None)
    mocks = FeishuBddMocks(remote_files=REMOTE_WITH_NEW)
    mocks.__enter__()
    context["feishu_mocks"] = mocks


@when(parsers.parse('用户使用有效 IAM token 为项目 {project_id} 添加飞书链接 "{url}"'))
def add_feishu_link(context, prod_client, auth_headers, project_id, url):
    client = context.get("client") or prod_client
    context["response"] = client.post(
        f"/api/projects/{project_id}/feishu/links",
        json={"url": url},
        headers=auth_headers,
    )


@when(parsers.parse("用户使用有效 IAM token 对项目 {project_id} 触发飞书增量同步 force {force}"))
def trigger_feishu_sync(context, prod_client, auth_headers, project_id, force):
    client = context.get("client") or prod_client
    force_bool = force.strip().lower() == "true"
    context["response"] = client.post(
        f"/api/projects/{project_id}/feishu/sync",
        json={"force": force_bool},
        headers=auth_headers,
    )


@then("响应包含 link_id")
def check_link_id(context):
    data = context["response"].json()
    assert data.get("link_id")


@then("响应 has_diff 为 true")
def check_has_diff_true(context):
    data = context["response"].json()
    assert data.get("has_diff") is True


@then("响应 new_files 数量大于 0")
def check_new_files_nonempty(context):
    data = context["response"].json()
    assert len(data.get("new_files") or []) > 0


@then(parsers.parse('响应飞书链接 sync_status 为 "{status}"'))
def check_link_sync_status(context, status):
    data = context["response"].json()
    links = data.get("links") or []
    assert links, "响应不含飞书链接"
    assert links[0]["sync_status"] == status
