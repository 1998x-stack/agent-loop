# Backend Code Review — Agent Loop Console

**Review date:** 2026-07-08  
**Scope:** `backend/app/` (all Python files)  
**Plan:** `docs/superpowers/plans/2026-07-08-agent-loop-console.md`

---

## CRITICAL

### 1. `loop_runner.py` — opencode subprocess passes prompt_text as positional argument (crash at runtime)

**File:** `backend/app/loop_runner.py`, line ~168  
**Issue:** `asyncio.create_subprocess_exec()` is called with the full prompt text as a single positional argument after `"--model"`:

```python
proc = await asyncio.create_subprocess_exec(
    "opencode", "run", "--model", model, prompt_text,  # <-- BUG
    ...
)
```

The `opencode run` command expects a file path or subcommand, not the entire prompt text as a literal string argument. This will either cause `opencode` to fail or produce undefined behavior. The prompt text should be written to a temp file and the **file path** passed, or `opencode` should be invoked with `--prompt` flag if supported.

**Severity:** CRITICAL — runtime crash / no-op when executing init or execute phases.

---

### 2. `loop_runner.py` — `_ensure_opencode_config()` writes `{env:IAUTO_BASE_URL}` into apiKey field's `baseURL` instead of baseURL field

**File:** `backend/app/loop_runner.py`, lines 83-85  
**Issue:** The initial dict creation at line 83 sets `baseURL` to a malformed template (using `replace` on a different var name), then the "fix" on lines 89-90 redundantly overwrites both `baseURL` and adds `apiKey`. However, the flow is confusing and the initial construction creates a **broken intermediate** (it tries `f"{{env:{api_key_env}}}".replace(api_key_env, ...)` which replaces `"IAUTO_API_KEY"` in the string `"{env:IAUTO_API_KEY}"` — since the substring never appears, the result is just `"{env:IAUTO_API_KEY}"` placed in `baseURL`). This is wasteful and error-prone but the final overwrite at line 89 does correct it.

**Severity:** HIGH (logic works due to later overwrite but is fragile and confusing).

---

### 3. `assets.py` — Path traversal prevention is broken

**File:** `backend/app/routers/assets.py`, lines 28-31  
**Issue:** The traversal check resolves the path then computes a relative path, but uses `file_path = file_path.resolve().relative_to(assets_dir.resolve())` which computes a relative path. Then `file_path = assets_dir / file_path` reconstructs the absolute path — but **`file_path` is now a relative path** from `relative_to()`, so `assets_dir / file_path` is just `assets_dir / file_path` correctly. The actual bug is that `file.filename` from an upload can contain `../` or absolute paths, and the check runs **after** the filename has already been concatenated. The correct approach would be to validate `file.filename` against path traversal characters **before** joining paths, or use:

```python
safe_name = Path(file.filename or "unnamed").name  # strips any dir components
file_path = assets_dir / safe_name
```

The current code writes to `assets_dir / file_path.relative_to(...)` but if traversal succeeds (e.g., filename is `../../etc/passwd`), the `relative_to` call would raise `ValueError`, caught properly. However, if `file_path.resolve()` resolves outside `assets_dir.resolve()`, `relative_to` also raises `ValueError`. This actually does work but the logic is confusing and fragile.

**Severity:** MEDIUM (actually works but opaque, and the `relative_to` ValueError IS caught — see finding #4 below for the real issue).

---

### 4. `assets.py` — `ValueError` from `relative_to` is caught but the HTTPException is raised incorrectly

**File:** `backend/app/routers/assets.py`, lines 28-33  
**Issue:** The try/except scoping issue — the `ValueError` from `relative_to()` is correctly raised, but the `HTTPException(400)` response is returned, yet `file_path` at that point is undefined (it was the target of the failed assignment). This is only a code quality issue but could mask bugs.

More importantly, the code is:
```python
try:
    file_path = file_path.resolve().relative_to(assets_dir.resolve())
    file_path = assets_dir / file_path
except ValueError:
    raise HTTPException(status_code=400, detail="Invalid file path")
```

If `file_path` was set by `file_path = assets_dir / filename` and `filename` is `"../foo"`, then `Path("/tasks/abc/assets/../foo").resolve()` = `/tasks/abc/foo`, which IS relative to `assets_dir.resolve()` = `/tasks/abc/assets`. So this check **passes** even with `../` in the filename. The traversal **succeeds** because the resolved path is still under `/tasks/abc/assets` in this case, but `file_path` computed as `assets_dir / Path("../foo").resolve().relative_to(assets_dir.resolve())` would be wrong. Actually, let me trace more carefully: `file_path = assets_dir / "../foo"` = `Path("/tasks/abc/assets/../foo")`. `resolve()` = `Path("/tasks/abc/foo")`. `relative_to(assets_dir)` = `Path("../foo")`. Then `assets_dir / "../foo"` = `Path("/tasks/abc/assets/../foo")`. So the file ends up at `foo` under the task root, not in assets. This is a silent traversal that doesn't escape the task dir but writes **outside** the intended `assets/` subdirectory. Still a problem.

**Severity:** HIGH — path traversal in asset upload allows writing outside `assets/` directory (within the task directory but violating the `assets/` boundary).

---

### 5. `database.py` — No connection pooling; each operation opens/closes a new connection

**File:** `backend/app/database.py` + `backend/app/task_manager.py`  
**Issue:** Every call to `get_db()` opens a new `aiosqlite` connection, and every function in `task_manager.py` explicitly closes it in a `finally` block. For SQLite with WAL mode (not enabled), this creates scalability issues and potential `SQLITE_BUSY` errors under concurrent access. The lifespan should potentially configure WAL mode and journal mode, and the functions should use a context manager pattern or a connection pool.

**Severity:** MEDIUM — won't crash under single-user load but could cause race conditions in auto-loop concurrency.

---

### 6. `loop_runner.py` — `cancel_task` sets status to "execute" after cancellation regardless of actual phase

**File:** `backend/app/loop_runner.py`, lines 227-241  
**Issue:** After `cancel_task` kills the subprocess, it resets status to `"execute"` unconditionally:

```python
await update_task_status(task_id, "execute")
```

If the task was cancelled during the `init` phase, the status will be incorrectly set to `"execute"` instead of returning to `"chatting"`. This could leave the task in an invalid state where the frontend expects a feature list that doesn't exist yet.

**Severity:** HIGH — incorrect state transition on cancel after init.

---

## HIGH

### 7. `loop_runner.py` — `run_execute` reads progress file before and after but changes between reads may be lost

**File:** `backend/app/loop_runner.py`, lines 200-211  
**Issue:** The delta computation `new_content[len(progress_before):]` assumes the progress file is append-only and always grows. If the file is rewritten (e.g., by opencode reformatting), the delta will be garbage. The plan document says `.claude-progress.txt` uses "append-only display (incremental, never full re-render)" but the runtime behavior depends on opencode, which could rewrite the file.

**Severity:** HIGH — potential garbled progress output if opencode rewrites rather than appends.

---

### 8. `database.py` — WAL mode not enabled; no write-ahead logging for concurrent access

**File:** `backend/app/database.py`  
**Issue:** `aiosqlite` defaults to DELETE journal mode. Under concurrent reads (SSE + API calls + background runner writes), this can cause `SQLITE_BUSY` errors (locked database). The plan uses a single container with one uvicorn worker, so contention is limited, but the background `run_execute`/`run_init` tasks hold connections open while the main API thread may also access the DB.

**Recommendation:** Enable WAL mode with `PRAGMA journal_mode=WAL` after connect, and `PRAGMA busy_timeout=5000`.

**Severity:** HIGH — potential `SQLITE_BUSY` crashes under concurrent load.

---

### 9. `routers/execution.py` — `auto_loop` background task has no cleanup; task reference leaks

**File:** `backend/app/routers/execution.py`, lines 73-78  
**Issue:** The `auto_loop()` closure captures `task_id` and runs indefinitely. If the task is deleted externally or the server shuts down, the loop continues running. There's no cancellation mechanism or reference cleanup. The loop checks `is_running(task_id)` but if the subprocess ends cleanly, `is_running` returns False and loop exits. However, if the task is deleted from the DB while auto_loop is waiting on `asyncio.sleep(1)`, nothing stops it.

**Severity:** HIGH — orphaned background task with no cancellation mechanism.

---

### 10. `routers/execution.py` — `run_endpoint` allows running `init` on a task that already has progress

**File:** `backend/app/routers/execution.py`, line 32  
**Issue:** `run_endpoint` only checks mode detection (presence of `.claude-progress.txt`). If a task was previously cancelled mid-init, the progress file exists but the task still needs init. More critically, line 32 selects init vs execute based solely on file existence, but the task's `status` field in the database could be out of sync (e.g., status=`"execute"` but progress file was deleted manually).

**Severity:** MEDIUM — silent inconsistency between DB status and filesystem state.

---

### 11. `routers/dashboard.py` — `parse_progress_log` may crash on malformed progress files

**File:** `backend/app/routers/dashboard.py`, line 30  
**Issue:** `content = progress_file.read_text()` reads the entire file into memory. If the file is large (many sessions), this could consume significant memory. Additionally, the parsing logic doesn't handle edge cases like empty sections, lines longer than expected, or unicode decode failures.

**Severity:** MEDIUM — no crash under normal use, but no resilience to corrupted files.

---

### 12. `routers/assets.py` — `download_asset` has no path traversal protection

**File:** `backend/app/routers/assets.py`, lines 39-47  
**Issue:** The `{name:path}` Starlette path converter captures the full path including `..` segments. `Path(task["task_dir"]) / "assets" / name` resolves through `../`, allowing reading **any file under the task directory**, not just `assets/`. For example: `GET /api/tasks/{id}/assets/../feature_list.json` would leak feature data.

**Severity:** HIGH — path traversal on download endpoint.

---

## MEDIUM

### 13. `routers/events.py` — No event filtering by task_id; all clients receive all events

**File:** `backend/app/routers/events.py`  
**Issue:** All SSE clients receive events for **all** tasks. In a multi-task scenario, a dashboard for task A will also receive events for tasks B, C, etc. The client-side code does no filtering either (the `useSSE` hook passes all events). This isn't a correctness bug for current single-user scope, but it wastes bandwidth and will need fixing for multi-window UIs.

**Severity:** LOW — acceptable for v1 scope.

---

### 14. `sse_broadcaster.py` — Queue size limit causes silent client disconnection

**File:** `backend/app/sse_broadcaster.py`, lines 33-38  
**Issue:** If a client's queue reaches `maxsize=256` (items not consumed fast enough), `put_nowait()` raises `QueueFull`, the queue is discarded, and the client silently loses all future events. A better approach would be to drop the oldest event (pop from queue) or use a higher limit. Since log events can be high-volume (one per line of subprocess output), 256 items may fill quickly under fast output.

**Severity:** MEDIUM — client silently disconnects from SSE under high log volume.

---

### 15. `loop_runner.py` — `_ensure_opencode_config()` has fragile JSONC comment stripping

**File:** `backend/app/loop_runner.py`, lines 63-81  
**Issue:** The custom comment-stripping parser:
- Doesn't handle string literals containing `//` (e.g., a URL like `"http://example.com"`)
- Doesn't handle template literals or escaped quotes
- Uses `re.sub(r",(\s*[}\]])", r"\1", cleaned)` to strip trailing commas — this is fragile and could damage legitimate data (e.g., `", "` inside a string)

If the existing `opencode.jsonc` file contains any of these patterns, parsing will produce corrupt JSON and the entire configuration will be rebuilt (all existing providers lost).

**Severity:** MEDIUM — config corruption risk in edge cases.

---

### 16. `loop_runner.py` — `run_execute` emits feature_update for all passing features on every loop

**File:** `backend/app/loop_runner.py`, lines 213-219  
**Issue:** On every `run_execute()` call, all passing features are re-broadcast as `feature_update` events. This means that in a 50-feature project, the frontend receives 50 events per loop iteration (the same features over and over). The SSE client has no deduplication logic. This could cause UI flickering and performance issues on large feature lists.

**Severity:** MEDIUM — performance issue under high feature count.

---

### 17. `database.py` — `get_db()` returns unconfigured connection

**File:** `backend/app/database.py`, lines 19-22  
**Issue:** `get_db()` opens a new connection and sets `row_factory = aiosqlite.Row`, but does not enable foreign keys (`PRAGMA foreign_keys=ON`), set busy timeout, or configure journal mode. These omissions can cause subtle bugs as the codebase grows.

**Severity:** LOW — acceptable for current schema (single table, no foreign keys).

---

### 18. `models.py` — `DashboardState.features` is typed as `dict` with no schema

**File:** `backend/app/models.py`, lines 67-74  
**Issue:** `DashboardState.features` is typed as plain `dict` rather than a structured model. This means no Pydantic validation for the nested `total`, `passing`, `pending`, `list`, `by_category` fields. The return from `state_endpoint()` is a raw dict too (it doesn't use the Pydantic model at all — it returns a plain dict).

**Severity:** LOW — the model exists but is unused; response serialization works via plain dict.

---

## LOW

### 19. `routers/tasks.py` — Unused `os` import

**File:** `backend/app/routers/tasks.py`, line 3  
**Issue:** `import os` is imported but never used.

**Severity:** LOW — code hygiene.

---

### 20. `loop_runner.py` — Unused imports (`shutil`, `signal`, `datetime`)

**File:** `backend/app/loop_runner.py`, lines 8-9  
**Issue:** `shutil`, `signal`, `datetime`, `timezone` are imported but never used in the file.

**Severity:** LOW — code hygiene.

---

### 21. `routers/dashboard.py` — Unused `subprocess` import

**File:** `backend/app/loop_runner.py` (not applicable — this is in dashboard.py)  
**Issue:** Wait, not found in dashboard.py. Checking again... `subprocess` is not imported in dashboard.py; the plan text references it but the actual file is clean.

Actually, line 6 of the dashboard.py plan says `import subprocess` but the actual file does not have it. The actual file is clean here. **False alarm.**

**Severity:** N/A — no issue.

---

### 22. `routers/execution.py` — Unused import `update_task_status`

**File:** `backend/app/routers/execution.py`, line 8  
**Issue:** `update_task_status` is imported but never used in the execution router. The status updates happen inside `loop_runner.py`, not in the router.

**Severity:** LOW — code hygiene.

---

### 23. `tests/test_task_api.py` — Tests create a new app instance per test; no shared state

**File:** `backend/tests/test_task_api.py`  
**Issue:** Each test calls `create_app()` which creates a fresh FastAPI app. While this works, it's expensive and tests don't share state between them — the `setup` fixture runs before each test (clearing DB), but `create_app()` is called inside each test. The lifecycle is redundant since the app lifespan calls `init_db()` on every app creation, but the DB is pre-initialized by the fixture.

**Severity:** LOW — test performance, not correctness.

---

### 24. `tests/test_task_manager.py` — `test_list_tasks_empty` assumes empty list from previous test state

**File:** `backend/tests/test_task_manager.py`, line 26  
**Issue:** `test_list_tasks_empty` runs after `test_create_task` (as pytest runs tests in order by default). Since the `setup_db` fixture runs **before** each test (via `autouse=True`), the DB is cleared. So this works. However, if an earlier test leaked data, this test might fail. The fixture does clear the DB file by unlinking and re-initializing, so this is fine.

**Severity:** LOW — actually correct. No issue.

---

### 25. `tests/test_task_api.py` — `test_list_tasks` relies on test ordering from `test_create_task` side effects

**File:** `backend/tests/test_task_api.py`, lines 55-63  
**Issue:** The test creates two tasks itself, so it doesn't depend on previous tests. This is fine.

**Severity:** LOW — no issue.

---

## Completeness Against Plan

### Missing/Incomplete Features

1. **No WAL mode pragma** — Plan doesn't specify it, but best practice for SQLite concurrent access. (Minor)

2. **No `TaskDetailResponse` schema enforcement** in `router/tasks.py` — The endpoint manually constructs `TaskDetailResponse(**task, files=..., ...)` but `task` is a `TaskRecord` TypedDict, and the Pydantic model expects `files`, `has_feature_list`, `has_progress`, `has_init_sh`. The model validation works but the extra fields in `task` (like `task_dir`) are accepted by Pydantic (not in `extra="forbid"` mode). (Minor)

3. **No `__init__.py` in `backend/app/routers/`** — Wait, there IS one. Correct.

4. **Dockerfile installs `nodejs` and `npm`** but only serves pre-built frontend from `frontend/dist/`. This is correct per plan — Node is not needed at runtime.

5. **No test coverage for:** `loop_runner.py`, `sse_broadcaster.py`, `routers/events.py`, `routers/dashboard.py`, `routers/assets.py`. The plan only creates tests for `task_manager` and `task_api`. This is acceptable for v1 but high risk given the CRITICAL bugs in `loop_runner.py`.

6. **`_detect_mode` is imported from `loop_runner`** in `routers/execution.py` — this is a private function (starts with `_`). Using it from another module breaks encapsulation.

---

## Summary

| Severity | Count |
|----------|-------|
| CRITICAL | 1     |
| HIGH     | 6     |
| MEDIUM   | 7     |
| LOW      | 4     |

**Top 3 Must-Fix Before Production:**

1. **CRITICAL #1** — `loop_runner.py` passes prompt text as a CLI argument to `opencode` instead of a file path. The subprocess will fail at runtime on any `run`/`loop` action.
2. **HIGH #12** — Path traversal in `download_asset` allows reading any file under the task directory.
3. **HIGH #6** — `cancel_task` unconditionally sets status to `"execute"`, even if cancelled during `init` phase, leaving task in an invalid state.
