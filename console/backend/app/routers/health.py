"""Health check endpoint."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["health"])

_started_at = datetime.now(timezone.utc)


@router.get("/health")
async def health_check():
    """Health check for Docker orchestration."""
    return {
        "status": "ok",
        "started_at": _started_at.isoformat(),
    }
