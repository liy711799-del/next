"""
Graceful shutdown integration tests.

Tests that the Gateway waits for active SSE connections to close before shutting down.
"""

import asyncio
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI

from app.heartbeat import HeartbeatTracker
from app.lifecycle import LifecycleController
from app.main import create_app
from app.pod_manager.base import PodManager


class TestGracefulShutdown:
    """Test graceful shutdown behavior."""

    @pytest.fixture
    def components(self):
        """Create test components."""
        pod_manager = MagicMock(spec=PodManager)
        heartbeat = HeartbeatTracker()
        lifecycle = MagicMock(spec=LifecycleController)
        return pod_manager, heartbeat, lifecycle

    @pytest.mark.asyncio
    async def test_shutdown_waits_for_connections(self, components):
        """Shutdown should wait for active connections to close."""
        pod_manager, heartbeat, lifecycle = components
        
        # Create app with short shutdown timeout
        with patch("app.config.settings") as mock_settings:
            mock_settings.graceful_shutdown_timeout = 2.0
            app = create_app(pod_manager, heartbeat, lifecycle)
            
            # Simulate active connection
            heartbeat.on_sse_connect("project-1")
            
            # Start lifespan
            async with app.router.lifespan_context(app):
                # We are now running.
                # Trigger shutdown by exiting context.
                
                # To verify it waits, we need to simulate the disconnect happening *during* shutdown.
                # But we can't easily run code *during* the exit of the context manager in this single flow.
                # Instead, we can verify that if we DON'T disconnect, it waits for the full timeout.
                
                start_time = time.time()
                
            end_time = time.time()
            duration = end_time - start_time
            
            # Should have waited for timeout (approx 2.0s) because we never disconnected
            assert duration >= 2.0
            assert duration < 3.0 # Should not wait forever

    @pytest.mark.asyncio
    async def test_shutdown_exits_early_on_disconnect(self, components):
        """Shutdown should exit immediately when connections close."""
        pod_manager, heartbeat, lifecycle = components
        
        with patch("app.config.settings") as mock_settings:
            mock_settings.graceful_shutdown_timeout = 5.0
            app = create_app(pod_manager, heartbeat, lifecycle)
            
            heartbeat.on_sse_connect("project-1")
            
            # We need a background task to disconnect after a delay
            async def delayed_disconnect():
                await asyncio.sleep(1.0)
                heartbeat.on_sse_disconnect("project-1")
            
            task = asyncio.create_task(delayed_disconnect())
            
            start_time = time.time()
            async with app.router.lifespan_context(app):
                pass # Trigger shutdown immediately
            end_time = time.time()
            
            await task
            
            duration = end_time - start_time
            # Should wait approx 1.0s (plus overhead), not 5.0s
            assert duration >= 1.0
            assert duration < 2.0

    @pytest.mark.asyncio
    async def test_shutdown_instant_if_no_connections(self, components):
        """Shutdown should be instant if no connections."""
        pod_manager, heartbeat, lifecycle = components
        
        with patch("app.config.settings") as mock_settings:
            mock_settings.graceful_shutdown_timeout = 5.0
            app = create_app(pod_manager, heartbeat, lifecycle)
            
            start_time = time.time()
            async with app.router.lifespan_context(app):
                pass
            end_time = time.time()
            
            duration = end_time - start_time
            assert duration < 0.1
