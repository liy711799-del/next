"""
LifecycleController - Pod lifecycle management.

Manages Pod state transitions based on heartbeat tracking:
- ACTIVE -> COOLING when idle timeout expires
- COOLING -> DORMANT when cooling period ends
- COOLING -> ACTIVE when new request arrives (cancel cooling)
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from app.heartbeat import HeartbeatTracker
from app.pod_manager.base import PodManager, PodState

logger = logging.getLogger(__name__)


@dataclass
class LifecycleConfig:
    """Configuration for Pod lifecycle management."""

    idle_timeout: int = 600       # Seconds before idle pod enters COOLING (10 min)
    cooling_period: int = 30      # Seconds in COOLING before destruction (30 sec)
    gc_interval: int = 60         # Seconds between GC cycles (1 min)
    max_pods: int = 100           # Maximum number of concurrent pods


class LifecycleController:
    """
    Controls Pod lifecycle based on activity detection.

    Runs a background GC loop that:
    1. Checks for idle ACTIVE pods -> transitions to COOLING
    2. Checks for COOLING pods past cooling period -> destroys them

    Usage:
        controller = LifecycleController(pod_manager, heartbeat_tracker, config)
        controller.start()  # Start GC loop
        # ...
        controller.stop()   # Stop GC loop
    """

    def __init__(
        self,
        pod_manager: PodManager,
        heartbeat_tracker: HeartbeatTracker,
        config: LifecycleConfig,
    ) -> None:
        self._pod_manager = pod_manager
        self._heartbeat = heartbeat_tracker
        self._config = config

        self._gc_task: Optional[asyncio.Task] = None
        # project_id -> timestamp when cooling started
        self._cooling_pods: dict[str, float] = {}

    def start(self) -> None:
        """Start the background GC loop."""
        if self._gc_task is None or self._gc_task.done():
            self._gc_task = asyncio.create_task(self._gc_loop())
            print("Lifecycle controller started (stdout)", flush=True)
            logger.info("Lifecycle controller started")

    def stop(self) -> None:
        """Stop the background GC loop."""
        if self._gc_task and not self._gc_task.done():
            self._gc_task.cancel()
            logger.info("Lifecycle controller stopped")

    def get_cooling_start_time(self, project_id: str) -> Optional[float]:
        """
        Get the timestamp when cooling started for a project.

        Args:
            project_id: The project identifier.

        Returns:
            Unix timestamp when cooling started, or None if not in cooling.
        """
        return self._cooling_pods.get(project_id)

    def get_config(self) -> LifecycleConfig:
        """Get the lifecycle configuration."""
        return self._config

    async def cancel_cooling(self, project_id: str) -> None:
        """
        Cancel cooling for a project (e.g., when new request arrives).

        Transitions the pod back to ACTIVE state.

        Args:
            project_id: The project identifier.
        """
        if project_id in self._cooling_pods:
            del self._cooling_pods[project_id]
            pod = await self._pod_manager.get_pod(project_id)
            if pod:
                pod.state = PodState.ACTIVE
            logger.info(f"Cancelled cooling for project {project_id}")

    async def _gc_loop(self) -> None:
        """Background loop that runs GC cycles."""
        while True:
            try:
                await asyncio.sleep(self._config.gc_interval)
                await self._gc_cycle()
            except asyncio.CancelledError:
                logger.info("GC loop cancelled")
                break
            except Exception as e:
                logger.error(f"GC cycle error: {e}")
                # Continue running despite errors

    async def _gc_cycle(self) -> None:
        """Single GC cycle - check all pods and transition states."""
        try:
            pods = await self._pod_manager.list_pods()
        except Exception as e:
            logger.error(f"Failed to list pods: {e}")
            raise

        current_time = asyncio.get_event_loop().time()

        for pod in pods:
            project_id = pod.project_id

            if pod.state == PodState.ACTIVE:
                await self._handle_active_pod(project_id, current_time)
            elif pod.state == PodState.COOLING:
                await self._handle_cooling_pod(project_id, current_time)

    async def _handle_active_pod(self, project_id: str, current_time: float) -> None:
        """Handle an ACTIVE pod - check if it should enter COOLING."""
        # Get pod info to access created_at timestamp
        pod = await self._pod_manager.get_pod(project_id)
        if not pod:
            logger.warning(f"Pod {project_id} not found in manager")
            return
            
        if self._heartbeat.is_idle(
            project_id, 
            self._config.idle_timeout,
            pod.created_at
        ):
            logger.info(
                f"Project {project_id} idle for {self._config.idle_timeout}s, "
                "entering COOLING"
            )

            # Update pod state
            pod.state = PodState.COOLING

            # Record cooling start time
            self._cooling_pods[project_id] = current_time

            # Send SIGTERM to notify pod of pending shutdown
            try:
                await self._pod_manager.signal_pod(project_id, "SIGTERM")
            except Exception as e:
                logger.warning(f"Failed to send SIGTERM to {project_id}: {e}")

    async def _handle_cooling_pod(self, project_id: str, current_time: float) -> None:
        """Handle a COOLING pod - check if cooling period has elapsed."""
        cooling_start = self._cooling_pods.get(project_id)

        if cooling_start is None:
            # Pod in COOLING but not tracked - shouldn't happen, but handle it
            logger.warning(f"Pod {project_id} in COOLING but not tracked, destroying")
            await self._destroy_pod(project_id)
            return

        elapsed = current_time - cooling_start

        if elapsed >= self._config.cooling_period:
            logger.info(
                f"Project {project_id} cooling period ended "
                f"(elapsed={elapsed:.1f}s), destroying"
            )
            await self._destroy_pod(project_id)

    async def _destroy_pod(self, project_id: str) -> None:
        """Destroy a pod and clean up tracking."""
        try:
            await self._pod_manager.destroy_pod(project_id)
        except Exception as e:
            logger.error(f"Failed to destroy pod {project_id}: {e}")
        finally:
            self._cooling_pods.pop(project_id, None)
