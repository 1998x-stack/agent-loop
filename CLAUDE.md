# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

Agent Loop implements a two-agent pattern for long-running AI coding sessions. Two delivery forms: a portable shell wrapper (`loop/`) and an installable Python package (`agent-loop/`). Both implement the same architecture — an Initializer Agent sets up the project, then Execute Agents make incremental progress one feature per session. State lives in the filesystem, not model context.

## Architecture

```
loop/                          # Portable shell wrapper (copy into any project)
├── run.sh                     # Auto-detect: init vs execute mode
├── auto.sh                    # Loop runner: invokes run.sh until all features pass
└── prompts/
    ├── init.md                # Initializer Agent prompt
    └── execute.md             # Execute Agent prompt (canonical source for prompts)

agent-loop/                    # Python package (pip install agent-loop)
├── pyproject.toml
├── agent_loop/
│   ├── cli.py                 # click CLI: main, dashboard, status, config-init
│   ├── config.py              # Double-layer YAML config (project > global > package)
│   ├── runner.py              # Mode detect → opencode invoke → PID-locked loop control
│   ├── config.yaml            # Package defaults (bundled in package_data)
│   └── prompts/               # Synced from loop/prompts/ via scripts/sync_prompts.py
├── dashboard/
│   ├── server.py              # Flask app factory + startup (binds 0.0.0.0)
│   ├── api.py                 # 6 REST endpoints: /api/state, features, timeline, artifacts, git-log, config
│   ├── static/
│   │   ├── app.js             # Vanilla JS SPA — 5 panels, polling (2s/30s)
│   │   └── style.css          # Dark dashboard theme (Grafana-inspired)
│   └── templates/
│       └── index.html
├── scripts/
│   └── sync_prompts.py        # Copy loop/prompts/*.md → agent_loop/prompts/
└── tests/
    ├── test_config.py         # 13 tests: deep merge, env var expansion, layer priority
    ├── test_runner.py         # 12 tests: mode detect, pending sort, PID lock
    ├── test_dashboard.py      # 18 tests: parse_progress_log, feature_categories, check_running
    ├── test_runner_integration.py
    └── test_dashboard_integration.py
```

### Two-agent pattern

| Agent | Trigger | Responsibility |
|-------|---------|---------------|
| **Initializer** | `.claude-progress.txt` absent | Creates `feature_list.json`, `init.sh`, `.claude-progress.txt`, initial git commit. Never writes application code. |
| **Execute** | `.claude-progress.txt` present | Reads filesystem state, implements exactly ONE feature, verifies E2E, commits, updates progress, leaves clean state. |

### State files (in target project, created by init)

- **`feature_list.json`** — Immutable feature specs. Only `passes` may toggle `false→true`. Editing `steps[]`, `description`, `id`, or adding/deleting features is forbidden.
- **`.claude-progress.txt`** — Session handoff log. Init writes first entry; Execute appends one per session.
- **`init.sh`** — Project startup + smoke test. Execute Agent runs this at start of every session.
- **`.agent-loop/agent-loop.lock`** — PID lock file for concurrency protection + running detection.
- **`.agent-loop/config.yaml`** — Optional project-level config override (commented template by default).

## Development Commands

```bash
# Install in editable mode
cd agent-loop && pip install -e .

# Run all tests
cd agent-loop && python -m pytest tests/ -v

# Run a single test file
cd agent-loop && python -m pytest tests/test_config.py -v

# Sync prompts after editing loop/prompts/
cd agent-loop && python scripts/sync_prompts.py

# Verify CLI (against example project)
cd examples/todo-cli && agent-loop status

# Start dashboard
cd examples/todo-cli && agent-loop dashboard
```

## Key Design Decisions

**opencode wrapper, not API client.** The Python CLI wraps `opencode run` as a subprocess — no direct LLM API calls. opencode must be in PATH. stdout/stderr pass through to terminal; the runner only checks exit codes.

**Provider config management.** Runner writes an `agent-loop` provider block into `~/.config/opencode/opencode.jsonc` using `{env:IAUTO_API_KEY}` syntax. opencode expands the env var at runtime — API key never touches disk.

**Double-layer config.** `agent_loop/config.py` merges three layers: `./.agent-loop/config.yaml` > `~/.config/agent-loop/config.yaml` > `agent_loop/config.yaml` (package defaults). Deep merge on nested dicts. `${VAR:-default}` env var expansion.

**PID lock.** `agent_loop/runner.py` uses `.agent-loop/agent-loop.lock` with PID for concurrency. Stale locks (dead PID) auto-cleaned. Dashboard reads the same lock to detect "Running" state.

**Dashboard is read-only.** Flask server serves a vanilla JS SPA with 5 panels (Overview, Features, Timeline, Artifacts, Settings). Polls `/api/state` every 2s (running) or 30s (idle). No WebSocket, no write operations.

**Prompt canonical source.** `loop/prompts/` is the authoritative source. `scripts/sync_prompts.py` copies into `agent_loop/prompts/` at build time. Edit `loop/prompts/` first, then sync.

**Single backend.** opencode-only in v1. No `claude` CLI fallback. Error message with install link if opencode not found.

**Exit codes.** 0 = all passing or single iteration success. 1 = runtime error. 2 = max iterations reached with pending features.

## CLI Reference

```
agent-loop -t "describe project"    # First run: initialize
agent-loop                          # Subsequent run: execute one feature
agent-loop -n 100                   # Auto-loop up to 100 iterations
agent-loop status                   # Print project summary
agent-loop dashboard                # Start Visualization Studio
agent-loop config init              # Generate ~/.config/agent-loop/config.yaml
```
