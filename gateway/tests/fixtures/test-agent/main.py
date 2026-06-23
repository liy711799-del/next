"""
Minimal test agent for integration tests.

Provides /health endpoint for Pod readiness detection.
"""

import os

from fastapi import FastAPI

app = FastAPI(title="Test Agent")


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "ok",
        "project_id": os.getenv("PROJECT_ID", "unknown"),
    }


@app.get("/api/projects/{project_id}/info")
async def project_info(project_id: str):
    """Simple endpoint to verify routing."""
    env_project_id = os.getenv("PROJECT_ID", "unknown")
    return {
        "requested_project_id": project_id,
        "env_project_id": env_project_id,
        "match": project_id == env_project_id,
    }
