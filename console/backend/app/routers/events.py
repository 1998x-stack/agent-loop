"""SSE event stream endpoint."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Query, Request
from sse_starlette.sse import EventSourceResponse

from app.sse_broadcaster import broadcaster

router = APIRouter(prefix="/api", tags=["events"])


@router.get("/events")
async def events_endpoint(
    request: Request,
    task_id: str | None = Query(None, description="Filter events to a single task"),
):
    """SSE stream — client connects and receives events.

    When task_id is provided, only events for that task are delivered.
    Otherwise, all events are delivered (wildcard).
    """

    queue: asyncio.Queue = asyncio.Queue(maxsize=1024)

    async def event_generator():
        await broadcaster.subscribe(queue, task_id=task_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15.0)
                    event_data = json.loads(payload)
                    event_type = event_data.get("event", "message")
                    yield {"event": event_type, "data": json.dumps(event_data)}
                except asyncio.TimeoutError:
                    # Send keepalive ping
                    yield {"comment": "ping"}
        finally:
            await broadcaster.unsubscribe(queue, task_id=task_id)

    return EventSourceResponse(event_generator())
