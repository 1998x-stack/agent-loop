# Agent Loop Python Package & Visualization Studio — Design Spec

**Date:** 2026-07-08
**Status:** approved
**Project:** `agent-loop/` — Python CLI wrapper + Web Dashboard

## 1. Motivation & Goals

### Problem

Currently, using Agent Loop requires manually copying the `loop/` directory into each project:

```bash
cp -r loop/ your-project/
cd your-project
./loop/run.sh "build a todo app"
```

This manual copy step is fragile — if `loop/` is updated upstream, each project carries a stale copy. There is no global CLI, no configuration management, and no visibility into loop progress beyond reading raw files.

### Goals

1. **Installable CLI** — `agent-loop` as a `pip install`-able Python package with `agent-loop` command available globally
2. **Zero manual copying** — prompts and logic embedded in the package, referenced at runtime
3. **Configuration management** — double-layer YAML config (global + project override) for model, API, loop settings
4. **Visualization Studio** — local web dashboard for monitoring init artifacts, loop progress, feature completion, and decisions
5. **Existing `loop/` untouched** — the original shell scripts remain as-is; the Python package is a parallel, independent addition

### Non-Goals

- Replacing `opencode` CLI — the Python package wraps `opencode`, it does not call LLM APIs directly
- Modifying `feature_list.json` schema
- Changing the two-agent prompt architecture
- Real-time streaming of opencode output (opencode output passes through to terminal, not parsed by the wrapper)
- Supporting multiple CLI backends (v1 is opencode-only)
- WebSocket push or server-sent events for dashboard (polling only in v1)
- Multi-project dashboard (single-project only in v1)
- Thinking/disabling thinking control (defer to opencode defaults)
- Notification hooks (Slack, email, webhook)

## 2. Architecture Overview

```
┌─────────────────────────────────────────────────────┐
│                  agent-loop (CLI)                     │
│  agent-loop -t "xxx" -n 100                          │
│  agent-loop dashboard                                │
│  agent-loop status                                   │
└──────────┬─────────────────────────────┬────────────┘
           │                             │
┌──────────▼──────────┐       ┌─────────▼─────────────┐
│   agent_loop/        │       │   dashboard/           │
│   • cli.py           │       │   • server.py (Flask)  │
│   • config.py        │       │   • api.py (REST)      │
│   • runner.py        │       │   • static/ (HTML/JS)  │
│   • prompts/         │       └───────────────────────┘
│     init.md           │
│     execute.md        │
└──────────┬──────────┘
           │ subprocess
┌──────────▼──────────┐
│  opencode run        │  ← 外部 CLI（系统 PATH）
│  --model deepseek/x  │
│  "<prompt>"           │
└─────────────────────┘
```

**Two independent subsystems** in one Python package:
- **CLI runner** (`agent_loop/`) — mode detection, config loading, opencode invocation, auto-loop control
- **Dashboard** (`dashboard/`) — Flask HTTP server, REST API, vanilla JS frontend with polling

## 3. Package Structure

```
agent-loop/                          # new directory, sibling to existing loop/
├── pyproject.toml
├── config.yaml                      # package-level defaults
├── agent_loop/
│   ├── __init__.py
│   ├── cli.py                       # click CLI entry point
│   ├── config.py                    # double-layer YAML config loader
│   ├── runner.py                    # mode detect → opencode invoke → loop
│   └── prompts/
│       ├── init.md                  # copy from loop/prompts/init.md
│       └── execute.md               # copy from loop/prompts/execute.md
├── dashboard/
│   ├── __init__.py
│   ├── server.py                    # Flask app factory + startup
│   ├── api.py                       # REST endpoints
│   ├── static/
│   │   ├── app.js                   # vanilla JS SPA
│   │   └── style.css
│   └── templates/
│       └── index.html               # Jinja2 template
└── tests/
    ├── test_config.py
    ├── test_runner.py
    └── test_dashboard.py
```

**Existing `loop/` directory is NOT modified.** The prompt files in `agent_loop/prompts/` are copies, maintained independently.

### Prompt Sync Strategy

`loop/prompts/` is the canonical source. A build-time script copies prompts into `agent_loop/prompts/`:

```python
# In pyproject.toml [build-system] or as a manual script
# Copy loop/prompts/*.md → agent_loop/prompts/
```

When prompts in `loop/prompts/` change:
1. Edit `loop/prompts/init.md` or `loop/prompts/execute.md`
2. Run `python scripts/sync_prompts.py` (or rebuild)
3. `agent_loop/prompts/` is updated

On `pip install -e .`, the editable install reads from the source tree, so the copied prompts in `agent_loop/prompts/` are used directly. For non-editable installs, prompts are bundled via `package_data`.

### Dependency Policy

**Runtime dependencies** (in `pyproject.toml` `[project].dependencies`):
- `click` — CLI framework
- `pyyaml` — YAML config parsing
- `flask` — dashboard HTTP server

**Dev-only dependencies** (`[project.optional-dependencies].dev`):
- `pytest` — testing

No other dependencies. No npm/build tooling for the dashboard frontend — vanilla HTML/CSS/JS only.

## 4. CLI Design

### Commands

| Command | Purpose |
|---------|---------|
| `agent-loop -t "desc"` | First run: initialize project (init mode) |
| `agent-loop` | Subsequent run: execute one feature (execute mode) |
| `agent-loop -n 100` | Auto-loop: execute up to 100 iterations |
| `agent-loop dashboard` | Start Visualization Studio on localhost:8080 |
| `agent-loop dashboard --port 9090 --no-open` | Custom port, don't open browser |
| `agent-loop status` | Print summary: feature counts, pending list, last session |
| `agent-loop config init` | Generate/reset global config template at `~/.config/agent-loop/config.yaml` |

### Mode Detection (replicates `loop/run.sh` logic)

```
agent-loop invoked
  │
  ├─ .claude-progress.txt exists?
  │   ├─ YES + -t passed  → ERROR: project already initialized
  │   ├─ YES + no -t      → EXECUTE mode
  │   ├─ NO  + -t passed  → INIT mode
  │   └─ NO  + no -t      → ERROR: need -t for first run
  │
  └─ EXECUTE mode
       ├─ 1. Check feature_list.json for pending features
       ├─ 2. If none → ALL DONE, exit 0
       ├─ 3. Select highest-priority pending feature (lowest priority number)
       ├─ 4. Inject execute.md prompt → opencode run
       ├─ 5. Check exit code
       ├─ 6. If iteration < max AND pending remain → goto 1
       └─ 7. Exit (0 = all done, 2 = max iterations reached)
```

### Exit Codes

| Code | Meaning |
|------|---------|
| 0 | All features passing, or single iteration completed successfully |
| 1 | Runtime error (opencode not found, config invalid, etc.) |
| 2 | Max iterations reached with pending features remaining |

### `agent-loop status` Output

```
Project: Todo CLI
Features: 10 total, 4 passing, 6 pending
Pending:  F0004 (Mark task completed), F0005 (Delete task),
          F0006 (Persistence), F0007 (Subcommand help),
          F0008 (Unit tests), F0009 (Color output)
Last session: 2026-05-21T16:30:00Z — F0009 marked passing
Git commits: 12 total
```

## 5. Configuration System

### Double-Layer Config

```
Priority (highest to lowest):
  1. ./.agent-loop/config.yaml     ← project-level override
  2. ~/.config/agent-loop/config.yaml  ← global user config
  3. <package>/config.yaml          ← built-in defaults
```

Deep merge: project-level keys override global keys; missing keys inherit from the layer above.

### Global Config Template (`~/.config/agent-loop/config.yaml`)

Default generated by `agent-loop config init` (or auto-generated on first run):

```yaml
# OpenCode backend — model name in opencode's provider/model format
opencode:
  model: "agent-loop/standard"        # maps to IAgent via opencode provider config

# API authentication — env var name (NOT the key value itself)
# Runner passes these to opencode via {env:...} syntax in opencode.jsonc
api:
  base_url: "https://iagent.iauto.com/v1"
  api_key_env: "IAUTO_API_KEY"        # env var holding the actual API key

dashboard:
  port: 8080
  auto_open: true

loop:
  max_iterations: 100
```

**api_key storage policy**: The YAML config stores the *name* of the environment variable, never the key value. Runner writes `{env:IAUTO_API_KEY}` into `opencode.jsonc` provider config. opencode expands the env var at runtime. API key never touches disk.

### Project-Level Override (`./.agent-loop/config.yaml`)

Created automatically by init mode (`agent-loop -t "..."`). Pre-populated as a commented template:

```yaml
# Project-level overrides for agent-loop.
# Uncomment and modify any settings you want to override.

# opencode:
#   model: "agent-loop/standard"

# api:
#   base_url: "https://iagent.iauto.com/v1"
#   api_key_env: "IAUTO_API_KEY"
```

### Environment Variable Expansion

- Values containing `${VAR_NAME}` are expanded at load time from `os.environ`
- `${VAR_NAME:-default}` syntax supported for fallback values
- Prevents storing API keys in plaintext YAML files

### Config API (Python)

```python
from agent_loop.config import load_config

config = load_config(project_root=Path.cwd())
# Returns merged dict with env vars expanded
# Raises ConfigError if required values are missing
```

## 6. Runner Logic

### Prompt Template Mechanism

The init prompt uses the same append pattern as `loop/run.sh` (lines 80-90). The task description is appended to the prompt template, not substituted:

```
{INIT_PROMPT content from init.md}

---
## User Project Description

{task}

---
Begin by analyzing the project description above and creating the four mandatory outputs...
```

The execute prompt is used as-is with no variable injection — the Execute Agent reads all state from the filesystem.

### Core Flow

```python
# runner.py (pseudocode)

def run_loop(project_root: Path, task: str | None, max_iterations: int) -> int:
    config = load_config(project_root)
    verify_opencode_available()  # raises if opencode not in PATH

    mode = "init" if not (project_root / ".claude-progress.txt").exists() else "execute"

    if mode == "init":
        if not task:
            raise UsageError("First run requires --task/-t")
        prompt = INIT_PROMPT + TASK_TEMPLATE.format(task=task)
        return run_opencode(prompt, config, project_root)

    # Execute mode
    for iteration in range(1, max_iterations + 1):
        pending = get_pending_features(project_root)
        if not pending:
            print("ALL DONE — all features passing")
            return 0

        next_feature = pending[0]  # sorted by (priority, id)
        print(f"[{iteration}/{max_iterations}] {len(pending)} remaining — next: {next_feature['id']}")

        prompt = EXECUTE_PROMPT  # agent reads state from filesystem
        result = run_opencode(prompt, config, project_root)

        if result.returncode != 0:
            print(f"Error: opencode exited with code {result.returncode}", file=sys.stderr)
            return result.returncode

    # Max iterations reached
    pending = get_pending_features(project_root)
    if pending:
        ids = ", ".join(f["id"] for f in pending[:5])
        print(f"Max iterations ({max_iterations}) reached. {len(pending)} pending: {ids}")
        return 2

    return 0
```

### opencode Provider Config Management

Before calling opencode, the runner ensures the `agent-loop` provider exists in the user's `~/.config/opencode/opencode.jsonc`:

```python
def ensure_opencode_provider(config: dict):
    """Ensure opencode.jsonc has an 'agent-loop' provider block."""
    opencode_config = Path.home() / ".config" / "opencode" / "opencode.jsonc"
    # Read existing config (JSONC with comments — strip comments for parsing)
    # If 'agent-loop' provider missing or stale, merge in:

    provider_block = {
        "agent-loop": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Agent Loop (IAgent)",
            "options": {
                "baseURL": config["api"]["base_url"],
                "apiKey": f"{{env:{config['api']['api_key_env']}}}"
            },
            "models": {
                "standard": {
                    "id": "iagent/standard",
                    "name": "IAgent Standard (DeepSeek-V4-Flash)"
                }
            }
        }
    }
    # Deep-merge into existing config, preserve other providers
    # Write back
```

**Key decisions:**
- Provider name: `agent-loop` (namespaced, won't conflict with user's other providers)
- npm package: `@ai-sdk/openai-compatible` (IAgent is OpenAI-compatible, not Anthropic-compatible)
- `apiKey` uses `{env:IAUTO_API_KEY}` syntax — opencode expands at runtime, key never touches disk
- baseURL must include `/v1` suffix for OpenAI-compatible endpoints

### PID Lock (Concurrency Protection)

Before any opencode invocation, the runner acquires a PID lock:

```python
LOCK_FILE = ".agent-loop/agent-loop.lock"

def acquire_lock(project_root: Path) -> bool:
    lock_path = project_root / LOCK_FILE
    if lock_path.exists():
        # Check if the PID is still alive
        try:
            existing_pid = int(lock_path.read_text().strip())
            os.kill(existing_pid, 0)  # Signal 0 = check if process exists
            print(f"Error: Another agent-loop is running (PID {existing_pid})", file=sys.stderr)
            return False
        except (OSError, ValueError):
            # Stale lock — previous process died, clean up
            lock_path.unlink(missing_ok=True)

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(str(os.getpid()))
    return True

def release_lock(project_root: Path):
    lock_path = project_root / LOCK_FILE
    try:
        if int(lock_path.read_text().strip()) == os.getpid():
            lock_path.unlink()
    except (OSError, ValueError):
        pass  # Lock already cleaned up or corrupted
```

- `acquire_lock()` called before loop starts, `release_lock()` in `finally` block
- Stale locks (dead PID) are automatically cleaned — no manual intervention needed
- Dashboard uses the same lock file to detect "Running" state

### opencode Invocation

```python
def run_opencode(prompt: str, config: dict, project_root: Path) -> subprocess.CompletedProcess:
    ensure_opencode_provider(config)

    model = config["opencode"]["model"]  # e.g., "agent-loop/standard"

    return subprocess.run(
        ["opencode", "run", "--model", model, prompt],
        cwd=project_root,
        # stdout/stderr pass through to terminal — no capture
    )
```

No environment variables needed — opencode reads provider config from its own jsonc file, including `{env:IAUTO_API_KEY}` expansion at runtime.

### opencode Availability Check

```python
def verify_opencode_available():
    if not shutil.which("opencode"):
        print(
            "Error: opencode CLI not found.\n"
            "Install it from: https://opencode.ai\n"
            "  npm install -g opencode-ai",
            file=sys.stderr
        )
        raise SystemExit(1)
```

### Key Decisions

- **No output parsing**: opencode stdout/stderr pass through to terminal. The wrapper only checks exit codes and re-reads filesystem state between iterations.
- **Filesystem is the API**: Between iterations, `runner.py` reads `feature_list.json` to check progress — the same mechanism the dashboard uses.
- **No crash recovery**: If opencode crashes mid-feature, the next iteration (or next manual `agent-loop`) will detect a dirty git state via the Execute Agent's startup sequence (built into the prompt).
- **Project root = cwd**: The user must run `agent-loop` from the project root directory. No upward traversal for `feature_list.json`. Keeps it simple and predictable.
- **No preflight init.sh**: Runner does not run `init.sh` before iterations. Environment verification is the Execute Agent's responsibility within the opencode session. Matches existing `auto.sh` behavior.
- **opencode-only backend**: v1 supports only opencode CLI. No fallback to `claude` CLI. Error message with install link if opencode not found.

## 7. Loop Visualization Studio (Dashboard)

### Purpose

A local web dashboard providing high-information-density overview of Agent Loop progress. Designed for decision support — the user can see at a glance what's done, what's pending, and where problems occurred.

### Layout

```
┌──────────────────────────────────────────────────────────────────┐
│  🔄 Agent Loop Studio                    Todo CLI    ⏺ Running  │
├──────────┬───────────────────────────────────────────────────────┤
│          │                                                       │
│  📊      │   ┌─────────┬─────────┬─────────┬─────────┬────────┐  │
│ Overview │   │ 10      │ 4       │ 6       │ 40%     │ 3/100  │  │
│          │   │ Features│ Passing │ Pending │ Complete│ Iter   │  │
│ 🗂️       │   └─────────┴─────────┴─────────┴─────────┴────────┘  │
│ Features │                                                       │
│          │   ┌──────────────────────────────────────────────┐    │
│ 📜       │   │  Feature Timeline                            │    │
│ Timeline │   │  ▸ F0001 Setup         ● session #1          │    │
│          │   │  ▸ F0002 Add task      ● session #2          │    │
│ 📄       │   │  ▸ F0003 List tasks    ● session #3          │    │
│ Artifacts│   │  ▸ F0004 Mark done     ○ current             │    │
│          │   │  ▸ F0005 Delete        ○ pending             │    │
│ 🔧       │   │  ...                                         │    │
│ Settings │   └──────────────────────────────────────────────┘    │
│          │                                                       │
│          │   ┌──────────────────┬───────────────────────────┐    │
│          │   │  Session Log     │  Git History              │    │
│          │   │                  │                           │    │
│          │   │ #3 2026-05-21    │ abc1234 feat: add delete  │    │
│          │   │ F0004 verified   │ def5678 test: mark F0003  │    │
│          │   │ 3 files changed  │ ghi9012 feat: add list    │    │
│          │   │                  │                           │    │
│          │   └──────────────────┴───────────────────────────┘    │
└──────────┴───────────────────────────────────────────────────────┘
```

### Navigation Panels (5 tabs)

| Tab | Content |
|-----|---------|
| 📊 **Overview** | Summary cards (feature counts, progress %, current iteration, estimated remaining time). Progress bar: green=passing, yellow=pending, red=failing. |
| 🗂️ **Features** | Interactive feature list grouped by category. Each feature: status icon, ID, description, expandable steps. Click to see verification steps. Color-coded: green (passing), yellow (pending), blue (active/current), red (failed last session). |
| 📜 **Timeline** | Feature completion timeline (horizontal). X-axis = sessions in chronological order. Each feature = one row. Filled circle ● = completed, open circle ○ = pending, spinner = active. Hover shows session details (timestamp, commits, duration). |
| 📄 **Artifacts** | Raw artifact viewer. Tabbed sub-view: `feature_list.json` (formatted with syntax highlight), `.claude-progress.txt` (parsed log entries), `init.sh` (code view). Read-only display. |
| 🔧 **Settings** | Current effective configuration. Each setting shows its value and source (global/project/default). Model, API endpoint (redacted), max_iterations, dashboard port. |

### REST API

```
Base: http://localhost:8080

GET  /api/state          → Full state snapshot (features, progress, git log, config source info)
GET  /api/features       → feature_list.json content with computed status fields
GET  /api/timeline       → Parsed .claude-progress.txt session entries
GET  /api/artifacts      → Raw artifact file contents (feature_list.json, .claude-progress.txt, init.sh)
GET  /api/git-log        → git log --oneline --all -20 (parsed: hash, message, date)
GET  /api/config         → Effective config with source annotations
```

### `/api/state` Response Schema

```json
{
  "project": "Todo CLI",
  "running": true,
  "features": {
    "total": 10,
    "passing": 4,
    "pending": 6,
    "by_category": {
      "setup": {"total": 1, "passing": 1},
      "data": {"total": 5, "passing": 2},
      "cli": {"total": 2, "passing": 0},
      "testing": {"total": 1, "passing": 0},
      "docs": {"total": 1, "passing": 0}
    }
  },
  "session_count": 3,
  "current_feature": "F0004",
  "estimated_remaining": "45min",
  "last_activity": "2026-05-21T16:35:00Z"
}
```

**Field derivation rules** (all derived from filesystem, not loop process state):

| Field | Derivation |
|-------|-----------|
| `running` | `True` if `.claude-progress.txt` mtime is within last 120 seconds. This detects active opencode sessions (which update the file at session end). |
| `session_count` | Count of `=== Session:` headers in `.claude-progress.txt`. Equal to total loop iterations completed. |
| `current_feature` | Highest-priority pending feature (lowest `priority`, then lowest `id`). This is the feature the next execute iteration would pick. When `running == false` and pending > 0, this is the "next" feature. When `running == true`, this is the "active" feature. |
| `estimated_remaining` | `avg_session_duration × pending_count`. `avg_session_duration` = time span from first session timestamp to last, divided by `session_count`. Formatted as human-readable duration. If `session_count == 0`, show `"—"`. |
| `last_activity` | mtime of `.claude-progress.txt`, ISO 8601 format. If file doesn't exist, `null`. |

### Frontend Architecture

- **Design style**: Dark professional dashboard (Grafana/Datadog-inspired). Dark background, high-contrast data cards, minimal color palette. Engineer-focused "tool" aesthetic, not product marketing.
- **Zero build step**: Single `index.html`, one `app.js`, one `style.css`. No npm, no bundler, no framework.
- **Rendering**: vanilla JS DOM manipulation. Template literals for HTML generation.
- **Data flow**: `fetch(/api/state)` → update DOM. Poll every 2s when running, every 30s when idle.
- **Running detection**: Check `.agent-loop/agent-loop.lock` PID file. If file exists AND PID is alive → "Running". Otherwise → "Idle" (stale lock cleaned up by next runner start).
- **Charts**: CSS-only progress bars and indicators. Timeline uses inline SVG for circles and connecting lines.
- **Responsive**: CSS Grid layout, works on desktop browsers. Mobile is not a priority.

### States Handled

| State | Detection | UI Behavior |
|-------|-----------|-------------|
| **Pre-init** | No `feature_list.json` | Show "No project found. Run `agent-loop -t '...'` to initialize." |
| **Initialized** | `feature_list.json` exists, all `passes: false` | Show full feature list, 0% progress |
| **Running** | `.agent-loop/agent-loop.lock` exists AND PID alive | "⏺ Running" badge, 2s polling, spinner on current feature |
| **Idle** | No lock file OR PID dead, pending features exist | "⏸ Idle" badge, 30s polling, "Run `agent-loop` to continue" CTA |
| **Complete** | All features `passes: true` | "✅ Complete" badge, celebration state, stop polling |
| **Error** | Last session ended with non-zero or dirty git state | "⚠ Issues detected" badge, error details from progress log |

### Dashboard Launch

```bash
agent-loop dashboard              # Start on port 8080, open browser
agent-loop dashboard --port 9090  # Custom port
agent-loop dashboard --no-open    # Don't open browser automatically
```

When launched:
1. Detect project root: look for `feature_list.json` in cwd and parents
2. If no project found, show setup page with instructions
3. Start Flask dev server (single-threaded, localhost only — not exposed to network)
4. Print `http://localhost:8080` to terminal
5. If `auto_open: true` in config, open browser via `webbrowser` module

## 8. Testing Strategy

### Unit Tests

| Module | What's tested |
|--------|--------------|
| `config.py` | Config loading, deep merge, env-var expansion, missing file fallback, invalid YAML error |
| `runner.py` | Mode detection (init vs execute), pending feature selection, iteration counting |
| `api.py` | Each endpoint returns correct schema, error responses for missing files |

### Integration Tests

- `test_runner_integration.py`: Run `agent-loop status` in example project, verify output format
- `test_dashboard_integration.py`: Start dashboard server, hit `/api/state`, verify response against known example project

### Test Fixtures

- Use `examples/todo-cli/` as test data (known state, 10 features, all passing)
- Create temporary directories with minimal `feature_list.json` for edge cases (empty features, missing files)
- Mock `subprocess.run` for opencode calls — never call real opencode in tests

## 9. Open Questions & Future Extensions

### Deferred to Future

- **WebSocket push**: Replace polling with file-watch + WebSocket for true real-time. Adds `watchdog` dependency. Not in v1.
- **Multi-project dashboard**: Show all agent-loop projects on the machine. Requires project discovery (scanning for `feature_list.json`).
- **Custom prompt injection**: Allow users to append custom instructions to the standard prompts via config.
- **Notification hooks**: Webhook/callback on feature completion or loop end (Slack, email).
- **Model switching per feature category**: Assign different models to different feature categories (e.g., fast model for docs, strong model for logic).

### Design Decisions Log

| Decision | Rationale |
|----------|-----------|
| Wrap opencode instead of calling API directly | Simpler, reuses existing CLI investment, no API client code needed |
| IAgent Gateway as default backend | `iagent/standard` model, user's existing infrastructure, free tier |
| opencode provider config management | `{env:...}` syntax for API key (never touches disk), `@ai-sdk/openai-compatible` npm for OpenAI-compatible IAgent endpoint |
| Flask not FastAPI | Single-file server, minimal deps, dashboard is low-traffic local-only |
| Vanilla JS not React/Vue | Zero build tooling, small surface area, easy to maintain alongside Python code |
| Polling not WebSocket | Simpler for v1, 2s poll on localhost is instantaneous in practice |
| Double-layer config not triple | Two layers (global + project) cover the use cases; system-level config adds complexity without clear benefit |
| PID lock for concurrency + running detection | Single source of truth for both runner and dashboard; stale PID cleanup handles crash recovery |
| Single command with mode detection | Matches existing `run.sh` behavior; `-t` for init, no args for execute, `-n` for auto-loop |
| cwd as project root | Simple, explicit, predictable; no magic upward traversal |
| Prompt sync via build script | `loop/prompts/` as canonical source; build copies into `agent_loop/prompts/`; avoids drift |
| `agent-loop status` text-only | JSON data available via dashboard API; no duplicate output logic |
| Dark dashboard aesthetic | Engineering tool, not consumer product; matches terminal environment |
| Dashboard read-only | Control via CLI; avoids auth/security/state-conflict complexity in v1 |
| opencode-only (no claude fallback) | v1 single backend; clear error message guides user to install opencode |
| No thinking control in v1 | Defer to opencode defaults; add config option later if needed |

## 10. Migration Path

Users currently using `loop/` can adopt the Python package without breaking existing projects:

1. `pip install agent-loop` — installs the CLI
2. `cd existing-project` — navigate to project already initialized with `loop/`
3. `agent-loop` — works immediately, detects `.claude-progress.txt`, enters execute mode
4. `agent-loop dashboard` — works immediately, reads existing `feature_list.json` and progress log

Backward compatibility: the Python package reads the same files (`feature_list.json`, `.claude-progress.txt`, `init.sh`) that `loop/run.sh` creates. No migration needed.

The original `loop/` directory can optionally be removed from the project after adopting the Python package (`rm -rf loop/`), but keeping it is also fine — they are independent.
