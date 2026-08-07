# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Agent Loop Console is a Docker-deployed web application that provides a visual control panel for an AI agent coding loop. Users create tasks, and the system iteratively runs an Initializer Agent (to scope features) followed by Execute Agents (to implement one feature per iteration) via the opencode CLI.

Single Docker container. FastAPI backend serves both REST API and a React SPA from static files. Real-time updates via SSE — no polling.

## Development Commands

### Backend (Python 3.12 + FastAPI)

```bash
# Start dev server (frontend dev proxy forwards /api to this)
cd backend && uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080 --reload

# Run all tests
cd backend && python -m pytest tests/ -v

# Run a single test file
cd backend && python -m pytest tests/test_task_manager.py -v

# Run a single test
cd backend && python -m pytest tests/test_task_manager.py::test_create_task -v
```

### Frontend (React 18 + TypeScript + Vite)

```bash
cd frontend && npm run dev       # Dev server with HMR, proxies /api to :8080
cd frontend && npm run build     # Production build (TypeScript check + Vite bundle)
```

### Docker

```bash
docker-compose up -d             # Build and start container on :8080
# Required env: IAUTO_API_KEY
# Optional env: IAUTO_BASE_URL, IAUTO_MODEL, CONSOLE_PORT
```

## Architecture

### Task Lifecycle

```
chatting → init → execute → done
```

- **chatting**: User creates task, writes project description, optionally uploads assets and edits prompts. Tasks can be deleted in this state.
- **init**: opencode subprocess runs with `init.md` prompt → produces `feature_list.json`, `init.sh`, `.claude-progress.txt`. On success, auto-transitions to `execute`. On failure, returns to `chatting`.
- **execute**: Idle state. User triggers single loop, auto-loop (continuous until done), or cancel.
- **done**: All features pass. Read-only dashboard view.

### Key Backend Modules

| Module | Role |
|--------|------|
| `app/main.py` | App factory, lifespan (DB init, orphan recovery, opencode config), mounts React SPA |
| `app/task_manager.py` | CRUD + lifecycle — creates task dirs with prompt templates, updates status |
| `app/loop_runner.py` | Spawns opencode as async subprocess, streams stdout via SSE, file-watch loop for progress detection in dead zones |
| `app/sse_broadcaster.py` | Module-level singleton fan-out with task-level filtering + wildcard subscribers, bounded queues with drop-oldest |
| `app/database.py` | aiosqlite wrapper, WAL mode, task table schema |
| `app/routers/tasks.py` | Task CRUD endpoints |
| `app/routers/execution.py` | Run/loop/auto-loop/cancel endpoints with atomic lock acquisition |
| `app/routers/dashboard.py` | State, features, timeline, artifacts, files, config endpoints |
| `app/routers/events.py` | SSE stream endpoint with keepalive pings |
| `app/routers/assets.py` | File upload/download + prompt CRUD |
| `app/prompts/init.md` | Initializer Agent prompt — scopes project, creates feature_list.json |
| `app/prompts/execute.md` | Execute Agent prompt — implements one feature per session |

### Key Frontend Modules

| Module | Role |
|--------|------|
| `src/App.tsx` | Top-level routing + SSE orchestration. `TaskRouter` switches between `ChatView` (chatting status) and `DashboardView` (all other statuses) |
| `src/api/client.ts` | Typed fetch wrapper for all REST endpoints |
| `src/hooks/useSSE.ts` | EventSource hook connecting to `/api/events`, dispatches typed events to a callback |
| `src/types/index.ts` | All TypeScript interfaces (TaskSummary, Feature, DashboardState, SSEEvent, etc.) |

### SSE Data Flow

SSE broadcasts carry a monotonically increasing sequence number. Events: `status`, `progress`, `feature_update`, `feature_list`, `log`, `error`, `file_watch`. The hook in `useSSE.ts` uses refs to avoid re-subscribing on callback changes. The broadcaster supports per-task subscriptions via `task_id` query param plus wildcard listeners (dashboard overview).

### Execution Concurrency

`loop_runner._running` is an in-memory dict that serves as both a lock and a process registry. `acquire_run_lock()` sets a `None` placeholder before any async work — this is checked synchronously, preventing races. `release_run_lock()` cleans up on error paths. At most one subprocess per task.

### Auto-Loop

`POST /api/tasks/{id}/auto-loop` runs execute in a loop. Stops on: all features passing, cancel signal, `CONSOLE_MAX_NO_PROGRESS` (default 3) consecutive iterations with no new passing features, or `CONSOLE_MAX_LOOP_ITERATIONS` (default 50) hard cap. Exponential backoff on stall: 1s → 2s → 4s → … capped at `CONSOLE_MAX_BACKOFF_SECONDS` (default 30s).

### Orphan Recovery

On startup, `_recover_orphaned_tasks()` resets any task stuck in `init` or `execute` back to `chatting`, since the in-memory `_running` dict is empty and no actual process exists.

### KV-Cache Strategy

Prompt files (`init.md`, `execute.md`) are copied to the task directory at creation and remain stable across iterations. The only dynamic content per run is filesystem state (feature_list.json, .claude-progress.txt) — a small fraction of total context.

### Key Configurable Env Vars

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPCODE_TIMEOUT` | 1800 | opencode subprocess timeout (seconds) |
| `CONSOLE_MAX_LOOP_ITERATIONS` | 50 | Auto-loop hard cap |
| `CONSOLE_MAX_NO_PROGRESS` | 3 | Auto-loop stall threshold |
| `CONSOLE_MAX_BACKOFF_SECONDS` | 30 | Auto-loop backoff cap |
| `CONSOLE_MAX_UPLOAD_BYTES` | 104857600 | Max file upload (100MB) |
| `CONSOLE_MAX_PROMPT_BYTES` | 102400 | Max prompt content size (100KB) |

### Test Pattern

Tests use `httpx.ASGITransport` for endpoint tests and direct module imports for unit tests. Each test module overrides `DB_PATH` and `TASKS_ROOT_DEFAULT` to `/tmp/` paths and runs `init_db()` in setup. Frontend has no test suite yet.
