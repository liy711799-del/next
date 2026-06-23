"""Shared BDD fixtures for Gateway pytest-bdd tests."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import jwt
import pytest
import respx
from httpx import Response
from starlette.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.pod_manager.base import PodInfo, PodManager, PodState


IAM_SECRET = "test-jwt-secret-for-bdd"
IAM_BASE = "http://iam.test"


def iam_envelope(data: dict | None = None, *, code: int = 0, msg: str = "ok") -> dict:
    return {"code": code, "msg": msg, "data": data or {}}


def make_iam_token(
    *,
    sub: str = "member-1",
    tenant_id: str = "tenant-1",
    secret: str = IAM_SECRET,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "tenant_id": tenant_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@dataclass
class FakePodManager(PodManager):
    pods: dict[str, PodInfo] = field(default_factory=dict)
    signals_sent: list[tuple[str, str]] = field(default_factory=list)

    async def create_pod(self, project_id: str) -> PodInfo:
        import time
        pod = PodInfo(
            project_id=project_id,
            state=PodState.ACTIVE,
            endpoint=f"http://fake-{project_id}:8000",
            created_at=time.time(),
        )
        self.pods[project_id] = pod
        return pod

    async def destroy_pod(self, project_id: str) -> None:
        self.pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> PodInfo | None:
        return self.pods.get(project_id)

    async def list_pods(self) -> list[PodInfo]:
        return list(self.pods.values())

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        return project_id in self.pods

    async def signal_pod(self, project_id: str, signal: str) -> None:
        self.signals_sent.append((project_id, signal))


@pytest.fixture
def prod_settings() -> Settings:
    return Settings(
        app_env="prod",
        iam_base_url=IAM_BASE,
        iam_jwt_secret_key=IAM_SECRET,
        iam_jwt_algorithm="HS256",
        data_root="/tmp/atoms-bdd-data",
    )


@pytest.fixture
def dev_settings() -> Settings:
    return Settings(
        app_env="dev",
        iam_base_url=IAM_BASE,
        iam_jwt_secret_key=IAM_SECRET,
        data_root="/tmp/atoms-bdd-data",
    )


def _make_client(settings: Settings) -> TestClient:
    from app.heartbeat import HeartbeatTracker
    from app.lifecycle import LifecycleController

    pm = FakePodManager()
    ht = HeartbeatTracker()
    lc = LifecycleController(pod_manager=pm, heartbeat_tracker=ht, config=settings.lifecycle)
    app = create_app(
        pod_manager=pm,
        heartbeat_tracker=ht,
        lifecycle_controller=lc,
        settings_override=settings,
    )
    with TestClient(app) as client:
        client._atoms_app = app  # type: ignore[attr-defined]
        return client


@pytest.fixture
def prod_client(prod_settings: Settings):
    from app.heartbeat import HeartbeatTracker
    from app.lifecycle import LifecycleController

    pm = FakePodManager()
    ht = HeartbeatTracker()
    lc = LifecycleController(pod_manager=pm, heartbeat_tracker=ht, config=prod_settings.lifecycle)
    app = create_app(
        pod_manager=pm,
        heartbeat_tracker=ht,
        lifecycle_controller=lc,
        settings_override=prod_settings,
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture
def dev_client(dev_settings: Settings):
    from app.heartbeat import HeartbeatTracker
    from app.lifecycle import LifecycleController

    pm = FakePodManager()
    ht = HeartbeatTracker()
    lc = LifecycleController(pod_manager=pm, heartbeat_tracker=ht, config=dev_settings.lifecycle)
    app = create_app(
        pod_manager=pm,
        heartbeat_tracker=ht,
        lifecycle_controller=lc,
        settings_override=dev_settings,
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture
def iam_token() -> str:
    return make_iam_token()


@pytest.fixture
def auth_headers(iam_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {iam_token}"}


@pytest.fixture(autouse=True)
def _clear_respx():
    with respx.mock:
        yield
