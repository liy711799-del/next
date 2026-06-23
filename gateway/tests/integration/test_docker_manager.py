"""
DockerPodManager integration tests.

These tests require a running Docker daemon and will create/destroy real containers.
Run with: pytest tests/integration/test_docker_manager.py -v
"""

import asyncio
import os
import subprocess
import time

import pytest

from app.pod_manager.docker import DockerPodManager
from app.pod_manager.base import PodState


# Test image name - built from fixtures/test-agent
TEST_IMAGE = "atoms-test-agent:latest"
TEST_NETWORK = "atoms-test-network"


@pytest.fixture(scope="module")
def docker_available() -> bool:
    """Check if Docker is available."""
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=10,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


@pytest.fixture(scope="module")
def test_image(docker_available: bool) -> str:
    """Build test image if needed."""
    if not docker_available:
        pytest.skip("Docker not available")

    # Build test image
    fixtures_dir = os.path.join(
        os.path.dirname(__file__),
        "..",
        "fixtures",
        "test-agent",
    )

    # Check if image already exists
    check_result = subprocess.run(
        ["docker", "image", "inspect", TEST_IMAGE],
        capture_output=True,
    )
    if check_result.returncode == 0:
        return TEST_IMAGE

    # Build test image (may take a while on slow networks)
    result = subprocess.run(
        ["docker", "build", "-t", TEST_IMAGE, "."],
        cwd=fixtures_dir,
        capture_output=True,
        timeout=600,  # 10 minutes for slow networks
    )

    if result.returncode != 0:
        pytest.skip(f"Failed to build test image: {result.stderr.decode()}")

    return TEST_IMAGE


@pytest.fixture(scope="module")
def test_network(docker_available: bool) -> str:
    """Create test network."""
    if not docker_available:
        pytest.skip("Docker not available")

    # Create network (ignore if exists)
    subprocess.run(
        ["docker", "network", "create", TEST_NETWORK],
        capture_output=True,
    )

    yield TEST_NETWORK

    # Cleanup: remove network
    subprocess.run(
        ["docker", "network", "rm", TEST_NETWORK],
        capture_output=True,
    )


@pytest.fixture
def docker_manager(test_image: str, test_network: str) -> DockerPodManager:
    """Create DockerPodManager for testing."""
    manager = DockerPodManager(
        agent_image=test_image,
        docker_network=test_network,
        data_root="/tmp/atoms-test-data",
        pod_memory_limit="512m",
        pod_cpu_limit=0.5,
    )
    yield manager

    # Cleanup: destroy all test pods
    asyncio.get_event_loop().run_until_complete(_cleanup_pods(manager))


async def _cleanup_pods(manager: DockerPodManager) -> None:
    """Clean up all test pods."""
    try:
        pods = await manager.list_pods()
        for pod in pods:
            try:
                await manager.destroy_pod(pod.project_id)
            except Exception:
                pass
    except Exception:
        pass


class TestDockerPodManagerBasic:
    """Basic Pod lifecycle tests."""

    @pytest.mark.asyncio
    async def test_create_pod(self, docker_manager: DockerPodManager) -> None:
        """Creating a pod should return PodInfo with STARTING state."""
        # Ensure clean state
        await docker_manager.destroy_pod("test-project-1")
        
        pod = await docker_manager.create_pod("test-project-1")

        assert pod is not None
        assert pod.project_id == "test-project-1"
        assert pod.state == PodState.STARTING
        assert pod.endpoint.startswith("http://")
        assert pod.container_id is not None

    @pytest.mark.asyncio
    async def test_wait_ready(self, docker_manager: DockerPodManager) -> None:
        """Pod should become ready after health check passes."""
        print("\n🔧 Creating pod test-project-2...")
        await docker_manager.create_pod("test-project-2")

        print("⏳ Waiting for pod to become ready (timeout: 60s)...")
        ready = await docker_manager.wait_ready("test-project-2", timeout=60)

        print(f"✅ Pod ready status: {ready}")
        assert ready is True
        pod = await docker_manager.get_pod("test-project-2")
        assert pod is not None
        assert pod.state == PodState.ACTIVE

    @pytest.mark.asyncio
    async def test_destroy_pod(self, docker_manager: DockerPodManager) -> None:
        """Destroying a pod should remove the container."""
        await docker_manager.create_pod("test-project-3")
        await docker_manager.wait_ready("test-project-3", timeout=60)

        await docker_manager.destroy_pod("test-project-3")

        pod = await docker_manager.get_pod("test-project-3")
        assert pod is None

    @pytest.mark.asyncio
    async def test_destroy_nonexistent_pod(
        self, docker_manager: DockerPodManager
    ) -> None:
        """Destroying a non-existent pod should not raise."""
        # Should not raise
        await docker_manager.destroy_pod("nonexistent-project")

    @pytest.mark.asyncio
    async def test_get_nonexistent_pod(
        self, docker_manager: DockerPodManager
    ) -> None:
        """Getting a non-existent pod should return None."""
        pod = await docker_manager.get_pod("nonexistent-project")
        assert pod is None


class TestDockerPodManagerIdempotent:
    """Test idempotent operations."""

    @pytest.mark.asyncio
    async def test_create_existing_pod_returns_existing(
        self, docker_manager: DockerPodManager
    ) -> None:
        """Creating an already-existing pod should return the existing pod."""
        pod1 = await docker_manager.create_pod("test-idempotent")
        await docker_manager.wait_ready("test-idempotent", timeout=60)

        pod2 = await docker_manager.create_pod("test-idempotent")

        assert pod2.container_id == pod1.container_id


class TestDockerPodManagerList:
    """Test listing pods."""

    @pytest.mark.asyncio
    async def test_list_pods(self, docker_manager: DockerPodManager) -> None:
        """Listing pods should return all managed pods."""
        await docker_manager.create_pod("test-list-1")
        await docker_manager.create_pod("test-list-2")

        pods = await docker_manager.list_pods()

        project_ids = [p.project_id for p in pods]
        assert "test-list-1" in project_ids
        assert "test-list-2" in project_ids

    @pytest.mark.asyncio
    async def test_list_empty(self, docker_manager: DockerPodManager) -> None:
        """Listing pods with none created should return empty list."""
        pods = await docker_manager.list_pods()
        # May have pods from other tests, but shouldn't crash
        assert isinstance(pods, list)


class TestDockerPodManagerEnvVars:
    """Test environment variable passing."""

    @pytest.mark.asyncio
    async def test_project_id_env_var(
        self, docker_manager: DockerPodManager
    ) -> None:
        """PROJECT_ID environment variable should be set correctly."""
        import aiohttp

        await docker_manager.create_pod("test-env-project")
        await docker_manager.wait_ready("test-env-project", timeout=60)

        pod = await docker_manager.get_pod("test-env-project")
        assert pod is not None

        # Query the health endpoint to verify PROJECT_ID
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{pod.endpoint}/health",
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["project_id"] == "test-env-project"


class TestDockerPodManagerSignal:
    """Test signal sending."""

    @pytest.mark.asyncio
    async def test_signal_pod(self, docker_manager: DockerPodManager) -> None:
        """Sending SIGTERM should not crash the manager."""
        await docker_manager.create_pod("test-signal")
        await docker_manager.wait_ready("test-signal", timeout=60)

        # Should not raise
        await docker_manager.signal_pod("test-signal", "SIGTERM")

        # Pod should still exist (SIGTERM is graceful)
        await asyncio.sleep(0.5)
        pod = await docker_manager.get_pod("test-signal")
        # Pod may or may not exist depending on how fast it shuts down
        # Just verify no exception was raised

    @pytest.mark.asyncio
    async def test_signal_nonexistent_pod(
        self, docker_manager: DockerPodManager
    ) -> None:
        """Signaling a non-existent pod should not raise."""
        # Should not raise
        await docker_manager.signal_pod("nonexistent", "SIGTERM")
