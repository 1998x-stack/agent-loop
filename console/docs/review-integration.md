# Agent Loop Console — Integration & Edge-Case Review

**Date**: 2026-07-08
**Reviewer**: Subagent (integration/edge-case audit)
**Scope**: Spec (design.md), Plan (implementation plan), all backend Python, Dockerfile, entrypoint.sh, docker-compose.yml, .dockerignore, .gitignore, frontend code

---

## Finding 1 — [CRITICAL] Task 5 (loop_runner) and beyond are incomplete

**What**: The plan defines 17 tasks. Only Tasks 1–4 have commits (confirmed in `.superpowers/sdd/progress.md`). Tasks 5–17 are not implemented. The actual codebase is **severely incomplete** relative to both the plan and the spec.

**Evidence**:
- `.superpowers/sdd/progress.md`: "Task 1: complete" through "Task 4: complete". No mention of Tasks 5+.
- `backend/app/loop_runner.py` exists but the `backend/app/sse_broadcaster.py` it depends on also exists — these were likely created outside the structured plan execution. However, the frontend (`App.tsx`, `DashboardView.tsx`, `ChatView.tsx`, `useSSE.ts`, `client.ts`, types) is written but **potentially untested against the running backend**.
- `docker-compose.yml`, `Dockerfile`, `entrypoint.sh` exist but were not built/tested.
- No `.superpowers/sdd/task-5-brief.md` onwards exist as reports, suggesting the subagent-driven development stopped at Task 4.

**Impact**: The project is a partial skeleton. A `docker build` will fail because `frontend/dist/` does not exist (the `Dockerfile` `COPY frontend/dist/` will error).

**Fix**: Complete the remaining 13 tasks before any production use.

---

## Finding 2 — [CRITICAL] Dockerfile will fail: `frontend/dist/` not present

**What**: The `Dockerfile` has `COPY frontend/dist/ /app/frontend/dist/` but this directory does not exist (and is in `.gitignore`). There is no build step in the Dockerfile.

```
Dockerfile (line ~14):
COPY frontend/dist/ /app/frontend/dist/
```

If `npm run build` hasn't been run, `frontend/dist/` is absent and `docker build` errors with "COPY failed: file not found in build context".

**Impact**: `docker build` fails out of the box. Even with the dist folder, it's stale unless rebuilt.

**Fix**: Add a frontend build stage to the Dockerfile:
```dockerfile
FROM node:18 AS frontend-builder
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.11-slim
...
COPY --from=frontend-builder /build/dist/ /app/frontend/dist/
```

---

## Finding 3 — [HIGH] SSE event payload parsing in frontend `useSSE.ts` drops keepalive pings incorrectly

**What**: The `EventSource` `onmessage` handler parses every message as `SSEEvent` JSON. But the SSE endpoint (`backend/app/routers/events.py`) sends keepalive pings as `{"event":"ping"}` in the data field, which **should** parse fine. However, the `try { JSON.parse } catch` block in `useSSE.ts` will silently discard any non-JSON or unexpected format.

More critically: **the SSE endpoint serializes the full payload as JSON-in-JSON**: `yield {"data": payload}` where `payload` is already a JSON string. The frontend receives `{ data: '{"task_id":"...","event":"log","data":{...}}' }`. The `onmessage` handler gets `msg.data` as the raw string — but then does `JSON.parse(msg.data)` which returns `{ data: '{"task_id":"...","event":"log","data":{...}}' }`. The frontend then tries to use this as an `SSEEvent`, but the structure is **wrong**: it has a `data` property containing a string, not `{ task_id, event, data }` at the top level.

The `EventSourceResponse` sends each `yield` dict as an SSE field. So `yield {"data": payload}` sends `data: {"task_id":"...","event":"log","data":{...}}`. Then `msg.data` is `{"task_id":"...","event":"log","data":{...}}` — which **is** parseable as `SSEEvent`. So this actually works, but the nested `data` key within the top-level `data` value is confusing and fragile.

**Impact**: Real-time updates may silently break if the SSE format changes. The nested JSON-in-JSON pattern is fragile.

**Fix**: Simplify — use sse-starlette's event mechanism:
```python
yield {"event": event_name, "data": json.dumps(...)}
```
And in the frontend, listen per `event` type with `es.addEventListener('status', ...)` instead of `onmessage`.

---

## Finding 4 — [HIGH] `auto_loop` has no cancellation mechanism (race condition)

**What**: In `backend/app/routers/execution.py`, `auto_loop_endpoint` spawns a background task that loops:
```python
async def auto_loop():
    more = True
    while more and is_running(task_id):
        more = await run_execute(task_id)
        await asyncio.sleep(1)
```

The cancellation check `is_running(task_id)` **will never be True** after `run_execute` finishes, because `_run_opencode` pops the task from `_running` in its `finally` block. So `is_running(task_id)` is only True *during* `run_execute`, and by the time the `while` condition re-checks, the process is done and `_running` is empty. The loop will run **forever** (or until `run_execute` returns False), and cancelling via `POST /cancel` will only kill the subprocess within `run_execute`, not the `auto_loop` task itself.

**Impact**: The `auto_loop` background task cannot be cancelled between iterations. `POST /cancel` only works during active subprocess execution. The `is_running(task_id)` guard in the while condition is effectively dead code.

**Fix**: Add an explicit cancellation flag:
```python
_running_auto_loop: Dict[str, asyncio.Event] = {}

# In cancel_task:
if task_id in _running_auto_loop:
    _running_auto_loop[task_id].set()
    del _running_auto_loop[task_id]
```

---

## Finding 5 — [HIGH] No DB locking / concurrent access safety

**What**: Multiple request handlers open connections via `get_db()`, use them, and call `await db.close()`. The `aiosqlite` library handles this within a single thread reasonably, but:

1. `BackgroundTasks` run in the same event loop — `run_init` and `run_execute` call `update_task_status()` and `get_task()` which open/close their own connections. This is fine for SQLite with WAL, but there's no error handling for `database is locked` errors.

2. The `init_db()` call during startup creates a connection, creates tables, and closes. If any concurrent startup request arrives before it completes, the table may not exist yet.

3. No WAL mode pragma is set: `PRAGMA journal_mode=WAL;` would prevent most `database is locked` errors under concurrent access.

**Fix**: Add WAL mode after initializing tables:
```python
await db.execute("PRAGMA journal_mode=WAL;")
```
Also, add a primitive connection pool or at least retry logic in `get_db()` for locked errors.

---

## Finding 6 — [HIGH] `_ensure_opencode_config` has conflicting logic

**What**: In `loop_runner.py`, the `_ensure_opencode_config()` function:
1. Reads existing config (if any) 
2. Checks if `agent-loop` provider is already configured with the correct `baseURL`
3. If not, constructs a provider block with `{env:IAUTO_BASE_URL}` and `{env:IAUTO_API_KEY}`
4. **But** the `entrypoint.sh` already writes this exact config on container startup

This means:
- `_ensure_opencode_config()` is redundant when running in Docker (entrypoint.sh does it)
- When running outside Docker, it may re-run unnecessarily or corrupt the JSON (the JSONC comment-stripping logic is fragile — see Finding 7)
- The config writing in `_ensure_opencode_config()` uses `json.dumps` which produces `true`/`false` (lowercase JSON), but opencode.jsonc is a JS-like format that technically accepts JSON. This is probably fine, but the round-trip through comment-stripping → JSON parse → JSON dump could lose formatting.

**Impact**: Unnecessary code that may fight with entrypoint.sh. If the comment-stripping regex fails, the opencode config could be malformed.

**Fix**: Either remove `_ensure_opencode_config()` and rely solely on `entrypoint.sh`, or move the config writing entirely to the Python side and remove it from entrypoint.sh. Don't do both.

---

## Finding 7 — [MEDIUM] JSONC comment-stripping in `_ensure_opencode_config` is fragile

**What**: The comment-stripping code manually parses JSONC to remove `//` comments before passing to `json.loads`:
```python
if "//" in line:
    in_string = False
    clean = ""
    i = 0
    while i < len(line):
        if line[i] == '"' and (i == 0 or line[i - 1] != "\\"):
            in_string = not in_string
            clean += line[i]
        elif line[i : i + 2] == "//" and not in_string:
            break
        else:
            clean += line[i]
        i += 1
    line = clean
```

This does not handle:
- `//` inside strings containing URLs like `"baseURL": "http://example.com//path"`
- Regex patterns in strings
- Template literals (JavaScript) containing `//`
- Triple-quoted strings (if Python ever held opencode.jsonc)

**Impact**: In edge cases, the JSONC parser could strip valid content or fail to parse, causing `_ensure_opencode_config()` to overwrite existing config with a broken one.

**Fix**: Use a proper JSONC parser (e.g., `json5` Python package) or simply check if the file exists and has the right structure without parsing comments.

---

## Finding 8 — [MEDIUM] `_setup_task_directory` skips missing prompt source silently

**What**: In `task_manager.py`:
```python
for name in ("init.md", "execute.md"):
    src = PROMPTS_SRC / name
    if src.exists():
        shutil.copy2(src, prompts_dir / name)
```

If either prompt file doesn't exist (e.g., due to missing build step, wrong working directory), the directory is created but the prompt file is missing. The task is created with `status: chatting`, but running it will fail with `[ERROR] Prompt file not found: ...` inside `_run_opencode`.

**Impact**: Silent partial failure — user creates a task, can't run it, no clear error at creation time.

**Fix**: Raise an exception if prompt files are missing:
```python
for name in ("init.md", "execute.md"):
    src = PROMPTS_SRC / name
    if not src.exists():
        raise FileNotFoundError(f"Built-in prompt not found: {src}")
    shutil.copy2(src, prompts_dir / name)
```

---

## Finding 9 — [MEDIUM] Task name validation pattern is too restrictive

**What**: In `models.py`:
```python
name: str = Field(..., min_length=1, max_length=128,
                  pattern=r'^[a-zA-Z0-9_\-.]+$')
```

The character class `[a-zA-Z0-9_\-.]` allows hyphens and dots but:
- Names must start with one of these characters (no leading-digit restriction, actually) — so "123" is valid
- Dots are allowed but can collide with directory traversal if not sanitized: ".." passes validation, and "foo/bar" doesn't (slash not allowed) — so this is OK.
- But the `CreateTaskModal.tsx` has a **different, stricter** client-side regex:
  ```typescript
  if (trimmed && /^[a-zA-Z0-9_\-.]$/.test(trimmed)) {  // <-- MISSING +
  ```
  This only matches **single character** names due to missing `+` quantifier! A 2+ character name will fail the frontend check silently.

**Impact**: All names longer than 1 character are silently rejected by the frontend. The Create button allows clicking but `handleSubmit` does nothing for names like "my-app".

**Fix**: Change the client-side regex to `/^[a-zA-Z0-9_\-./` ~~`$`~~ `]+$/` — add the `+` quantifier.

---

## Finding 10 — [MEDIUM] `database.py` uses hardcoded `/tasks/console.db`

**What**: The database path is hardcoded:
```python
DB_PATH = Path("/tasks/console.db")
```

This is fine for Docker deployment where `/tasks` is a mounted volume. But:
- Tests override this via `db_mod.DB_PATH = Path(...)` — fragile monkey-patching
- Running locally without `/tasks/` directory requires manually creating it or setting DB_PATH
- If `/tasks/` is not mounted as a Docker volume, DB is **ephemeral** and lost on container restart
- The docker-compose.yml mounts `tasks_data` volume at `/tasks`, so SQLite DB and task directories share the same volume — good for persistence, but the DB could get very large if tasks are big

**Impact**: The monkey-patching in tests makes them brittle. No configuration option for DB path outside of Docker.

**Fix**: Add an environment variable: `CONSOLE_DB_PATH` with default `/tasks/console.db`. Use it in database.py instead of hardcoding.

---

## Finding 11 — [MEDIUM] Orphaned task directories on DB write failure

**What**: In `create_task()`:
```python
_setup_task_directory(task_dir)  # Creates directory + files on disk

db = await get_db()
try:
    await db.execute("INSERT INTO tasks ...")
    await db.commit()
finally:
    await db.close()
```

If the DB insert fails (e.g., SQLite constraint violation, disk full), the task directory has already been created on disk. The next retry with the same `task_id` will fail because `_setup_task_directory` uses `exist_ok=True` and the directory already exists but may be incomplete.

**Impact**: Orphaned task directories accumulate. A retry creates a new ID (different timestamp), so the original orphan is never cleaned up.

**Fix**: Create the directory only **after** the DB insert succeeds (or implement a cleanup step in the exception handler).

---

## Finding 12 — [MEDIUM] Concurrent `create_task` could produce duplicate IDs (race condition)

**What**: Task IDs are generated from `name + timestamp` with second granularity (`%H%M%S`):
```python
stamp = ts.strftime("%Y%m%d-%H%M%S")
return f"{name}-{stamp}"
```

If two tasks are created with the same name in the same second (unlikely but possible with parallel requests), they get the same ID. The second insert fails with a UNIQUE constraint violation on the DB, but the task directory was already created (see Finding 11).

**Impact**: Rare but possible. Could be exacerbated by automated tooling.

**Fix**: Append a random suffix or use UUID: `{name}-{timestamp}-{random4}`.

---

## Finding 13 — [MEDIUM] `delete_task` deletes directory then DB record (non-atomic)

**What**: `delete_task()` deletes the task directory first, then the DB record:
```python
if task_dir.exists():
    shutil.rmtree(task_dir)

db = await get_db()
try:
    await db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    await db.commit()
finally:
    await db.close()
```

If the DB delete fails (crash, power loss, disk error), the directory is gone but the DB record remains. A subsequent delete attempt will succeed for the DB record but the `_get_task` check passes (it only checks `status == "chatting"`). More critically, the `get_task_endpoint` will return a `500` because it tries to `task_dir.rglob("*")` on a nonexistent directory.

**Impact**: Database inconsistency — task record with a `task_dir` that no longer exists.

**Fix**: Delete DB record first, then delete directory. Or wrap in a transaction that spans both (using SQLite savepoint).

---

## Finding 14 — [LOW] `.dockerignore` is missing critical exclusions

**Current** `.dockerignore`:
```
/frontend/node_modules/
/frontend/dist/
__pycache__/
*.pyc
.venv/
.env
*.egg-info/
.pytest_cache/
```

**Missing**:
- `.git/` — adds significant build context size
- `.superpowers/` — internal dev files
- `docs/` — not needed in production image
- `.claude/` — dev config
- `frontend/node_modules/` — listed but as absolute path `/frontend/node_modules/` — the leading slash might not match `frontend/node_modules/` correctly depending on Docker version
- `*.md` — many docs in build context

**Impact**: Larger build context, slower builds.

---

## Finding 15 — [LOW] `entrypoint.sh` uses `cat` with quoted heredoc, preventing env var substitution

**What**: The entrypoint writes opencode config with a **quoted** heredoc marker `'OPENCODE_CONFIG'`:
```bash
cat > ~/.config/opencode/opencode.jsonc << 'OPENCODE_CONFIG'
...
  "baseURL": "{env:IAUTO_BASE_URL}",
  "apiKey": "{env:IAUTO_API_KEY}"
...
OPENCODE_CONFIG
```

The quoted heredoc means **no variable expansion** — which is actually **correct** here, because the `{env:IAUTO_BASE_URL}` syntax should be written literally. opencode resolves it at runtime.

However, if for some reason `~/.config/opencode/opencode.jsonc` already exists (e.g., from a previous container layer), the file is not overwritten:
```bash
if [ ! -f ~/.config/opencode/opencode.jsonc ]; then
```
This means if the config file was baked into the image, environment variable overrides at `docker run` time won't take effect.

**Impact**: Changing `IAUTO_BASE_URL` at runtime requires deleting this file first, which is not obvious.

**Fix**: Always overwrite the config file on container start, or at least check env vars match the existing config.

---

## Finding 16 — [LOW] Dockerfile installs `nodejs npm` but they're unused

**What**: The `Dockerfile` installs `nodejs npm` but the frontend is pre-built (copied as `frontend/dist/`). There's no runtime use for Node.js in the final container — opencode is installed via npm globally, so only `npm` is needed:
```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl nodejs npm && \
```

Installing `nodejs` and `npm` system packages just for `npm install -g opencode-ai` adds unnecessary bloat. `npm` can install from the Node.js repo's npm, but using `npm` from apt is fine.

**Impact**: Unnecessary dependencies increase image size.

---

## Finding 17 — [LOW] No healthcheck endpoint

**What**: Neither the spec nor the plan define a healthcheck endpoint. The Docker deployment has no `HEALTHCHECK` instruction. Production Docker deployments should have a `/health` endpoint that returns 200 when the app is ready.

**Impact**: Docker orchestration (swarm, compose, Kubernetes) can't detect when the container is ready.

**Fix**: Add `GET /api/health` returning `{"status": "ok"}`. Add `HEALTHCHECK --interval=30s --timeout=3s CMD curl -f http://localhost:8080/api/health || exit 1` to Dockerfile.

---

## Finding 18 — [LOW] No `startup.sh` equivalent for database migrations

**What**: The `lifespan` context creates the tasks table at every startup. There's no migration system. If the schema changes (e.g., adding a column), old databases will break. The `CREATE TABLE IF NOT EXISTS` only handles the initial case, not schema evolution.

**Impact**: Schema changes require manual migration or database wipe.

---

## Finding 19 — [LOW] `cancel_task` sets status to `"execute"` after cancellation

**What**: In `loop_runner.py`:
```python
await update_task_status(task_id, "execute")
await _emit_status(task_id, "execute")
```

When a running task is cancelled, its status is set to `execute` (idle). This is conflating the "active execution" state with the "ready for execution" state. After cancellation, the user might expect the status to be the pre-execution state (e.g., back to what it was before running).

**Impact**: Confusing UX — cancelled tasks show `execute` status but no subprocess is running.

---

## Finding 20 — [LOW] No timeout on opencode subprocess

**What**: `_run_opencode` in `loop_runner.py` runs opencode with no timeout. If opencode hangs (network issue, infinite loop in AI model), the subprocess runs forever. The subprocess is tracked only by `cancel_task` (which requires manual user action).

**Fix**: Add a configurable timeout (e.g., `OPCODE_TIMEOUT` env var) with a default value. Wrap the `proc.wait()` in `asyncio.wait_for()`.

---

## Finding 21 — [LOW] `_detect_mode` is exported but called in execution router

**What**: `_detect_mode` has a leading underscore (Python convention for private), but it's imported in `execution.py`:
```python
from app.loop_runner import (
    run_init,
    run_execute,
    cancel_task,
    is_running,
    _detect_mode,
)
```

This is a code smell. If the function is needed externally, rename it to `detect_mode`.

---

## Finding 22 — [LOW] `estimate_remaining` uses total elapsed / total sessions, not a rolling average

**What**: The `estimate_remaining` function divides total elapsed time by total session count to get average session duration. If the first session was 30 minutes and subsequent sessions are 5 minutes each, the average is skewed and the estimate is wrong (too high in this case).

**Impact**: Quality-of-life — estimate will be inaccurate for early sessions.

**Fix**: Use a rolling average of the last N sessions (e.g., last 3) for more responsive estimates.

---

## Finding 23 — [LOW] Frontend `connectionState` in `App.tsx` is hardcoded to `'closed'`

**What**: In `App.tsx`:
```typescript
const [connectionState] = useState<'connecting' | 'open' | 'closed'>('closed');
```

This is never updated — the `useSSE` hook's returned connectionState is ignored. The `StatusBar` always shows "Disconnected".

**Fix**: Wire up the `useSSE` return:
```typescript
const { connectionState } = useSSE(handleSSEEvent);
```

---

## Finding 24 — [LOW] `TaskRouter` creates separate `useSSE` per task page — multiple EventSource connections

**What**: Both `App.tsx` and `TaskRouter` call `useSSE(handleSSEEvent)`, creating **two simultaneous EventSource connections** to `/api/events`. This doubles server-side queue subscription.

**Impact**: Wasteful, but functionally harmless since SSE endpoints are idempotent.

**Fix**: Have only `App.tsx` subscribe, and pass events down via React context or a global event bus.

---

## Finding 25 — [LOW] No `404` catch-all on frontend routes

**What**: The React Router `<Routes>` only has:
```tsx
<Route path="/" element={<EmptyState />} />
<Route path="/task/:taskId" element={<TaskRouter />} />
```

Navigating to `/nonexistent` shows a blank page.

---

## Summary

| Severity | Count | Key Issues |
|----------|-------|------------|
| **CRITICAL** | 2 | Tasks 5–17 not implemented; Docker build fails without frontend dist |
| **HIGH** | 4 | auto_loop cancellation broken; no DB concurrency safety; `_ensure_opencode_config` conflicts with entrypoint; SSE event structure fragile |
| **MEDIUM** | 6 | Prompt copy silently fails; frontend regex missing `+`; orphaned dirs on DB failure; race in create_task; delete_task order; no DB path config |
| **LOW** | 13 | Build context bloat; healthcheck missing; no subprocess timeout; estimate skew; frontend connectionState; etc. |

**Overall**: The project is a work-in-progress with Tasks 1–4 (project scaffolding, DB/models, task manager, task API) implemented and tested. The backend app structure, Dockerfile, entrypoint, docker-compose, and frontend components exist but were **not verified as working together**. The core execution loop (opencode subprocess), SSE broadcast, dashboard API, asset upload, and all frontend interactivity are present in code but no tests confirm they operate correctly end-to-end. Production deployment is not yet possible.
