"""Pydantic models and TypedDicts for the console."""

from __future__ import annotations

from typing import TypedDict

from pydantic import BaseModel, Field


class TaskRecord(TypedDict):
    """Raw row from the tasks table."""
    id: str
    name: str
    status: str
    created_at: str
    task_dir: str


class TaskCreateRequest(BaseModel):
    """POST /api/tasks request body."""
    name: str = Field(..., min_length=1, max_length=128,
                      pattern=r'^[a-zA-Z0-9_\-.]+$')


class TaskResponse(BaseModel):
    """Single task in API responses."""
    id: str
    name: str
    status: str
    created_at: str
    task_dir: str


class TaskListResponse(BaseModel):
    """GET /api/tasks response."""
    tasks: list[TaskResponse]


class TaskDetailResponse(TaskResponse):
    """GET /api/tasks/{id} response — includes directory listing."""
    files: list[str]
    has_feature_list: bool
    has_progress: bool
    has_init_sh: bool


class FeatureItem(BaseModel):
    id: str
    category: str
    priority: int
    description: str
    steps: list[str]
    passes: bool


class FeaturesByCategory(BaseModel):
    total: int
    passing: int


class DashboardState(BaseModel):
    """GET /api/tasks/{id}/state response."""
    project: str
    running: bool
    status: str
    features: dict  # {total, passing, pending, list, by_category}
    session_count: int
    current_feature: str | None = None
    estimated_remaining: str | None = None
    last_activity: str | None = None


class SSEEvent(BaseModel):
    """Event emitted to SSE clients."""
    event: str  # status | progress | feature_update | log | error
    task_id: str
    data: dict
