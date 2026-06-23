"""
HeartbeatTracker - SSE connection-based heartbeat tracking.

Tracks active SSE connections per project to determine user presence.
When all connections disconnect, records the disconnect time for idle detection.
"""

import time
import threading
from typing import Optional


class HeartbeatTracker:
    """
    Tracks SSE connections per project for heartbeat detection.

    Thread-safe implementation for concurrent access from multiple request handlers.

    Usage:
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        # ... SSE stream active ...
        tracker.on_sse_disconnect("project-1")

        if tracker.is_idle("project-1", timeout=600):
            # Project has been idle for 10 minutes
            pass
    """

    def __init__(self) -> None:
        # project_id -> active connection count
        self._connections: dict[str, int] = {}
        # project_id -> timestamp when last connection disconnected
        self._last_disconnect: dict[str, float] = {}
        # Lock for thread safety
        self._lock = threading.Lock()

    def on_sse_connect(self, project_id: str) -> None:
        """
        Record a new SSE connection for a project.

        Args:
            project_id: The project identifier.
        """
        with self._lock:
            self._connections[project_id] = self._connections.get(project_id, 0) + 1
            # Clear disconnect time since we have an active connection
            self._last_disconnect.pop(project_id, None)

    def on_sse_disconnect(self, project_id: str) -> None:
        """
        Record an SSE connection disconnect for a project.

        When the last connection disconnects, records the current time
        for idle duration calculation.

        Args:
            project_id: The project identifier.
        """
        with self._lock:
            count = self._connections.get(project_id, 0)
            if count <= 1:
                # Last connection disconnecting
                self._connections.pop(project_id, None)
                self._last_disconnect[project_id] = time.time()
            else:
                self._connections[project_id] = count - 1

    def record_activity(self, project_id: str) -> None:
        """
        Record transient activity (e.g., HTTP request) for a project.
        
        Updates the last disconnect time to current time, effectively
        resetting the idle timer.
        
        Args:
            project_id: The project identifier.
        """
        with self._lock:
            # Only update if not currently connected (connected projects are never idle)
            if self._connections.get(project_id, 0) == 0:
                self._last_disconnect[project_id] = time.time()

    def get_connection_count(self, project_id: str) -> int:
        """
        Get the number of active SSE connections for a project.

        Args:
            project_id: The project identifier.

        Returns:
            Number of active connections (0 if none).
        """
        with self._lock:
            return self._connections.get(project_id, 0)

    def get_last_disconnect_time(self, project_id: str) -> Optional[float]:
        """
        Get the timestamp when the last connection disconnected.

        Args:
            project_id: The project identifier.

        Returns:
            Unix timestamp of last disconnect, or None if currently connected
            or never connected.
        """
        with self._lock:
            # If there are active connections, no disconnect time
            if self._connections.get(project_id, 0) > 0:
                return None
            return self._last_disconnect.get(project_id)

    def get_idle_duration(self, project_id: str) -> Optional[float]:
        """
        Get how long a project has been idle (no active connections).

        Args:
            project_id: The project identifier.

        Returns:
            - None: There are active connections (not idle).
            - float("inf"): Never connected to this project.
            - float: Seconds since last connection disconnected.
        """
        with self._lock:
            # Has active connections - not idle
            if self._connections.get(project_id, 0) > 0:
                return None

            # Check disconnect time
            disconnect_time = self._last_disconnect.get(project_id)
            if disconnect_time is None:
                # Never connected - considered infinitely idle
                return float("inf")

            return time.time() - disconnect_time

    def is_idle(self, project_id: str, timeout: int, pod_created_at: float) -> bool:
        """
        Check if a project has been idle longer than the timeout.

        Args:
            project_id: The project identifier.
            timeout: Idle timeout in seconds.
            pod_created_at: Unix timestamp when the pod was created.

        Returns:
            True if the project is idle beyond the timeout.
            
        Logic:
            - If has active connections: not idle (False)
            - If never had SSE connection: check if pod age > timeout
            - If had SSE connection and disconnected: check if idle time > timeout
        """
        import time
        
        duration = self.get_idle_duration(project_id)
        
        if duration is None:
            # Has active connections - not idle
            return False
            
        if duration == float("inf"):
            # Never connected - check pod age
            # This handles new pods and prevents resource leaks
            pod_age = time.time() - pod_created_at
            return pod_age >= timeout
            
        # Normal idle check for pods that had connections
        return duration >= timeout

    def list_active_projects(self) -> list[str]:
        """
        List all projects with active SSE connections.

        Returns:
            List of project IDs with at least one active connection.
        """
        with self._lock:
            return [pid for pid, count in self._connections.items() if count > 0]

    def list_all_tracked_projects(self) -> list[str]:
        """
        List all projects being tracked (active or recently disconnected).

        Returns:
            List of all tracked project IDs.
        """
        with self._lock:
            projects = set(self._connections.keys())
            projects.update(self._last_disconnect.keys())
            return list(projects)

    async def wait_for_no_connections(self, timeout: float) -> None:
        """
        Wait for all active connections to close, or timeout.

        Args:
            timeout: Maximum time to wait in seconds.
        """
        import asyncio
        start_time = time.time()
        while time.time() - start_time < timeout:
            with self._lock:
                total_connections = sum(self._connections.values())

            if total_connections == 0:
                return

            await asyncio.sleep(0.1)
