"""Task CRUD endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.models import (
    TaskCreateRequest,
    TaskResponse,
    TaskListResponse,
    TaskDetailResponse,
)
from app.task_manager import create_task, list_tasks, get_task, delete_task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.post("", response_model=TaskResponse)
async def create_task_endpoint(req: TaskCreateRequest):
    """Create a new task with the given name."""
    task = await create_task(req.name)
    return TaskResponse(**task)


@router.get("", response_model=TaskListResponse)
async def list_tasks_endpoint():
    """List all tasks, newest first."""
    tasks = await list_tasks()
    return TaskListResponse(tasks=[TaskResponse(**t) for t in tasks])


@router.get("/{task_id}", response_model=TaskDetailResponse)
async def get_task_endpoint(task_id: str):
    """Get task detail including file listing."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    files = []
    if task_dir.exists():
        for p in task_dir.rglob("*"):
            if p.is_file() and ".agent-loop" not in str(p):
                files.append(str(p.relative_to(task_dir)))

    has_feature_list = (task_dir / "feature_list.json").exists()
    has_progress = (task_dir / ".claude-progress.txt").exists()
    has_init_sh = (task_dir / "init.sh").exists()

    return TaskDetailResponse(
        **task,
        files=sorted(files),
        has_feature_list=has_feature_list,
        has_progress=has_progress,
        has_init_sh=has_init_sh,
    )


@router.delete("/{task_id}")
async def delete_task_endpoint(task_id: str):
    """Delete a task — only allowed in 'chatting' status."""
    deleted = await delete_task(task_id)
    return {"deleted": deleted}
