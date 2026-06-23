"""
LifecycleController unit tests.

Tests Pod lifecycle state transitions and GC behavior.
Uses FakePodManager to test logic without real Docker/K8s.
"""

import asyncio
from dataclasses import dataclass, field
from typing import Optional

import pytest

from app.heartbeat import HeartbeatTracker
from app.lifecycle import LifecycleController, LifecycleConfig
from app.pod_manager.base import PodManager, PodInfo, PodState


@dataclass
class FakePodManager(PodManager):
    """In-memory PodManager for testing lifecycle logic."""

    pods: dict[str, PodInfo] = field(default_factory=dict)
    signals_sent: list[tuple[str, str]] = field(default_factory=list)
    destroyed_pods: list[str] = field(default_factory=list)

    async def create_pod(self, project_id: str) -> PodInfo:
        import time
        pod = PodInfo(
            project_id=project_id,
            state=PodState.STARTING,
            endpoint=f"http://fake-{project_id}:8000",
            created_at=time.time(),
        )
        self.pods[project_id] = pod
        return pod

    async def destroy_pod(self, project_id: str) -> None:
        self.destroyed_pods.append(project_id)
        self.pods.pop(project_id, None)

    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        return self.pods.get(project_id)

    async def list_pods(self) -> list[PodInfo]:
        return list(self.pods.values())

    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        pod = self.pods.get(project_id)
        if pod:
            pod.state = PodState.ACTIVE
            return True
        return False

    async def signal_pod(self, project_id: str, signal: str) -> None:
        self.signals_sent.append((project_id, signal))

    def set_pod_state(self, project_id: str, state: PodState) -> None:
        """Helper to set pod state for testing."""
        if project_id in self.pods:
            self.pods[project_id].state = state


class TestLifecycleControllerStateTransitions:
    """Test state transition logic."""

    @pytest.fixture
    def components(self) -> tuple[FakePodManager, HeartbeatTracker, LifecycleController]:
        """Create test components with short timeouts."""
        pod_manager = FakePodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(
            idle_timeout=1,  # 1 second for fast tests
            cooling_period=1,
            gc_interval=60,  # Don't run auto GC
        )
        controller = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )
        return pod_manager, heartbeat, controller

    @pytest.mark.asyncio
    async def test_active_pod_not_recycled_with_connections(
        self, components: tuple[FakePodManager, HeartbeatTracker, LifecycleController]
    ) -> None:
        """Pod with active SSE connections should not enter COOLING."""
        pod_manager, heartbeat, controller = components

        # Create an active pod
        await pod_manager.create_pod("project-1")
        pod_manager.set_pod_state("project-1", PodState.ACTIVE)

        # Simulate active connection
        heartbeat.on_sse_connect("project-1")

        # Run GC cycle
        await controller._gc_cycle()

        # Pod should still be ACTIVE
        pod = await pod_manager.get_pod("project-1")
        assert pod is not None
        assert pod.state == PodState.ACTIVE
        assert len(pod_manager.signals_sent) == 0

    @pytest.mark.asyncio
    async def test_idle_timeout_triggers_cooling(
        self, components: tuple[FakePodManager, HeartbeatTracker, LifecycleController]
    ) -> None:
        """Pod idle beyond timeout should enter COOLING."""
        pod_manager, heartbeat, controller = components

        # Create an active pod
        await pod_manager.create_pod("project-1")
        pod_manager.set_pod_state("project-1", PodState.ACTIVE)

        # Simulate connection then disconnect
        heartbeat.on_sse_connect("project-1")
        heartbeat.on_sse_disconnect("project-1")

        # Wait for idle timeout
        await asyncio.sleep(1.1)

        # Run GC cycle
        await controller._gc_cycle()

        # Pod should now be COOLING
        pod = await pod_manager.get_pod("project-1")
        assert pod is not None
        assert pod.state == PodState.COOLING
        # SIGTERM should have been sent
        assert ("project-1", "SIGTERM") in pod_manager.signals_sent

    @pytest.mark.asyncio
    async def test_cancel_cooling_on_new_request(
        self, components: tuple[FakePodManager, HeartbeatTracker, LifecycleController]
    ) -> None:
        """New request during COOLING should cancel recycling."""
        pod_manager, heartbeat, controller = components

        # Create a pod in COOLING state
        await pod_manager.create_pod("project-1")
        pod_manager.set_pod_state("project-1", PodState.COOLING)
        controller._cooling_pods["project-1"] = asyncio.get_event_loop().time()

        # Cancel cooling (simulates new request)
        await controller.cancel_cooling("project-1")

        # Pod should be back to ACTIVE
        pod = await pod_manager.get_pod("project-1")
        assert pod is not None
        assert pod.state == PodState.ACTIVE
        assert "project-1" not in controller._cooling_pods

    @pytest.mark.asyncio
    async def test_cooling_period_ends_destroys_pod(
        self, components: tuple[FakePodManager, HeartbeatTracker, LifecycleController]
    ) -> None:
        """Pod in COOLING beyond cooling_period should be destroyed."""
        pod_manager, heartbeat, controller = components

        # Create a pod in COOLING state
        await pod_manager.create_pod("project-1")
        pod_manager.set_pod_state("project-1", PodState.COOLING)

        # Set cooling start time in the past
        controller._cooling_pods["project-1"] = asyncio.get_event_loop().time() - 2

        # Run GC cycle
        await controller._gc_cycle()

        # Pod should be destroyed
        assert "project-1" in pod_manager.destroyed_pods
        assert "project-1" not in controller._cooling_pods

    @pytest.mark.asyncio
    async def test_starting_pod_not_affected_by_gc(
        self, components: tuple[FakePodManager, HeartbeatTracker, LifecycleController]
    ) -> None:
        """Pod in STARTING state should not be affected by GC."""
        pod_manager, heartbeat, controller = components

        # Create a pod in STARTING state
        await pod_manager.create_pod("project-1")
        # State is STARTING by default

        # Run GC cycle
        await controller._gc_cycle()

        # Pod should still be STARTING
        pod = await pod_manager.get_pod("project-1")
        assert pod is not None
        assert pod.state == PodState.STARTING
        assert len(pod_manager.destroyed_pods) == 0


class TestLifecycleControllerGCLoop:
    """Test GC loop behavior."""

    @pytest.mark.asyncio
    async def test_gc_loop_starts_and_stops(self) -> None:
        """GC loop should start and stop cleanly."""
        pod_manager = FakePodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(gc_interval=0.1)  # Fast interval for testing
        controller = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        # Start the controller
        controller.start()
        assert controller._gc_task is not None
        assert not controller._gc_task.done()

        # Wait a bit for some cycles
        await asyncio.sleep(0.3)

        # Stop the controller
        controller.stop()

        # Wait for task to complete
        await asyncio.sleep(0.1)
        assert controller._gc_task.done() or controller._gc_task.cancelled()

    @pytest.mark.asyncio
    async def test_gc_loop_handles_exceptions(self) -> None:
        """GC loop should continue after exceptions."""
        pod_manager = FakePodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(gc_interval=0.1)
        controller = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        # Make list_pods raise an exception
        call_count = 0
        original_list_pods = pod_manager.list_pods

        async def failing_list_pods():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("Test exception")
            return await original_list_pods()

        pod_manager.list_pods = failing_list_pods

        # Start and let it run
        controller.start()
        await asyncio.sleep(0.25)
        controller.stop()

        # Should have been called multiple times despite exception
        assert call_count >= 2


class TestLifecycleControllerMultiplePods:
    """Test behavior with multiple pods."""

    @pytest.mark.asyncio
    async def test_gc_processes_all_pods(self) -> None:
        """GC should process all pods in each cycle."""
        pod_manager = FakePodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(idle_timeout=0, cooling_period=0, gc_interval=60)
        controller = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        # Create multiple active pods with no connections
        for i in range(3):
            await pod_manager.create_pod(f"project-{i}")
            pod_manager.set_pod_state(f"project-{i}", PodState.ACTIVE)

        # Run GC cycle
        await controller._gc_cycle()

        # All pods should be in COOLING
        for i in range(3):
            pod = await pod_manager.get_pod(f"project-{i}")
            assert pod is not None
            assert pod.state == PodState.COOLING

    @pytest.mark.asyncio
    async def test_selective_pod_recycling(self) -> None:
        """Only idle pods should be recycled."""
        pod_manager = FakePodManager()
        heartbeat = HeartbeatTracker()
        config = LifecycleConfig(idle_timeout=1, cooling_period=0, gc_interval=60)
        controller = LifecycleController(
            pod_manager=pod_manager,
            heartbeat_tracker=heartbeat,
            config=config,
        )

        # Create pods
        await pod_manager.create_pod("active-project")
        pod_manager.set_pod_state("active-project", PodState.ACTIVE)
        await pod_manager.create_pod("idle-project")
        pod_manager.set_pod_state("idle-project", PodState.ACTIVE)

        # One has connection, one doesn't
        heartbeat.on_sse_connect("active-project")
        heartbeat.on_sse_connect("idle-project")
        heartbeat.on_sse_disconnect("idle-project")

        # Wait for idle timeout
        await asyncio.sleep(1.1)

        # Run GC
        await controller._gc_cycle()

        # Check states
        active_pod = await pod_manager.get_pod("active-project")
        idle_pod = await pod_manager.get_pod("idle-project")

        assert active_pod is not None
        assert active_pod.state == PodState.ACTIVE  # Still active

        assert idle_pod is not None
        assert idle_pod.state == PodState.COOLING  # Now cooling
