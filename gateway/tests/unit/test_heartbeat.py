"""
HeartbeatTracker unit tests.

Tests SSE connection tracking and idle detection logic.
"""

import time
from unittest.mock import patch

import pytest

from app.heartbeat import HeartbeatTracker


class TestHeartbeatTrackerConnection:
    """Test SSE connection tracking."""

    def test_connect_increments_count(self) -> None:
        """First connection should set count to 1."""
        tracker = HeartbeatTracker()

        tracker.on_sse_connect("project-1")

        assert tracker.get_connection_count("project-1") == 1

    def test_multiple_connects_increment_count(self) -> None:
        """Multiple connections should increment count."""
        tracker = HeartbeatTracker()

        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-1")

        assert tracker.get_connection_count("project-1") == 3

    def test_disconnect_decrements_count(self) -> None:
        """Disconnect should decrement count."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-1")

        tracker.on_sse_disconnect("project-1")

        assert tracker.get_connection_count("project-1") == 2

    def test_last_disconnect_records_time(self) -> None:
        """When last connection disconnects, record the time."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")

        before = time.time()
        tracker.on_sse_disconnect("project-1")
        after = time.time()

        assert tracker.get_connection_count("project-1") == 0
        disconnect_time = tracker.get_last_disconnect_time("project-1")
        assert disconnect_time is not None
        assert before <= disconnect_time <= after

    def test_disconnect_without_connect_handles_gracefully(self) -> None:
        """Disconnect without prior connect should not crash."""
        tracker = HeartbeatTracker()

        # Should not raise
        tracker.on_sse_disconnect("project-1")

        assert tracker.get_connection_count("project-1") == 0

    def test_reconnect_clears_disconnect_time(self) -> None:
        """New connection should clear last disconnect time."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_disconnect("project-1")

        # Verify disconnect time was recorded
        assert tracker.get_last_disconnect_time("project-1") is not None

        # Reconnect
        tracker.on_sse_connect("project-1")

        # Disconnect time should be cleared
        assert tracker.get_last_disconnect_time("project-1") is None

    def test_multiple_projects_independent(self) -> None:
        """Different projects should have independent tracking."""
        tracker = HeartbeatTracker()

        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-2")

        assert tracker.get_connection_count("project-1") == 2
        assert tracker.get_connection_count("project-2") == 1


class TestHeartbeatTrackerIdle:
    """Test idle detection logic."""

    def test_is_idle_false_with_active_connections(self) -> None:
        """Project with active connections is not idle."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")

        assert tracker.is_idle("project-1", timeout=60) is False

    def test_is_idle_false_just_after_disconnect(self) -> None:
        """Project just disconnected should not be idle yet."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_disconnect("project-1")

        # Immediately after disconnect, with 60s timeout
        assert tracker.is_idle("project-1", timeout=60) is False

    def test_is_idle_true_after_timeout(self) -> None:
        """Project should be idle after timeout expires."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")

        # Mock time to simulate elapsed time
        with patch.object(tracker, "_last_disconnect", {"project-1": time.time() - 70}):
            tracker._connections.pop("project-1", None)
            assert tracker.is_idle("project-1", timeout=60) is True

    def test_is_idle_never_connected_project(self) -> None:
        """Project that never connected should be considered idle."""
        tracker = HeartbeatTracker()

        # Never connected project is considered idle (infinite idle time)
        assert tracker.is_idle("unknown-project", timeout=60) is True

    def test_get_idle_duration_with_active_connection(self) -> None:
        """Idle duration should be None if there are active connections."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")

        assert tracker.get_idle_duration("project-1") is None

    def test_get_idle_duration_after_disconnect(self) -> None:
        """Idle duration should be calculated from disconnect time."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_disconnect("project-1")

        time.sleep(0.1)
        duration = tracker.get_idle_duration("project-1")

        assert duration is not None
        assert duration >= 0.1
        assert duration < 1.0  # Should not be too large

    def test_get_idle_duration_never_connected(self) -> None:
        """Idle duration for never-connected project should be infinity."""
        tracker = HeartbeatTracker()

        duration = tracker.get_idle_duration("unknown-project")

        assert duration == float("inf")


class TestHeartbeatTrackerListProjects:
    """Test project listing functionality."""

    def test_list_active_projects(self) -> None:
        """Should list all projects with active connections."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-2")
        tracker.on_sse_connect("project-3")
        tracker.on_sse_disconnect("project-3")

        active = tracker.list_active_projects()

        assert "project-1" in active
        assert "project-2" in active
        assert "project-3" not in active

    def test_list_all_tracked_projects(self) -> None:
        """Should list all projects including recently disconnected."""
        tracker = HeartbeatTracker()
        tracker.on_sse_connect("project-1")
        tracker.on_sse_connect("project-2")
        tracker.on_sse_disconnect("project-2")

        all_projects = tracker.list_all_tracked_projects()

        assert "project-1" in all_projects
        assert "project-2" in all_projects
