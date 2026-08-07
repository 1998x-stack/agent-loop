"""SSE event broadcaster — fan-out to connected clients with task-level filtering."""

from __future__ import annotations

import asyncio
import json


class SSEBroadcaster:
    """Maintains subscriber queues and fans out events.

    Supports task-level filtering: subscribers can opt to receive events
    for a specific task_id or all tasks (wildcard).  Each event carries a
    monotonically increasing sequence number so clients can detect gaps.
    """

    def __init__(self):
        # task_id -> set of subscriber queues
        self._task_queues: dict[str, set[asyncio.Queue]] = {}
        # wildcard subscribers (receive all events)
        self._wildcard_queues: set[asyncio.Queue] = set()
        self._seq: int = 0

    async def subscribe(self, queue: asyncio.Queue,
                        task_id: str | None = None) -> None:
        """Register a new SSE client queue.

        If task_id is provided, the queue receives only events for that task.
        Otherwise (None), it receives all events.
        """
        if task_id is not None:
            self._task_queues.setdefault(task_id, set()).add(queue)
        else:
            self._wildcard_queues.add(queue)

    async def unsubscribe(self, queue: asyncio.Queue,
                          task_id: str | None = None) -> None:
        """Remove an SSE client queue."""
        if task_id is not None:
            task_queues = self._task_queues.get(task_id)
            if task_queues:
                task_queues.discard(queue)
                if not task_queues:
                    del self._task_queues[task_id]
        else:
            self._wildcard_queues.discard(queue)

    async def broadcast(self, task_id: str, event: str, data: dict) -> None:
        """Push an event to relevant connected SSE clients.

        Args:
            task_id: The task this event relates to.
            event: One of 'status', 'progress', 'feature_update', 'log', 'error',
                   'feature_list', 'file_watch'.
            data: Event-specific payload dict.
        """
        self._seq += 1
        seq = self._seq

        payload = json.dumps({
            "task_id": task_id,
            "event": event,
            "data": data,
            "seq": seq,
        })

        # Collect target queues: wildcard + task-specific
        targets: set[asyncio.Queue] = set(self._wildcard_queues)
        targets.update(self._task_queues.get(task_id, set()))

        for q in targets:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                # Drop oldest event to make room
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    q.put_nowait(payload)
                except asyncio.QueueFull:
                    pass  # drop if still full


# Module-level singleton — shared across all routers and the runner
broadcaster = SSEBroadcaster()
