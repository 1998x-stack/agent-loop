"""Tests for task_manager module."""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.task_manager import create_task, list_tasks, get_task, delete_task, update_task_status

TASKS_DIR = Path("/tmp/test_tasks")


@pytest.fixture(autouse=True)
def setup_db():
    import asyncio
    asyncio.run(_setup())

async def _setup():
    from app.database import init_db
    import app.database as db_mod
    db_mod.DB_PATH = Path("/tmp/test_console.db")
    if db_mod.DB_PATH.exists():
        db_mod.DB_PATH.unlink()
    await init_db()
    TASKS_DIR.mkdir(parents=True, exist_ok=True)

@pytest.mark.asyncio
async def test_create_task():
    task = await create_task("myapp", tasks_root=TASKS_DIR)
    assert task["name"] == "myapp"
    assert task["status"] == "chatting"
    assert "myapp-" in task["id"]
    assert Path(task["task_dir"]).exists()
    assert (Path(task["task_dir"]) / "prompts" / "init.md").exists()

@pytest.mark.asyncio
async def test_list_tasks_empty():
    tasks = await list_tasks()
    assert isinstance(tasks, list)

@pytest.mark.asyncio
async def test_list_tasks_with_data():
    await create_task("proj-a", tasks_root=TASKS_DIR)
    await create_task("proj-b", tasks_root=TASKS_DIR)
    tasks = await list_tasks()
    assert len(tasks) >= 2

@pytest.mark.asyncio
async def test_get_task_exists():
    task = await create_task("findme", tasks_root=TASKS_DIR)
    fetched = await get_task(task["id"])
    assert fetched is not None
    assert fetched["name"] == "findme"

@pytest.mark.asyncio
async def test_get_task_not_exists():
    fetched = await get_task("nonexistent-id")
    assert fetched is None

@pytest.mark.asyncio
async def test_delete_task_chatting():
    task = await create_task("deleteme", tasks_root=TASKS_DIR)
    result = await delete_task(task["id"])
    assert result is True
    assert await get_task(task["id"]) is None

@pytest.mark.asyncio
async def test_delete_task_not_chatting():
    task = await create_task("nodelete", tasks_root=TASKS_DIR)
    await update_task_status(task["id"], "execute")
    result = await delete_task(task["id"])
    assert result is False  # can only delete chatting tasks

@pytest.mark.asyncio
async def test_update_status():
    task = await create_task("statustest", tasks_root=TASKS_DIR)
    ok = await update_task_status(task["id"], "init")
    assert ok is True
    fetched = await get_task(task["id"])
    assert fetched["status"] == "init"
