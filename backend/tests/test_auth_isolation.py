from __future__ import annotations

import time
import uuid

import pytest
import requests

from tests.auth_helpers import get_auth_headers


BASE_URL = "http://localhost:8000"
TEST_TIMEOUT = 15.0
_SESSION = requests.Session()


def _apply_auth_headers() -> None:
    headers = get_auth_headers(BASE_URL)
    _SESSION.headers.update(headers)
    requests.get = _SESSION.get
    requests.post = _SESSION.post


@pytest.fixture(scope="module", autouse=True)
def ensure_backend_up():
    def _ping():
        return requests.get(f"{BASE_URL}/health", timeout=5.0)

    for _ in range(40):
        try:
            r = _ping()
            if r.status_code == 200:
                _apply_auth_headers()
                return
        except requests.exceptions.RequestException:
            pass
        time.sleep(0.5)
    return


def test_auth_me_and_isolation():
    # Admin creates two users
    u1 = f"user_a_{uuid.uuid4().hex[:6]}"
    u2 = f"user_b_{uuid.uuid4().hex[:6]}"
    pwd = "pass123"

    r1 = requests.post(f"{BASE_URL}/api/admin/users", json={"username": u1, "password": pwd})
    assert r1.status_code == 200
    r2 = requests.post(f"{BASE_URL}/api/admin/users", json={"username": u2, "password": pwd})
    assert r2.status_code == 200

    # Login as user A
    login_a = requests.post(f"{BASE_URL}/api/auth/login", json={"username": u1, "password": pwd})
    assert login_a.status_code == 200
    token_a = login_a.json().get("access_token")
    assert token_a
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Login as user B
    login_b = requests.post(f"{BASE_URL}/api/auth/login", json={"username": u2, "password": pwd})
    assert login_b.status_code == 200
    token_b = login_b.json().get("access_token")
    assert token_b
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # User A creates a project
    proj = requests.post(
        f"{BASE_URL}/api/projects",
        json={"name": f"proj_{uuid.uuid4().hex[:6]}"},
        headers=headers_a,
    )
    assert proj.status_code == 200
    project_id = proj.json()["project_id"]

    # User A can see it
    list_a = requests.get(f"{BASE_URL}/api/projects", headers=headers_a)
    assert list_a.status_code == 200
    assert any(p["project_id"] == project_id for p in list_a.json())

    # User B cannot see it
    list_b = requests.get(f"{BASE_URL}/api/projects", headers=headers_b)
    assert list_b.status_code == 200
    assert all(p["project_id"] != project_id for p in list_b.json())

    # User B cannot access runs under user A project
    run = requests.post(
        f"{BASE_URL}/api/projects/{project_id}/runs",
        json={"name": "run"},
        headers=headers_a,
    )
    assert run.status_code == 200
    run_id = run.json()["run_id"]

    denied = requests.get(f"{BASE_URL}/api/projects/{project_id}/runs/{run_id}", headers=headers_b)
    assert denied.status_code == 403
