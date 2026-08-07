"""Execution control endpoints — run, loop, cancel."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.task_manager import get_task
from app.loop_runner import (
    run_init,
    run_execute,
    cancel_task as runner_cancel_task,
    is_running,
    detect_mode,
    cancel_auto_loop,
    acquire_run_lock,
    release_run_lock,
)

router = APIRouter(prefix="/api/tasks", tags=["execution"])

# Maximum auto-loop iterations before forced stop (safety limit)
_MAX_AUTO_LOOP_ITERATIONS = int(os.environ.get("CONSOLE_MAX_LOOP_ITERATIONS", "50"))
# Stop auto-loop after this many iterations with no new feature passing
_MAX_NO_PROGRESS_ITERATIONS = int(os.environ.get("CONSOLE_MAX_NO_PROGRESS", "3"))
# Maximum backoff delay between failed iterations (seconds)
_MAX_BACKOFF_SECONDS = int(os.environ.get("CONSOLE_MAX_BACKOFF_SECONDS", "30"))


def _get_passing_set(task_dir: Path) -> set[str]:
    """Return the set of feature IDs marked as passing in feature_list.json."""
    feature_file = task_dir / "feature_list.json"
    if not feature_file.exists():
        return set()
    try:
        data = json.loads(feature_file.read_text())
        return {f["id"] for f in data["features"] if f["passes"]}
    except Exception:
        return set()


async def _emit_auto_log(task_id: str, line: str):
    """Emit a log line from the auto-loop to SSE clients."""
    try:
        from app.sse_broadcaster import broadcaster
        await broadcaster.broadcast(task_id, "log", {"line": line})
    except Exception:
        pass


async def _run_with_lock(coro, task_id: str):
    """Wrapper that releases the run lock if the coroutine raises before spawning."""
    try:
        await coro(task_id)
    except Exception:
        release_run_lock(task_id)
        raise


@router.post("/{task_id}/run")
async def run_endpoint(task_id: str, background_tasks: BackgroundTasks):
    """Start init or execute depending on mode detection."""
    # Atomically acquire lock before any await
    if not acquire_run_lock(task_id):
        raise HTTPException(status_code=409, detail="Task is already running")

    try:
        task = await get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")

        mode = await detect_mode(Path(task["task_dir"]))

        if mode == "init":
            background_tasks.add_task(_run_with_lock, run_init, task_id)
        else:
            background_tasks.add_task(_run_with_lock, run_execute, task_id)

        return {"task_id": task_id, "mode": mode, "started": True}
    except HTTPException:
        release_run_lock(task_id)
        raise
    except Exception:
        release_run_lock(task_id)
        raise


@router.post("/{task_id}/loop")
async def loop_endpoint(task_id: str, background_tasks: BackgroundTasks):
    """Run a single execute iteration."""
    if not acquire_run_lock(task_id):
        raise HTTPException(status_code=409, detail="Task is already running")

    try:
        task = await get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")

        if task["status"] not in ("execute", "done"):
            raise HTTPException(status_code=400, detail="Task must be in execute status")

        background_tasks.add_task(_run_with_lock, run_execute, task_id)
        return {"task_id": task_id, "started": True}
    except HTTPException:
        release_run_lock(task_id)
        raise
    except Exception:
        release_run_lock(task_id)
        raise


@router.post("/{task_id}/auto-loop")
async def auto_loop_endpoint(task_id: str, background_tasks: BackgroundTasks):
    """Loop continuously until all features pass or cancelled."""
    if not acquire_run_lock(task_id):
        raise HTTPException(status_code=409, detail="Task is already running")

    try:
        task = await get_task(task_id)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")

        if task["status"] not in ("execute", "done"):
            raise HTTPException(status_code=400, detail="Task must be in execute status")
    except HTTPException:
        release_run_lock(task_id)
        raise
    except Exception:
        release_run_lock(task_id)
        raise

    # Track a cancel event for this task
    from app.loop_runner import _auto_loop_cancel
    cancel_ev = asyncio.Event()
    _auto_loop_cancel[task_id] = cancel_ev

    task_dir = Path(task["task_dir"])

    async def auto_loop():
        prev_passing: set[str] = _get_passing_set(task_dir)
        consecutive_no_progress = 0
        consecutive_failures = 0
        iterations = 0
        try:
            more = True
            while more and not cancel_ev.is_set() and iterations < _MAX_AUTO_LOOP_ITERATIONS:
                iterations += 1
                more = await run_execute(task_id)

                curr_passing = _get_passing_set(task_dir)

                if curr_passing != prev_passing:
                    # Forward progress made (any change in passing set) — reset stall counter
                    consecutive_no_progress = 0
                    consecutive_failures = 0
                    prev_passing = curr_passing
                else:
                    consecutive_no_progress += 1

                if consecutive_no_progress >= _MAX_NO_PROGRESS_ITERATIONS:
                    await _emit_auto_log(task_id,
                        f"\n[agent-loop] Auto-loop stopped: "
                        f"{_MAX_NO_PROGRESS_ITERATIONS} iterations with no change in passing features. "
                        f"The current feature may need manual intervention.\n")
                    break

                if more and not cancel_ev.is_set():
                    if consecutive_no_progress > 0:
                        # Exponential backoff on stall: 1s, 2s, 4s, 8s, ... capped
                        delay = min(2 ** (consecutive_no_progress - 1), _MAX_BACKOFF_SECONDS)
                        await _emit_auto_log(task_id,
                            f"[agent-loop] No progress for {consecutive_no_progress} iteration(s). "
                            f"Waiting {delay}s before retry.\n")
                        await _cancel_aware_sleep(cancel_ev, delay)
                    else:
                        await _cancel_aware_sleep(cancel_ev, 1)

            if iterations >= _MAX_AUTO_LOOP_ITERATIONS:
                await _emit_auto_log(task_id,
                    f"\n[agent-loop] Auto-loop stopped: reached max "
                    f"{_MAX_AUTO_LOOP_ITERATIONS} iterations.\n")
        finally:
            _auto_loop_cancel.pop(task_id, None)

    background_tasks.add_task(auto_loop)
    return {"task_id": task_id, "started": True}


async def _cancel_aware_sleep(cancel_ev: asyncio.Event, seconds: float):
    """Sleep for `seconds` but wake early if cancelled."""
    try:
        await asyncio.wait_for(cancel_ev.wait(), timeout=seconds)
    except asyncio.TimeoutError:
        pass  # normal — sleep completed


@router.post("/{task_id}/cancel")
async def cancel_endpoint(task_id: str):
    """Cancel the running subprocess for a task.

    Restores the task's previous status (the one it had before execution started).
    Init-phase cancellation returns to 'chatting' so the user can retry.
    """
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    # Init phase should return to chatting, not stay in init
    if task["status"] == "init":
        previous_status = "chatting"
    else:
        previous_status = task["status"]

    # Signal auto-loop to stop even if no subprocess is running
    auto_loop_cancelled = cancel_auto_loop(task_id)

    if not is_running(task_id):
        # If we signalled an auto-loop to stop, that's a successful cancellation
        if auto_loop_cancelled:
            return {"task_id": task_id, "cancelled": True}
        # Not running and no auto-loop — nothing to cancel (not an error)
        return {"task_id": task_id, "cancelled": False, "detail": "Nothing to cancel"}

    cancelled = await runner_cancel_task(task_id, previous_status=previous_status)
    return {"task_id": task_id, "cancelled": cancelled}
