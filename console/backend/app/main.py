"""FastAPI application factory."""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger("agent_loop_console")


def _ensure_opencode_config():
    """Write agent-loop provider block to ~/.config/opencode/opencode.jsonc.

    Uses a simple JSON write (no fragile JSONC parsing). Skips if
    the config already has the correct baseURL.
    Runs once at startup — the config is static per container.
    """
    config_dir = Path.home() / ".config" / "opencode"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_dir / "opencode.jsonc"

    model_id = os.environ.get("IAUTO_MODEL", "iagent/standard")

    # Read existing config if any (straight JSON — opencode.jsonc is valid JSON)
    existing = {}
    if config_path.exists():
        try:
            existing = json.loads(config_path.read_text())
        except (json.JSONDecodeError, Exception):
            existing = {}

    # Check if already correctly configured
    existing_provider = existing.get("provider", {}).get("agent-loop", {})
    existing_url = existing_provider.get("options", {}).get("baseURL", "")
    has_npm = "npm" in existing_provider
    has_permission = "external_directory" in existing.get("permission", {})
    if existing_url == "{env:IAUTO_BASE_URL}" and not has_npm and has_permission:
        return

    # Ensure external_directory permission so opencode can access /tasks
    existing.setdefault("permission", {})
    existing["permission"]["external_directory"] = {"/tasks/*": "allow"}

    existing.setdefault("provider", {})
    existing["provider"]["agent-loop"] = {
        "name": "Agent Loop (IAgent)",
        "options": {
            "baseURL": "{env:IAUTO_BASE_URL}",
            "apiKey": "{env:IAUTO_API_KEY}",
        },
        "models": {
            "standard": {
                "id": model_id,
                "name": "IAgent Standard",
            }
        },
    }

    config_path.write_text(json.dumps(existing, indent=2) + "\n")


async def _recover_orphaned_tasks():
    """Reset tasks stuck in transient statuses after a server restart.

    On restart, _running and _auto_loop_cancel are empty (in-memory dicts).
    Any task still in 'init' or 'execute' status has no actual process and
    must be reset to 'chatting' so the user can retry.
    """
    from app.database import get_db
    db = await get_db()
    try:
        rows = await db.execute_fetchall(
            "SELECT id, status FROM tasks WHERE status IN ('init', 'execute')"
        )
        for row in rows:
            task_id = row["id"]
            logger.info(
                "Recovering orphaned task %s (was %s) -> chatting",
                task_id, row["status"],
            )
            await db.execute(
                "UPDATE tasks SET status = 'chatting' WHERE id = ?",
                (task_id,),
            )
        if rows:
            await db.commit()
    finally:
        await db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: initialize database, recover orphaned tasks, write opencode config."""
    from app.database import init_db
    await init_db()
    await _recover_orphaned_tasks()
    _ensure_opencode_config()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(title="Agent Loop Console", lifespan=lifespan)

    # API routers
    from app.routers.tasks import router as tasks_router
    from app.routers.execution import router as execution_router
    from app.routers.dashboard import router as dashboard_router
    from app.routers.events import router as events_router
    from app.routers.assets import router as assets_router
    from app.routers.health import router as health_router

    app.include_router(tasks_router)
    app.include_router(execution_router)
    app.include_router(dashboard_router)
    app.include_router(events_router)
    app.include_router(assets_router)
    app.include_router(health_router)

    # Serve React SPA static files
    frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if frontend_dist.exists():
        # Mount /assets for JS/CSS bundles
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        # SPA fallback: serve index.html for all non-API routes
        index_html = frontend_dist / "index.html"

        @app.get("/", include_in_schema=False)
        async def serve_root():
            return FileResponse(index_html)

        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str):
            # API routes should have already matched; this is SPA fallback
            if full_path.startswith("api/"):
                from fastapi import HTTPException
                raise HTTPException(status_code=404)
            return FileResponse(index_html)

    return app
