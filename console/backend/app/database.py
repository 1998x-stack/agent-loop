"""SQLite database connection and task table management."""

from __future__ import annotations

import os

import aiosqlite
from pathlib import Path

DB_PATH = Path(os.environ.get("CONSOLE_DB_PATH", "/tasks/console.db"))


async def init_db() -> None:
    """Create the tasks table if it doesn't exist and enable WAL mode."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA busy_timeout=5000")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id         TEXT PRIMARY KEY,
                name       TEXT NOT NULL,
                status     TEXT NOT NULL DEFAULT 'chatting',
                created_at TEXT NOT NULL,
                task_dir   TEXT NOT NULL
            )
        """)
        await db.commit()


async def get_db() -> aiosqlite.Connection:
    """Return a database connection with row_factory set.

    Each call returns a fresh connection. Callers are responsible for
    closing the connection after use.
    """
    db = await aiosqlite.connect(str(DB_PATH))
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA busy_timeout=5000")
    return db
