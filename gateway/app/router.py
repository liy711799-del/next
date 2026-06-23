"""
Request routing utilities.

Extracts project_id from URLs and builds target URLs.
"""

import re
from typing import Optional


# Pattern to extract project_id from /api/projects/{project_id}/...
PROJECT_ID_PATTERN = re.compile(r'^/api/projects/([^/]+)/')


def extract_project_id(path: str) -> Optional[str]:
    """
    Extract project_id from request path.

    Args:
        path: Request path (e.g., "/api/projects/proj-1/runs/1/input")

    Returns:
        Project ID if found, None otherwise.

    Examples:
        >>> extract_project_id("/api/projects/proj-1/runs/1/input")
        'proj-1'
        >>> extract_project_id("/health")
        None
    """
    match = PROJECT_ID_PATTERN.match(path)
    if match:
        return match.group(1)
    return None


def build_target_url(endpoint: str, path: str, query: str = "") -> str:
    """
    Build target URL for proxying.

    Args:
        endpoint: Pod endpoint (e.g., "http://localhost:32768")
        path: Request path (e.g., "/api/projects/proj-1/runs/1/input")
        query: Query string (e.g., "limit=50")

    Returns:
        Full target URL.

    Examples:
        >>> build_target_url("http://localhost:8000", "/api/projects/p1/info", "")
        'http://localhost:8000/api/projects/p1/info'
        >>> build_target_url("http://localhost:8000", "/api/projects/p1/info", "limit=50")
        'http://localhost:8000/api/projects/p1/info?limit=50'
    """
    url = f"{endpoint}{path}"
    if query:
        url = f"{url}?{query}"
    return url
