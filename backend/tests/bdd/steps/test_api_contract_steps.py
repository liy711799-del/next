"""pytest-bdd steps for api_contract.feature."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

from app.db.connection import open_connection, project_initializer
from app.main import app

scenarios("../features/api_contract.feature")

PROJECT_ID = "proj-api-bdd"


@pytest.fixture
def context():
    return {}


@pytest.fixture
def bdd_env(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    data_root.mkdir()

    monkeypatch.setenv("ATOMS_DATA_ROOT", str(data_root))
    monkeypatch.setattr("app.main._verify_project_access", lambda *a, **k: None)
    monkeypatch.setattr("app.main.ensure_workspace_layout", lambda pid: None)

    def _resolve(project_id: str, input_path: str) -> Path:
        ws = data_root / "projects" / project_id / "workspace"
        return ws / str(input_path).lstrip("/")

    def _prefect_root(pid: str) -> Path:
        return data_root / "projects" / pid / "prefect_workspace"

    monkeypatch.setattr("app.main.resolve_path", _resolve)
    monkeypatch.setattr("app.main.prefect_workspace_root", _prefect_root)
    monkeypatch.setattr("app.workspace.paths.prefect_workspace_root", _prefect_root)

    return {"client": TestClient(app), "data_root": data_root}


@given("backend 已启动且项目目录已初始化")
def init_project(bdd_env, context):
    context["client"] = bdd_env["client"]
    context["data_root"] = bdd_env["data_root"]
    project_initializer.ensure_initialized(PROJECT_ID)


@when("带 X-Owner-Id 请求 POST runs")
def post_run_with_owner(context):
    resp = context["client"].post(
        f"/api/projects/{PROJECT_ID}/runs",
        json={"name": "bdd-run"},
        headers={"X-Owner-Id": "user-bdd-001", "X-Project-Id": PROJECT_ID},
    )
    context["resp"] = resp


@then("project.db 中 owner 被写入")
def assert_owner_written(context):
    assert context["resp"].status_code == 200
    con = open_connection(PROJECT_ID)
    try:
        row = con.execute(
            "SELECT owner_id FROM projects WHERE id = ?", (PROJECT_ID,)
        ).fetchone()
        assert row is not None
        assert row["owner_id"] == "user-bdd-001"
    finally:
        con.close()


@given("项目 prefect_workspace 有产物")
def seed_prefect_artifacts(bdd_env, context):
    context["client"] = bdd_env["client"]
    pw = bdd_env["data_root"] / "projects" / PROJECT_ID / "prefect_workspace" / "job-001"
    pw.mkdir(parents=True)
    (pw / "metrics.json").write_text('{"accuracy": 0.95}', encoding="utf-8")


@when("GET prefect-files/tree")
def get_prefect_tree(context):
    context["tree_resp"] = context["client"].get(
        f"/api/projects/{PROJECT_ID}/prefect-files/tree",
        headers={"X-Project-Id": PROJECT_ID},
    )


@then("返回非空树")
def assert_non_empty_tree(context):
    resp = context["tree_resp"]
    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "dir"
    children = body.get("children") or []
    assert len(children) >= 1


@given("工作区存在测试文件")
def seed_workspace_file(bdd_env, context):
    context["client"] = bdd_env["client"]
    ws = bdd_env["data_root"] / "projects" / PROJECT_ID / "workspace"
    ws.mkdir(parents=True)
    (ws / "hello.txt").write_text("download-me", encoding="utf-8")


@when("GET files/download")
def get_files_download(context):
    context["dl_resp"] = context["client"].get(
        f"/api/projects/{PROJECT_ID}/files/download",
        params={"path": "/hello.txt"},
        headers={"X-Project-Id": PROJECT_ID},
    )


@then("响应为 attachment 且含文件内容")
def assert_download(context):
    resp = context["dl_resp"]
    assert resp.status_code == 200
    assert "attachment" in resp.headers.get("content-disposition", "").lower()
    assert resp.content == b"download-me"
