"""opencode subprocess runner for init and execute phases."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Dict

from app.task_manager import get_task, update_task_status

# Running subprocesses keyed by task_id.
# Value is None (placeholder before spawn) or asyncio.subprocess.Process.
_running: Dict[str, asyncio.subprocess.Process | None] = {}

# Auto-loop cancellation flags: task_id -> asyncio.Event
_auto_loop_cancel: Dict[str, asyncio.Event] = {}


def acquire_run_lock(task_id: str) -> bool:
    """Atomically acquire the execution lock for a task.

    Sets a None placeholder in _running to block concurrent execution.
    Returns True if the lock was acquired, False if already held.

    The caller MUST call release_run_lock() on error paths before the
    subprocess spawns, or let _run_opencode replace the placeholder
    with the real process.
    """
    if task_id in _running:
        return False
    _running[task_id] = None  # placeholder
    return True


def release_run_lock(task_id: str) -> None:
    """Release the execution lock (error paths before subprocess spawn)."""
    _running.pop(task_id, None)


def is_running(task_id: str) -> bool:
    """Check if a subprocess (or placeholder) is registered for the given task."""
    return task_id in _running


def cancel_auto_loop(task_id: str) -> bool:
    """Signal an auto-loop to stop after the current iteration. Returns True if was looping."""
    ev = _auto_loop_cancel.get(task_id)
    if ev is None:
        return False
    ev.set()
    return True


def _get_sse():
    """Lazy import to avoid circular dependency."""
    from app.sse_broadcaster import broadcaster
    return broadcaster


async def _emit_log(task_id: str, line: str):
    """Emit a log line to SSE clients."""
    try:
        await _get_sse().broadcast(task_id, "log", {"line": line.rstrip()})
    except Exception:
        pass  # SSE is best-effort; don't crash the runner


async def _emit_status(task_id: str, status: str):
    """Emit a status change to SSE clients."""
    try:
        await _get_sse().broadcast(task_id, "status", {"status": status})
    except Exception:
        pass  # SSE is best-effort; don't crash the runner


def _get_opencode_timeout() -> int:
    """Return the opencode subprocess timeout in seconds (configurable via env var)."""
    return int(os.environ.get("OPCODE_TIMEOUT", "1800"))


async def detect_mode(task_dir: Path) -> str:
    """Return 'init' if .claude-progress.txt missing, else 'execute'."""
    return "init" if not (task_dir / ".claude-progress.txt").exists() else "execute"


async def _snapshot_files(task_dir: Path) -> Dict[str, float]:
    """Return {relpath: mtime} for all non-ignored files under task_dir.

    Uses os.walk with topdown=True to prune ignored directories before
    descending, avoiding wasted I/O on node_modules, .git, etc.
    """
    ignore_dirs = {".git", ".codegraph", ".agent-loop", "__pycache__",
                   ".pytest_cache", "node_modules", "assets"}
    snapshot: Dict[str, float] = {}
    try:
        for root_str, dirs, files in os.walk(str(task_dir), topdown=True):
            # Prune ignored directories in-place so os.walk skips them
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            rel_root = Path(root_str).relative_to(task_dir)
            for fname in files:
                if fname == ".temp_prompt.md":
                    continue
                full_path = Path(root_str) / fname
                try:
                    rel = str(rel_root / fname) if rel_root != Path(".") else fname
                    snapshot[rel] = full_path.stat().st_mtime
                except OSError:
                    pass
    except Exception:
        pass
    return snapshot


async def _file_watch_loop(task_id: str, task_dir: Path, stop: asyncio.Event):
    """Periodically scan task_dir for file changes and emit file_watch SSE events.

    Runs concurrently with the opencode subprocess.  Emits a summary of
    new/modified files every 10 seconds so the frontend can show progress
    during the otherwise invisible dead zone between agent start and commit.
    """
    prev = await _snapshot_files(task_dir)
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=10.0)
            break  # stop was set
        except asyncio.TimeoutError:
            pass  # normal — time to scan

        curr = await _snapshot_files(task_dir)

        new_files = [p for p in curr if p not in prev]
        modified = [p for p in curr if p in prev and curr[p] != prev[p]]
        deleted = [p for p in prev if p not in curr]

        if new_files or modified or deleted:
            await _get_sse().broadcast(task_id, "file_watch", {
                "new": new_files,
                "modified": modified,
                "deleted": deleted,
            })

        prev = curr


async def _run_opencode(task_id: str, task_dir: Path, prompt_file: str) -> int:
    """Run opencode with a prompt. Returns exit code.

    Builds an anchored prompt with the working directory and project name
    so the model stays in the task directory instead of wandering to
    other projects on the filesystem.  Passes the prompt via stdin to
    avoid ARG_MAX command-line length limits and /proc exposure.

    Reads stdout/stderr line by line and emits via SSE.
    Runs a concurrent file-watch loop to bridge the dead zone between
    agent start and final commit.
    """
    task = await get_task(task_id)
    if task is None:
        return 1

    prompt_path = task_dir / "prompts" / prompt_file
    if not prompt_path.exists():
        await _emit_log(task_id, f"[ERROR] Prompt file not found: {prompt_path}")
        return 1

    model = "agent-loop/standard"

    prompt_text = prompt_path.read_text()

    # Read user's project description if they wrote one in the ChatView
    desc_path = task_dir / "prompts" / "description.md"
    user_description = ""
    if desc_path.exists():
        user_description = desc_path.read_text().strip()

    # Anchor the model to the task directory and provide project context.
    # Use the user's description if available; otherwise provide a stub
    # so the init agent can infer from the task name.
    if user_description:
        project_context = (
            f"## Project Description (from user)\n\n"
            f"{user_description}\n\n"
            f"Follow the user's description above. Be thorough — create "
            f"features covering setup, core functionality, error handling, "
            f"edge cases, testing, and polish."
        )
    else:
        project_context = (
            f"## Project Description (inferred)\n\n"
            f"Build a complete, production-quality application called "
            f"\"{task['name']}\". Infer the project type, architecture, "
            f"features, and tech stack from the name. Be thorough — create "
            f"features covering setup, core functionality, error handling, "
            f"edge cases, testing, and polish."
        )

    anchored_prompt = (
        f"Working directory (you MUST create all files here): {task_dir}\n"
        f"Project to build: {task['name']}\n"
        f"Do NOT navigate to other directories. "
        f"This directory is the project root.\n\n"
        f"{prompt_text}\n\n"
        f"{project_context}"
    )

    # Pass the prompt via stdin to avoid ARG_MAX limits and /proc exposure
    proc = await asyncio.create_subprocess_exec(
        "opencode", "run", "--model", model,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=str(task_dir),
    )

    # Replace placeholder (or stale entry) with actual process
    _running[task_id] = proc

    # Feed prompt via stdin
    try:
        proc.stdin.write(anchored_prompt.encode())
        await proc.stdin.drain()
        proc.stdin.close()
    except Exception:
        pass  # best-effort; process may have already exited

    # Start concurrent file-watch loop to bridge the dead zone
    watch_stop = asyncio.Event()
    watch_task = asyncio.create_task(_file_watch_loop(task_id, task_dir, watch_stop))

    try:
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            decoded = line.decode("utf-8", errors="replace")
            await _emit_log(task_id, decoded)

        await asyncio.wait_for(proc.wait(), timeout=_get_opencode_timeout())
        return proc.returncode
    except asyncio.TimeoutError:
        await _emit_log(task_id, f"\n[agent-loop] Timed out after {_get_opencode_timeout()}s — terminating\n")
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
        return 124  # standard timeout exit code
    finally:
        _running.pop(task_id, None)
        # Signal the file-watch loop to stop but don't await it —
        # avoids blocking cancellation on directory scan time.
        watch_stop.set()


async def run_init(task_id: str) -> None:
    """Run the Initializer Agent for a task."""
    task = await get_task(task_id)
    if task is None:
        return

    task_dir = Path(task["task_dir"])

    await update_task_status(task_id, "init")
    await _emit_status(task_id, "init")

    await _emit_log(task_id, "[agent-loop] Initializer Agent starting...\n")
    exit_code = await _run_opencode(task_id, task_dir, "init.md")

    if exit_code == 0:
        # Verify the init agent actually produced the required output.
        # opencode can exit 0 without creating files if the model
        # responded but didn't execute tool calls (e.g., API misconfiguration).
        feature_file = task_dir / "feature_list.json"
        if not feature_file.exists():
            await _emit_log(task_id,
                "\n[agent-loop] Init returned success but feature_list.json was not created. "
                "The model may not have executed tool calls. Returning to chatting.\n")
            await update_task_status(task_id, "chatting")
            await _emit_status(task_id, "chatting")
            return

        # Validate that feature_list.json is valid JSON before transitioning
        try:
            json.loads(feature_file.read_text())
        except (json.JSONDecodeError, OSError) as e:
            await _emit_log(task_id,
                f"\n[agent-loop] Init created feature_list.json but it is invalid: {e}. "
                "Returning to chatting.\n")
            await update_task_status(task_id, "chatting")
            await _emit_status(task_id, "chatting")
            return

        await update_task_status(task_id, "execute")
        await _emit_status(task_id, "execute")
        await _emit_log(task_id, "\n[agent-loop] Init complete. Ready for execute.\n")

        # Emit progress delta for init session
        progress_file = task_dir / ".claude-progress.txt"
        if progress_file.exists():
            content = progress_file.read_text()
            await _get_sse().broadcast(task_id, "progress", {"delta": content})

        # Emit feature list
        try:
            data = json.loads(feature_file.read_text())
            await _get_sse().broadcast(task_id, "feature_list", {"data": data})
        except (json.JSONDecodeError, OSError) as e:
            await _emit_log(task_id, f"[agent-loop] Failed to parse feature_list.json: {e}\n")
    else:
        # Init failed — return to chatting so user can adjust
        await update_task_status(task_id, "chatting")
        await _emit_status(task_id, "chatting")
        await _emit_log(task_id, f"\n[agent-loop] Init failed (exit {exit_code})\n")


async def run_execute(task_id: str) -> bool:
    """Run one Execute Agent iteration. Returns True if more features pending."""
    task = await get_task(task_id)
    if task is None:
        return False

    task_dir = Path(task["task_dir"])

    # Read progress before running
    progress_before = ""
    progress_file = task_dir / ".claude-progress.txt"
    if progress_file.exists():
        progress_before = progress_file.read_text()

    # Read feature list before running to detect newly-passing features
    features_before: set[str] = set()
    feature_file = task_dir / "feature_list.json"
    if feature_file.exists():
        try:
            data_before = json.loads(feature_file.read_text())
            features_before = {f["id"] for f in data_before["features"] if f["passes"]}
        except (json.JSONDecodeError, OSError, KeyError) as e:
            await _emit_log(task_id, f"[agent-loop] Failed to read feature_list.json: {e}\n")

    await _emit_log(task_id, "[agent-loop] Execute Agent starting...\n")
    exit_code = await _run_opencode(task_id, task_dir, "execute.md")

    if exit_code == 0:
        await _emit_log(task_id, "\n[agent-loop] Execute complete.\n")

        # Emit progress delta — handles append (normal) and truncation (edge case)
        if progress_file.exists():
            new_content = progress_file.read_text()
            if len(new_content) > len(progress_before):
                # Normal case: new lines appended
                delta = new_content[len(progress_before):]
                await _get_sse().broadcast(task_id, "progress", {"delta": delta})
            elif len(new_content) < len(progress_before):
                # File was truncated — emit full content as replacement
                await _get_sse().broadcast(task_id, "progress", {"delta": new_content})
            elif new_content != progress_before:
                # Same length but different content — emit full as replacement
                await _get_sse().broadcast(task_id, "progress", {"delta": new_content})

        # Emit feature updates — only newly-passing features
        if feature_file.exists():
            try:
                data = json.loads(feature_file.read_text())
            except (json.JSONDecodeError, OSError) as e:
                await _emit_log(task_id, f"[agent-loop] Failed to parse feature_list.json: {e}\n")
                return True  # more pending — can't determine state
            pending = [f for f in data["features"] if not f["passes"]]

            # Only emit for features that newly became passing
            for feat in data["features"]:
                if feat["passes"] and feat["id"] not in features_before:
                    await _get_sse().broadcast(
                        task_id, "feature_update",
                        {"feature_id": feat["id"], "passes": True}
                    )

            if not pending:
                await update_task_status(task_id, "done")
                await _emit_status(task_id, "done")
                await _emit_log(task_id, "\nALL DONE — all features passing\n")
                return False
            else:
                await _emit_log(task_id, f"\n{pending[0]['id']} next — {len(pending)} pending\n")
                return True
        return False
    else:
        await _emit_log(task_id, f"\n[agent-loop] Execute failed (exit {exit_code})\n")
        return True  # More pending (the same feature)


async def cancel_task(task_id: str, previous_status: str = "execute") -> bool:
    """Cancel a running task's subprocess.

    Args:
        task_id: The task to cancel.
        previous_status: Status to restore after cancellation (default 'execute').

    Returns True if a process was killed or placeholder was cleared.
    """
    # Signal any auto-loop to stop
    cancel_auto_loop(task_id)

    if task_id not in _running:
        return False

    proc = _running[task_id]

    # Handle placeholder (lock acquired but subprocess not yet spawned)
    if proc is None:
        _running.pop(task_id, None)
        await update_task_status(task_id, previous_status)
        await _emit_status(task_id, previous_status)
        await _emit_log(task_id, "\n[agent-loop] Cancelled before start.\n")
        return True

    killed = False
    try:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
        await _emit_log(task_id, "\n[agent-loop] Cancelled by user.\n")
        killed = True
    except Exception:
        await _emit_log(task_id, "\n[agent-loop] Cancel error — process may be in unexpected state.\n")
    finally:
        _running.pop(task_id, None)
        # Always restore status on cancel, even on error
        await update_task_status(task_id, previous_status)
        await _emit_status(task_id, previous_status)

    return killed
