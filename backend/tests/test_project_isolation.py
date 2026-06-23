"""
Project isolation tests.

Tests that Backend correctly enforces PROJECT_ID environment variable.
"""

import pytest

from app.db.router import project_paths


class TestProjectIsolation:
    """Test PROJECT_ID validation in project_paths."""

    def test_no_project_id_env_allows_any_project(self, monkeypatch):
        """Without PROJECT_ID env, any project_id is allowed."""
        monkeypatch.delenv("PROJECT_ID", raising=False)
        # Should not raise
        paths = project_paths("any-project")
        assert paths.project_id == "any-project"

    def test_matching_project_id_allowed(self, monkeypatch):
        """When PROJECT_ID matches, request is allowed."""
        monkeypatch.setenv("PROJECT_ID", "proj_abc")
        # Need to reload settings to pick up env change
        from app.settings import Settings
        monkeypatch.setattr("app.db.router.settings", Settings())

        paths = project_paths("proj_abc")
        assert paths.project_id == "proj_abc"

    def test_mismatched_project_id_raises_error(self, monkeypatch):
        """When PROJECT_ID doesn't match, ValueError is raised."""
        monkeypatch.setenv("PROJECT_ID", "proj_abc")
        from app.settings import Settings
        monkeypatch.setattr("app.db.router.settings", Settings())

        with pytest.raises(ValueError, match="Project ID mismatch"):
            project_paths("proj_xyz")
