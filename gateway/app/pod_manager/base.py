"""
PodManager abstract base class and data types.

Defines the interface for managing Agent Pods across different
deployment modes (Docker, Kubernetes).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PodState(Enum):
    """Pod lifecycle states."""

    DORMANT = "dormant"      # Pod does not exist, data persisted
    STARTING = "starting"    # Pod is being created
    ACTIVE = "active"        # Pod is running and healthy
    COOLING = "cooling"      # Pod is preparing for shutdown


@dataclass
class PodInfo:
    """Information about a managed Pod."""

    project_id: str
    state: PodState
    endpoint: str            # HTTP endpoint, e.g., http://pod-address:8000
    created_at: float        # Unix timestamp when pod was created
    container_id: Optional[str] = None  # Docker container ID
    pod_name: Optional[str] = None      # Kubernetes pod name


class PodManager(ABC):
    """
    Abstract interface for Pod lifecycle management.

    Implementations handle the specifics of creating, destroying,
    and monitoring Pods in different environments.
    """

    @abstractmethod
    async def create_pod(self, project_id: str) -> PodInfo:
        """
        Create a new Pod for a project.

        Args:
            project_id: The project identifier.

        Returns:
            PodInfo with initial state STARTING.

        Raises:
            PodCreationError: If pod creation fails.
        """
        pass

    @abstractmethod
    async def destroy_pod(self, project_id: str) -> None:
        """
        Destroy a Pod for a project.

        Args:
            project_id: The project identifier.

        Note:
            Should be idempotent - destroying a non-existent pod should not raise.
        """
        pass

    @abstractmethod
    async def get_pod(self, project_id: str) -> Optional[PodInfo]:
        """
        Get information about a project's Pod.

        Args:
            project_id: The project identifier.

        Returns:
            PodInfo if pod exists, None otherwise.
        """
        pass

    @abstractmethod
    async def list_pods(self) -> list[PodInfo]:
        """
        List all managed Pods.

        Returns:
            List of PodInfo for all managed pods.
        """
        pass

    @abstractmethod
    async def wait_ready(self, project_id: str, timeout: int) -> bool:
        """
        Wait for a Pod to become ready (healthy).

        Args:
            project_id: The project identifier.
            timeout: Maximum time to wait in seconds.

        Returns:
            True if pod became ready, False if timeout.
        """
        pass

    @abstractmethod
    async def signal_pod(self, project_id: str, signal: str) -> None:
        """
        Send a signal to a Pod's main process.

        Args:
            project_id: The project identifier.
            signal: Signal name (e.g., "SIGTERM", "SIGKILL").

        Note:
            Used for graceful shutdown notification.
        """
        pass
