"""Tests for SSEBroadcaster."""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import asyncio
from app.sse_broadcaster import SSEBroadcaster


def _wildcard_queues(b: SSEBroadcaster) -> set:
    return b._wildcard_queues


def _task_queues(b: SSEBroadcaster, task_id: str) -> set:
    return b._task_queues.get(task_id, set())


class TestSSEBroadcaster:
    """Unit tests for the SSE event broadcaster."""

    @pytest.mark.asyncio
    async def test_subscribe_adds_queue(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)
        assert q in _wildcard_queues(b)

    @pytest.mark.asyncio
    async def test_subscribe_with_task_id(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q, task_id="task-1")
        assert q in _task_queues(b, "task-1")
        assert q not in _wildcard_queues(b)

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_queue(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)
        await b.unsubscribe(q)
        assert q not in _wildcard_queues(b)

    @pytest.mark.asyncio
    async def test_unsubscribe_with_task_id_removes_queue(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q, task_id="task-1")
        await b.unsubscribe(q, task_id="task-1")
        assert q not in _task_queues(b, "task-1")

    @pytest.mark.asyncio
    async def test_unsubscribe_with_task_id_cleans_empty_set(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q, task_id="task-1")
        await b.unsubscribe(q, task_id="task-1")
        assert "task-1" not in b._task_queues

    @pytest.mark.asyncio
    async def test_unsubscribe_nonexistent_queue_does_not_raise(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        # Unsubscribing without subscribing should not error
        await b.unsubscribe(q)
        await b.unsubscribe(q, task_id="nonexistent")

    @pytest.mark.asyncio
    async def test_broadcast_delivers_to_wildcard_subscriber(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)

        await b.broadcast("task-1", "status", {"status": "execute"})

        payload = q.get_nowait()
        data = json.loads(payload)
        assert data["task_id"] == "task-1"
        assert data["event"] == "status"
        assert data["data"] == {"status": "execute"}
        assert "seq" in data

    @pytest.mark.asyncio
    async def test_broadcast_delivers_to_task_specific_subscriber(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q, task_id="task-1")

        await b.broadcast("task-1", "status", {"status": "execute"})
        payload = q.get_nowait()
        data = json.loads(payload)
        assert data["task_id"] == "task-1"

    @pytest.mark.asyncio
    async def test_broadcast_filters_by_task_id(self):
        """Task-specific subscriber receives only matching events."""
        b = SSEBroadcaster()
        q1 = asyncio.Queue()
        q2 = asyncio.Queue()
        await b.subscribe(q1, task_id="task-1")
        await b.subscribe(q2, task_id="task-2")

        await b.broadcast("task-1", "log", {"line": "hello"})

        # q1 should receive, q2 should not
        assert not q1.empty()
        assert q2.empty()

    @pytest.mark.asyncio
    async def test_broadcast_wildcard_receives_all(self):
        """Wildcard subscriber receives events for all tasks."""
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)  # wildcard

        await b.broadcast("task-1", "log", {"line": "a"})
        await b.broadcast("task-2", "log", {"line": "b"})

        p1 = json.loads(q.get_nowait())
        p2 = json.loads(q.get_nowait())
        assert p1["task_id"] == "task-1"
        assert p2["task_id"] == "task-2"

    @pytest.mark.asyncio
    async def test_broadcast_delivers_to_multiple_subscribers(self):
        b = SSEBroadcaster()
        q1 = asyncio.Queue()
        q2 = asyncio.Queue()
        q3 = asyncio.Queue()
        await b.subscribe(q1)
        await b.subscribe(q2)
        await b.subscribe(q3, task_id="task-1")

        await b.broadcast("task-1", "log", {"line": "hello"})

        # All three should receive
        for q in (q1, q2, q3):
            payload = q.get_nowait()
            data = json.loads(payload)
            assert data["data"] == {"line": "hello"}

    @pytest.mark.asyncio
    async def test_broadcast_no_subscribers_does_not_raise(self):
        b = SSEBroadcaster()
        # Broadcasting with zero subscribers should not error
        await b.broadcast("task-1", "log", {"line": "test"})

    @pytest.mark.asyncio
    async def test_broadcast_handles_full_queue_by_dropping_oldest(self):
        b = SSEBroadcaster()
        q = asyncio.Queue(maxsize=2)
        await b.subscribe(q)

        # Fill the queue
        await b.broadcast("t1", "log", {"line": "msg1"})
        await b.broadcast("t2", "log", {"line": "msg2"})

        # Queue is full — next broadcast should drop oldest (msg1) and insert new
        await b.broadcast("t3", "log", {"line": "msg3"})

        # Should get msg2 (oldest surviving) and msg3 (newest)
        p1 = json.loads(q.get_nowait())
        p2 = json.loads(q.get_nowait())
        remaining = [p1["data"]["line"], p2["data"]["line"]]
        assert "msg2" in remaining
        assert "msg3" in remaining

    @pytest.mark.asyncio
    async def test_broadcast_various_event_types(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)

        for event_type in ("status", "progress", "feature_update", "log", "error", "feature_list"):
            await b.broadcast("task-1", event_type, {"key": event_type})
            payload = json.loads(q.get_nowait())
            assert payload["event"] == event_type

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_only_specified_queue(self):
        b = SSEBroadcaster()
        q1 = asyncio.Queue()
        q2 = asyncio.Queue()
        await b.subscribe(q1)
        await b.subscribe(q2)

        await b.unsubscribe(q1)

        assert q1 not in _wildcard_queues(b)
        assert q2 in _wildcard_queues(b)

    @pytest.mark.asyncio
    async def test_subscribe_same_queue_twice_is_idempotent(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)
        await b.subscribe(q)
        # set ensures no duplicates — count should be 1
        assert len([x for x in _wildcard_queues(b) if x is q]) <= 1

    @pytest.mark.asyncio
    async def test_sequence_numbers_are_monotonic(self):
        b = SSEBroadcaster()
        q = asyncio.Queue()
        await b.subscribe(q)

        await b.broadcast("t1", "log", {"n": 1})
        await b.broadcast("t1", "log", {"n": 2})
        await b.broadcast("t1", "log", {"n": 3})

        seqs = []
        while not q.empty():
            seqs.append(json.loads(q.get_nowait())["seq"])

        assert seqs == sorted(seqs)
        assert len(set(seqs)) == 3  # all unique
