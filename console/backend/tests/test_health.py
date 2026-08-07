"""Tests for health check endpoint."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from httpx import ASGITransport, AsyncClient
from app.main import create_app
from app.database import init_db
import app.database as db_mod
import app.task_manager as tm_mod

DB_PATH = Path("/tmp/test_health_db.db")
TASKS_DIR = Path("/tmp/test_health_tasks")


async def _setup():
    db_mod.DB_PATH = DB_PATH
    if DB_PATH.exists():
        DB_PATH.unlink()
    await init_db()
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    tm_mod.TASKS_ROOT_DEFAULT = TASKS_DIR


@pytest.fixture(autouse=True)
def setup():
    import asyncio
    asyncio.run(_setup())


@pytest.mark.asyncio
async def test_health_returns_200():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "started_at" in data


@pytest.mark.asyncio
async def test_health_returns_iso_timestamp():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/health")
    data = resp.json()
    # Verify ISO 8601 format
    assert "T" in data["started_at"]
    assert "+" in data["started_at"] or "Z" in data["started_at"]


@pytest.mark.asyncio
async def test_health_consistent_across_requests():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp1 = await client.get("/api/health")
        resp2 = await client.get("/api/health")
    assert resp1.json()["started_at"] == resp2.json()["started_at"]
