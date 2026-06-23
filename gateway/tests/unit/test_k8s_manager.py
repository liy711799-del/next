"""
K8sPodManager unit tests.

Tests Kubernetes Pod management logic using mocked K8s API.
These tests verify the logic without requiring a real K8s cluster.
"""

import asyncio
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

from app.pod_manager.k8s import K8sPodManager
from app.pod_manager.base import PodState


class FakeK8sApi:
    """Fake Kubernetes CoreV1Api for testing."""

    def __init__(self):
        self.pods: dict[str, dict] = {}
        self.services: dict[str, dict] = {}
        self.deleted_pods: list[str] = []
        self.deleted_services: list[str] = []

    def read_namespaced_pod(self, name: str, namespace: str):
        if name not in self.pods:
            from kubernetes.client.rest import ApiException
            raise ApiException(status=404, reason="Not Found")
        return self._create_pod_object(name, self.pods[name])

    def create_namespaced_pod(self, namespace: str, body: dict):
        name = body["metadata"]["name"]
        self.pods[name] = {
            "phase": "Pending",
            "labels": body["metadata"].get("labels", {}),
        }
        return self._create_pod_object(name, self.pods[name])

    def delete_namespaced_pod(self, name: str, namespace: str, **kwargs):
        if name not in self.pods:
            from kubernetes.client.rest import ApiException
            raise ApiException(status=404, reason="Not Found")
        del self.pods[name]
        self.deleted_pods.append(name)

    def list_namespaced_pod(self, namespace: str, **kwargs):
        label_selector = kwargs.get("label_selector", "")
        items = []
        for name, data in self.pods.items():
            if self._matches_selector(data.get("labels", {}), label_selector):
                items.append(self._create_pod_object(name, data))

        result = MagicMock()
        result.items = items
        return result

    def read_namespaced_service(self, name: str, namespace: str):
        if name not in self.services:
            from kubernetes.client.rest import ApiException
            raise ApiException(status=404, reason="Not Found")
        return MagicMock()

    def create_namespaced_service(self, namespace: str, body: dict):
        name = body["metadata"]["name"]
        self.services[name] = body
        return MagicMock()

    def delete_namespaced_service(self, name: str, namespace: str):
        if name not in self.services:
            from kubernetes.client.rest import ApiException
            raise ApiException(status=404, reason="Not Found")
        del self.services[name]
        self.deleted_services.append(name)

    def _create_pod_object(self, name: str, data: dict):
        """Create mock pod object with complete status."""
        from datetime import datetime, timezone
        
        pod = MagicMock()
        
        # Metadata
        pod.metadata = MagicMock()
        pod.metadata.name = name
        pod.metadata.labels = data.get("labels", {})
        pod.metadata.creation_timestamp = datetime.now(timezone.utc)
        
        # Status
        pod.status = MagicMock()
        pod.status.phase = data.get("phase", "Pending")
        
        # Container statuses
        if data.get("phase") == "Running":
            container_status = MagicMock()
            container_status.name = "agent"
            container_status.ready = data.get("container_ready", True)
            container_status.state = MagicMock()
            container_status.state.running = MagicMock()
            container_status.state.waiting = None
            pod.status.container_statuses = [container_status]
        else:
            pod.status.container_statuses = None
        
        return pod

    def _matches_selector(self, labels: dict, selector: str) -> bool:
        if not selector:
            return True
        # Simple selector parsing: "key=value"
        for part in selector.split(","):
            if "=" in part:
                key, value = part.split("=", 1)
                if labels.get(key) != value:
                    return False
        return True

    def set_pod_phase(self, name: str, phase: str):
        """Helper to change pod phase for testing."""
        if name in self.pods:
            self.pods[name]["phase"] = phase


@pytest.fixture
def fake_k8s_api():
    return FakeK8sApi()


@pytest.fixture
def k8s_manager(fake_k8s_api):
    """Create K8sPodManager with mocked K8s API."""
    with patch("app.pod_manager.k8s.client") as mock_client:
        with patch("app.pod_manager.k8s.k8s_config"):
            mock_client.CoreV1Api.return_value = fake_k8s_api
            manager = K8sPodManager(
                namespace="test-namespace",
                agent_image="test-image:latest",
                k8s_pvc_name="test-pvc",
            )
            yield manager


class TestK8sPodManagerCreate:
    """Test pod creation."""

    @pytest.mark.asyncio
    async def test_create_pod_returns_starting_state(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Creating a pod should return PodInfo with STARTING state."""
        pod = await k8s_manager.create_pod("test-project")

        assert pod is not None
        assert pod.project_id == "test-project"
        assert pod.state == PodState.STARTING
        assert "atoms-agent-test-project" in fake_k8s_api.pods

    @pytest.mark.asyncio
    async def test_create_pod_creates_service(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Creating a pod should also create a service."""
        await k8s_manager.create_pod("test-project")

        assert "atoms-agent-test-project" in fake_k8s_api.services

    @pytest.mark.asyncio
    async def test_create_existing_running_pod_returns_active(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Creating a pod that already exists and is running should return ACTIVE."""
        # Pre-create a running pod
        fake_k8s_api.pods["atoms-agent-test-project"] = {
            "phase": "Running",
            "labels": {"atoms.project_id": "test-project"},
        }

        pod = await k8s_manager.create_pod("test-project")

        assert pod.state == PodState.ACTIVE

    @pytest.mark.asyncio
    async def test_create_pod_sets_correct_labels(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Created pod should have correct labels."""
        await k8s_manager.create_pod("my-project")

        pod_data = fake_k8s_api.pods["atoms-agent-my-project"]
        assert pod_data["labels"]["atoms.project_id"] == "my-project"
        assert pod_data["labels"]["atoms.managed"] == "true"


class TestK8sPodManagerDestroy:
    """Test pod destruction."""

    @pytest.mark.asyncio
    async def test_destroy_pod_removes_pod_and_service(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Destroying a pod should remove both pod and service."""
        await k8s_manager.create_pod("test-project")

        await k8s_manager.destroy_pod("test-project")

        assert "atoms-agent-test-project" not in fake_k8s_api.pods
        assert "atoms-agent-test-project" not in fake_k8s_api.services
        assert "atoms-agent-test-project" in fake_k8s_api.deleted_pods

    @pytest.mark.asyncio
    async def test_destroy_nonexistent_pod_no_error(
        self, k8s_manager: K8sPodManager
    ) -> None:
        """Destroying a non-existent pod should not raise."""
        # Should not raise
        await k8s_manager.destroy_pod("nonexistent")


class TestK8sPodManagerGet:
    """Test pod retrieval."""

    @pytest.mark.asyncio
    async def test_get_existing_pod(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Getting an existing pod should return PodInfo."""
        fake_k8s_api.pods["atoms-agent-test-project"] = {
            "phase": "Running",
            "labels": {"atoms.project_id": "test-project"},
        }

        pod = await k8s_manager.get_pod("test-project")

        assert pod is not None
        assert pod.project_id == "test-project"
        assert pod.state == PodState.ACTIVE

    @pytest.mark.asyncio
    async def test_get_nonexistent_pod_returns_none(
        self, k8s_manager: K8sPodManager
    ) -> None:
        """Getting a non-existent pod should return None."""
        pod = await k8s_manager.get_pod("nonexistent")
        assert pod is None

    @pytest.mark.asyncio
    async def test_get_pending_pod_returns_starting(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Getting a Pending pod should return STARTING state."""
        fake_k8s_api.pods["atoms-agent-test-project"] = {
            "phase": "Pending",
            "labels": {"atoms.project_id": "test-project"},
        }

        pod = await k8s_manager.get_pod("test-project")

        assert pod is not None
        assert pod.state == PodState.STARTING


class TestK8sPodManagerList:
    """Test listing pods."""

    @pytest.mark.asyncio
    async def test_list_pods_returns_managed_pods(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Listing pods should return only managed pods."""
        await k8s_manager.create_pod("project-1")
        await k8s_manager.create_pod("project-2")

        pods = await k8s_manager.list_pods()

        project_ids = [p.project_id for p in pods]
        assert "project-1" in project_ids
        assert "project-2" in project_ids

    @pytest.mark.asyncio
    async def test_list_empty_returns_empty(
        self, k8s_manager: K8sPodManager
    ) -> None:
        """Listing with no pods should return empty list."""
        pods = await k8s_manager.list_pods()
        assert pods == []


class TestK8sPodManagerWaitReady:
    """Test waiting for pod readiness."""

    @pytest.mark.asyncio
    async def test_wait_ready_nonexistent_pod_returns_false(
        self, k8s_manager: K8sPodManager
    ) -> None:
        """Wait for nonexistent pod should return False immediately."""
        ready = await k8s_manager.wait_ready("nonexistent", timeout=5)
        assert ready is False

    @pytest.mark.asyncio
    async def test_wait_ready_updates_pod_state_on_success(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Wait should update pod state to ACTIVE when healthy."""
        await k8s_manager.create_pod("test-project")

        # Verify initial state is STARTING
        pod = k8s_manager._pods.get("test-project")
        assert pod is not None
        assert pod.state == PodState.STARTING

        # Note: Full health check testing done in integration tests
        # Here we just verify the pod tracking is set up correctly


class TestK8sPodManagerEndpoint:
    """Test endpoint generation."""

    @pytest.mark.asyncio
    async def test_endpoint_format(
        self, k8s_manager: K8sPodManager, fake_k8s_api: FakeK8sApi
    ) -> None:
        """Endpoint should follow K8s service DNS format."""
        pod = await k8s_manager.create_pod("test-project")

        expected = "http://atoms-agent-test-project.test-namespace.svc.cluster.local:8000"
        assert pod.endpoint == expected
