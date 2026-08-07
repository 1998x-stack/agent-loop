"""Asset and prompt management endpoints."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import FileResponse

from app.task_manager import get_task

router = APIRouter(prefix="/api/tasks", tags=["assets"])

# 100 MB max upload size (configurable via env var)
_MAX_UPLOAD_BYTES = int(os.environ.get("CONSOLE_MAX_UPLOAD_BYTES", str(100 * 1024 * 1024)))
# 100 KB max prompt content size
_MAX_PROMPT_BYTES = int(os.environ.get("CONSOLE_MAX_PROMPT_BYTES", str(100 * 1024)))


@router.post("/{task_id}/assets")
async def upload_asset(task_id: str, file: UploadFile = File(...)):
    """Upload a file to the task's assets/ directory."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    assets_dir = Path(task["task_dir"]) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # Use .name to strip any directory components from filename (prevents traversal)
    safe_name = Path(file.filename or "unnamed").name
    if not safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")

    file_path = assets_dir / safe_name

    content = await file.read()
    if len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large: {len(content)} bytes (max {_MAX_UPLOAD_BYTES})",
        )

    file_path.write_bytes(content)

    return {
        "filename": safe_name,
        "size": len(content),
        "path": str(file_path.relative_to(Path(task["task_dir"]))),
    }


@router.get("/{task_id}/assets/{name:path}")
async def download_asset(task_id: str, name: str):
    """Download a file from the task's assets/ directory.

    Uses resolve() + relative_to() to prevent path traversal outside assets/.
    """
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    assets_dir = (Path(task["task_dir"]) / "assets").resolve()
    requested = (assets_dir / name).resolve()

    # Guard: requested path must be within assets_dir
    try:
        requested.relative_to(assets_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file path")

    if not requested.exists() or not requested.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(str(requested))


@router.get("/{task_id}/prompts/{name}")
async def get_prompt(task_id: str, name: str):
    """Read a prompt file's content."""
    _validate_prompt_name(name)

    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    prompts_dir = (Path(task["task_dir"]) / "prompts").resolve()
    requested = (prompts_dir / name).resolve()
    try:
        requested.relative_to(prompts_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid prompt path")

    if not requested.exists():
        raise HTTPException(status_code=404, detail="Prompt not found")

    return {"name": name, "content": requested.read_text()}


@router.put("/{task_id}/prompts/{name}")
async def update_prompt(task_id: str, name: str, body: dict):
    """Edit a prompt file's content (only during chatting phase)."""
    _validate_prompt_name(name)

    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    if task["status"] != "chatting":
        raise HTTPException(
            status_code=400,
            detail="Prompts can only be edited during chatting phase",
        )

    prompts_dir = (Path(task["task_dir"]) / "prompts").resolve()
    requested = (prompts_dir / name).resolve()
    try:
        requested.relative_to(prompts_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid prompt path")

    if not requested.exists():
        raise HTTPException(status_code=404, detail="Prompt not found")

    content = body.get("content", "")
    if len(content) > _MAX_PROMPT_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Prompt too large: {len(content)} bytes (max {_MAX_PROMPT_BYTES})",
        )
    requested.write_text(content)
    return {"name": name, "updated": True}


def _validate_prompt_name(name: str) -> None:
    """Only allow known prompt filenames."""
    if name not in ("init.md", "execute.md", "description.md"):
        raise HTTPException(status_code=400, detail=f"Invalid prompt name: {name}")
