"""Task lifecycle management — create, list, get, delete, status transitions."""

from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.database import get_db
from app.models import TaskRecord

PROMPTS_SRC = Path(__file__).resolve().parent / "prompts"

TASKS_ROOT_DEFAULT = Path(os.environ.get("TASKS_ROOT", "/tasks"))


def _make_id(name: str, ts: datetime) -> str:
    """Generate a task ID like 'myapp-20260708-143021-a1b2'.

    Includes a random 4-char suffix to prevent collisions in the same second.
    """
    stamp = ts.strftime("%Y%m%d-%H%M%S")
    rand = os.urandom(2).hex()
    return f"{name}-{stamp}-{rand}"


def _make_task_dir(tasks_root: Path, task_id: str) -> Path:
    return tasks_root / task_id


def _setup_task_directory(task_dir: Path) -> None:
    """Create task directory with prompts/ and assets/ subdirs, .agent-loop/ config."""
    # Verify built-in prompts exist before creating anything on disk
    for name in ("init.md", "execute.md"):
        src = PROMPTS_SRC / name
        if not src.exists():
            raise FileNotFoundError(f"Built-in prompt not found: {src}. Ensure backend/app/prompts/ has {name}.")

    task_dir.mkdir(parents=True, exist_ok=True)

    prompts_dir = task_dir / "prompts"
    prompts_dir.mkdir(exist_ok=True)

    # Copy built-in prompts for KV-cache stability
    for name in ("init.md", "execute.md"):
        shutil.copy2(PROMPTS_SRC / name, prompts_dir / name)

    # Create empty description.md — user fills this via ChatView before running init
    desc_file = prompts_dir / "description.md"
    if not desc_file.exists():
        desc_file.write_text("")

    assets_dir = task_dir / "assets"
    assets_dir.mkdir(exist_ok=True)

    agent_loop_dir = task_dir / ".agent-loop"
    agent_loop_dir.mkdir(exist_ok=True)

    config_yaml = agent_loop_dir / "config.yaml"
    if not config_yaml.exists():
        config_yaml.write_text(
            "# Task-level agent-loop config.\n"
            "# Managed by Agent Loop Console.\n"
        )


async def create_task(name: str, tasks_root: Path | None = None) -> TaskRecord:
    """Create a new task: database record + directory on disk.

    Returns the created TaskRecord.
    """
    root = tasks_root or TASKS_ROOT_DEFAULT
    now = datetime.now(timezone.utc)
    task_id = _make_id(name, now)
    task_dir = _make_task_dir(root, task_id)
    created_at = now.isoformat()

    # DB insert first to avoid orphaned directories on failure
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO tasks (id, name, status, created_at, task_dir) VALUES (?, ?, 'chatting', ?, ?)",
            (task_id, name, created_at, str(task_dir)),
        )
        await db.commit()
    except Exception:
        await db.close()
        raise
    await db.close()

    # Only create directory once DB record is committed.
    # Roll back DB insert if directory creation fails, so we don't
    # leave an orphaned record pointing to a non-existent directory.
    try:
        _setup_task_directory(task_dir)
    except Exception:
        db = await get_db()
        try:
            await db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            await db.commit()
        finally:
            await db.close()
        raise

    return TaskRecord(
        id=task_id,
        name=name,
        status="chatting",
        created_at=created_at,
        task_dir=str(task_dir),
    )


async def list_tasks() -> list[TaskRecord]:
    """Return all tasks ordered by creation time (newest first)."""
    db = await get_db()
    try:
        rows = await db.execute_fetchall(
            "SELECT id, name, status, created_at, task_dir FROM tasks ORDER BY created_at DESC"
        )
        return [dict(row) for row in rows]
    finally:
        await db.close()


async def get_task(task_id: str) -> TaskRecord | None:
    """Return a single task by ID, or None."""
    db = await get_db()
    try:
        row = await db.execute_fetchall(
            "SELECT id, name, status, created_at, task_dir FROM tasks WHERE id = ?",
            (task_id,),
        )
        return dict(row[0]) if row else None
    finally:
        await db.close()


async def delete_task(task_id: str) -> bool:
    """Delete a task — only allowed if status is 'chatting'.

    Removes the database record and the task directory on disk.
    Returns True if deleted, False if not allowed or not found.
    """
    task = await get_task(task_id)
    if task is None or task["status"] != "chatting":
        return False

    # Delete DB record first (atomic), then disk
    db = await get_db()
    try:
        cursor = await db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        await db.commit()
        deleted = cursor.rowcount > 0
    finally:
        await db.close()

    if deleted:
        task_dir = Path(task["task_dir"])
        if task_dir.exists():
            shutil.rmtree(task_dir)

    return True


async def update_task_status(task_id: str, status: str) -> bool:
    """Update the status of a task. Returns True if updated."""
    db = await get_db()
    try:
        cursor = await db.execute(
            "UPDATE tasks SET status = ? WHERE id = ?", (status, task_id)
        )
        await db.commit()
        return cursor.rowcount > 0
    finally:
        await db.close()
