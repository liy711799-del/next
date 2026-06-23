from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class Run:
    run_id: str
    project_id: str
    name: str
    dataset_dir: str | None
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Project:
    project_id: str
    name: str
    created_at: datetime = field(default_factory=datetime.utcnow)


class InMemoryStore:
    """
    Phase 0 最小存储（进程内）。
    目的：打通 API/SSE/UI 骨架，不做持久化。
    """

    def __init__(self) -> None:
        self.projects: dict[str, Project] = {}
        self.runs: dict[str, Run] = {}

    def create_project(self, name: str) -> Project:
        project_id = _new_id("proj")
        p = Project(project_id=project_id, name=name)
        self.projects[project_id] = p
        return p

    def create_run(self, project_id: str, name: str, dataset_dir: str | None) -> Run:
        if project_id not in self.projects:
            raise KeyError("project_not_found")
        run_id = _new_id("run")
        r = Run(run_id=run_id, project_id=project_id, name=name, dataset_dir=dataset_dir)
        self.runs[run_id] = r
        return r

    def get_run(self, project_id: str, run_id: str) -> Run:
        r = self.runs.get(run_id)
        if r is None or r.project_id != project_id:
            raise KeyError("run_not_found")
        return r


store = InMemoryStore()


