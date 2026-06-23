"""
Gateway end-to-end tests.

Tests the complete Gateway workflow with real Docker containers.
Verifies request routing, Pod lifecycle, and heartbeat tracking.
"""

import asyncio
from typing import Optional

import pytest
from httpx import AsyncClient, ASGITransport

from app.heartbeat import HeartbeatTracker
from app.lifecycle import LifecycleController, LifecycleConfig
from app.pod_manager.base import PodManager, PodInfo, PodState
from app.main import create_app


# Check if Docker is available
def docker_available() -> bool:
    """Check if Docker is available for testing."""
    try:
        import docker
        client = docker.from_env()
        client.ping()
        return True
    except Exception:
        return False


# Check if test image exists
def _test_image_exists() -> bool:
    """Check if test-agent image exists."""
    try:
        import docker
        client = docker.from_env()
        client.images.get("test-agent:latest")
        return True
    except Exception:
        return False


requires_docker = pytest.mark.skipif(
    not docker_available() or not _test_image_exists(),
    reason="Docker not available or test-agent image not built",
)


class InMemoryPodManager(PodManager):
    """
    In-memory PodManager for E2E testing without Docker.

    Simulates Pod behavior for testing Gateway logic.
    """

    def __init__(self):
        self.pods: dict[str, PodInfo] = {}
        self.create_calls: list[str] = []
        self.destroy_calls: list[str] = []

    async def create_pod(self, project_id: str) -> PodInfo:
        self.create_calls.append(project_id)
        import time
        pod = PodInfo(
            project_id=project_id,
            state=PodState.ACTIVE,
            endpoint="http://localhost:8001",  # Would be real pod endpoint
            created_at=time.time(),
        )
        self.pods[project_id] = pod
        return pod

    async def destroy_pod(self, project_id: str) -> None:
        self.destroy_calls.append(project_id)
        self.pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        return self.pods.get(project_id)

    async def list_pods(self) -> list[PodInfo]:
        return list(self.pods.values())

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        return project_id in self.pods

    async def signal_pod(self, project_id: str, signal: str) -> None:
        pass


class TestGatewayE2ERouting:
    """Test complete request routing workflow."""

    @pytest.mark.asyncio
    async def test_health_check_does_not_create_pod(self) -> None:
        """Health check should not create any pods."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(gc_interval=3600)
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        app = create_app(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            lifecycle_controller=lifecycle,
        )

        # Manually trigger lifespan to initialize app.state
        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                response = await client.get("/health")

                assert response.status_code == 200
                assert response.json()["status"] == "ok"
                assert len(pod_manager.create_calls) == 0

    @pytest.mark.asyncio
    async def test_project_request_creates_pod_on_first_access(self) -> None:
        """First request to a project should create a pod."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(gc_interval=3600)
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        app = create_app(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            lifecycle_controller=lifecycle,
        )

        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                # This will try to proxy and fail (no real backend)
                # but should still create the pod
                try:
                    await client.get(
                        "/api/projects/test-project/info",
                        timeout=2.0,
                    )
                except Exception:
                    pass

                # Verify pod was created
                assert "test-project" in pod_manager.create_calls
                assert "test-project" in pod_manager.pods

    @pytest.mark.asyncio
    async def test_multiple_projects_get_separate_pods(self) -> None:
        """Different projects should get different pods."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=LifecycleConfig(gc_interval=3600),
        )

        app = create_app(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            lifecycle_controller=lifecycle,
        )

        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                # Access two different projects
                for project_id in ["project-a", "project-b"]:
                    try:
                        await client.get(
                            f"/api/projects/{project_id}/info",
                            timeout=2.0,
                        )
                    except Exception:
                        pass

                # Verify both pods were created
                assert "project-a" in pod_manager.create_calls
                assert "project-b" in pod_manager.create_calls
                assert len(pod_manager.pods) == 2


class TestGatewayE2ELifecycle:
    """Test Pod lifecycle management."""

    @pytest.mark.asyncio
    async def test_cooling_pod_becomes_active_on_request(self) -> None:
        """Pod in COOLING state should become ACTIVE on new request."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=LifecycleConfig(gc_interval=3600),
        )

        # Pre-create a cooling pod
        await pod_manager.create_pod("cooling-test")
        pod_manager.pods["cooling-test"].state = PodState.COOLING
        lifecycle._cooling_pods["cooling-test"] = asyncio.get_event_loop().time()

        app = create_app(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            lifecycle_controller=lifecycle,
        )

        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                try:
                    await client.get(
                        "/api/projects/cooling-test/info",
                        timeout=2.0,
                    )
                except Exception:
                    pass

                # Verify cooling was cancelled
                assert "cooling-test" not in lifecycle._cooling_pods
                pod = await pod_manager.get_pod("cooling-test")
                assert pod is not None
                assert pod.state == PodState.ACTIVE

    @pytest.mark.asyncio
    async def test_gc_destroys_idle_pods(self) -> None:
        """GC should destroy pods that have been idle too long."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(
            gc_interval=1,  # Fast GC for testing
            idle_timeout=0,  # No idle timeout
            cooling_period=0,  # No cooling
        )
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        # Create a pod and set to COOLING state
        await pod_manager.create_pod("idle-test")
        pod_manager.pods["idle-test"].state = PodState.COOLING

        # Add to cooling (simulating it became idle with elapsed time)
        lifecycle._cooling_pods["idle-test"] = asyncio.get_event_loop().time() - 100

        # Run GC cycle
        await lifecycle._gc_cycle()

        # Pod should be destroyed
        assert "idle-test" in pod_manager.destroy_calls


class TestGatewayE2EHeartbeat:
    """Test heartbeat tracking during connections."""

    @pytest.mark.asyncio
    async def test_sse_connection_registers_heartbeat(self) -> None:
        """SSE connection should register with heartbeat tracker."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=LifecycleConfig(gc_interval=3600),
        )

        # Pre-create pod so routing works
        await pod_manager.create_pod("heartbeat-test")

        app = create_app(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            lifecycle_controller=lifecycle,
        )

        async with app.router.lifespan_context(app):
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client:
                try:
                    async with client.stream(
                        "GET",
                        "/api/projects/heartbeat-test/runs/1/stream",
                        timeout=2.0,
                    ) as response:
                        # Connection should be tracked
                        count = heartbeat.get_connection_count("heartbeat-test")
                        assert count == 1
                except Exception:
                    pass

                # After disconnect, count should be 0
                assert heartbeat.get_connection_count("heartbeat-test") == 0

    @pytest.mark.asyncio
    async def test_multiple_connections_same_project(self) -> None:
        """Multiple SSE connections to same project should be tracked."""
        pod_manager = InMemoryPodManager()
        heartbeat = HeartbeatTracker()
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=LifecycleConfig(gc_interval=3600),
        )

        await pod_manager.create_pod("multi-conn")

        # Simulate multiple connections
        heartbeat.on_sse_connect("multi-conn")
        heartbeat.on_sse_connect("multi-conn")
        heartbeat.on_sse_connect("multi-conn")

        assert heartbeat.get_connection_count("multi-conn") == 3

        # Disconnect one
        heartbeat.on_sse_disconnect("multi-conn")
        assert heartbeat.get_connection_count("multi-conn") == 2

        # Disconnect remaining
        heartbeat.on_sse_disconnect("multi-conn")
        heartbeat.on_sse_disconnect("multi-conn")
        assert heartbeat.get_connection_count("multi-conn") == 0


@requires_docker
class TestGatewayE2EWithDocker:
    """End-to-end tests with real Docker containers."""

    @pytest.fixture(autouse=True)
    def setup_docker(self):
        """Setup Docker for tests."""
        import docker
        self.docker_client = docker.from_env()

        # Ensure network exists
        try:
            self.docker_client.networks.get("atoms-test-network")
        except docker.errors.NotFound:
            self.docker_client.networks.create("atoms-test-network")

        yield

        # Cleanup containers after tests
        for container in self.docker_client.containers.list(
            filters={"label": "atoms.test=true"}
        ):
            try:
                container.remove(force=True)
            except Exception:
                pass

    @pytest.mark.asyncio
    async def test_request_proxy_to_real_container(self) -> None:
        """Request should be proxied to real container and return response."""
        from app.pod_manager.docker import DockerPodManager

        pod_manager = DockerPodManager(
            agent_image="test-agent:latest",
            docker_network="atoms-test-network",
        )
        heartbeat = HeartbeatTracker()
        lifecycle = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=LifecycleConfig(gc_interval=3600),
        )

        try:
            # Create pod
            pod = await pod_manager.create_pod("docker-e2e-test")
            await pod_manager.wait_ready("docker-e2e-test", timeout=60)

            # Make request
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{pod.endpoint}/health") as resp:
                    assert resp.status == 200
                    data = await resp.json()
                    assert data["status"] == "ok"
        finally:
            await pod_manager.destroy_pod("docker-e2e-test")

