"""Integration tests for /api/tasks endpoints."""
import asyncio
import pytest
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from httpx import ASGITransport, AsyncClient
from app.main import create_app
from app.database import init_db
import app.database as db_mod
import app.task_manager as tm_mod

DB_PATH = Path("/tmp/test_task_api.db")
TASKS_DIR = Path("/tmp/test_task_api_tasks")


async def _setup():
    db_mod.DB_PATH = DB_PATH
    if DB_PATH.exists():
        DB_PATH.unlink()
    await init_db()
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    tm_mod.TASKS_ROOT_DEFAULT = TASKS_DIR


@pytest.fixture(autouse=True)
def setup():
    asyncio.run(_setup())
    yield
    # cleanup
    if TASKS_DIR.exists():
        for d in TASKS_DIR.iterdir():
            shutil.rmtree(d)


@pytest.mark.asyncio
async def test_create_task():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/tasks", json={"name": "myapp"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "myapp"
    assert data["status"] == "chatting"
    assert "myapp-" in data["id"]


@pytest.mark.asyncio
async def test_list_tasks():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/tasks", json={"name": "alpha"})
        await client.post("/api/tasks", json={"name": "beta"})
        resp = await client.get("/api/tasks")
    assert resp.status_code == 200
    tasks = resp.json()["tasks"]
    assert len(tasks) >= 2


@pytest.mark.asyncio
async def test_get_task_not_found():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/tasks/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_task():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_resp = await client.post("/api/tasks", json={"name": "tmp"})
        task_id = create_resp.json()["id"]
        resp = await client.delete(f"/api/tasks/{task_id}")
    assert resp.status_code == 200
    assert resp.json()["deleted"] is True
