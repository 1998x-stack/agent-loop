# Agent Loop

A lightweight orchestration layer that lets AI coding agents make structured, incremental progress across multiple sessions. Install the Python package for the full CLI + dashboard experience, or drop in the portable shell wrapper — same two-agent pattern, your choice of delivery.

> 中文一句话：解决上下文窗口问题的多会话编排层——Initializer Agent 定计划，Execute Agent 每会话只做一个 feature；状态存文件系统而非模型上下文，所以每会话全新但知道下一步。

## What It Does（它解决什么）

> 中文要点：核心是「每会话一个 feature + 干净退出 + 文件系统即记忆」的增量约定。

Agent Loop solves the context-window problem. Instead of cramming an entire project into one prompt, it splits the work across sessions: an **Initializer Agent** sets up the plan, then **Execute Agents** implement one feature each, picking up where the last session left off. State lives in the filesystem — not in model context — so every session starts fresh but knows exactly what's next.

One feature per session. Clean state every exit. The filesystem is the memory.

## Quick Start

### 1. Install

```bash
pip install agent-loop
```

### 2. Set your API key

```bash
export IAUTO_API_KEY="sk-..."
```

The CLI wraps [OpenCode](https://opencode.ai) under the hood — make sure it's in your PATH.

### 3. First run — initialize

```bash
agent-loop -t "build a REST API for a todo app with PostgreSQL and JWT auth"
```

The Initializer Agent creates `feature_list.json`, `init.sh`, `.claude-progress.txt`, and an initial git commit. It never writes application code.

### 4. Subsequent runs — build features

```bash
agent-loop
```

Each run picks the highest-priority unfinished feature, implements it end-to-end, verifies it, commits, and updates progress. Repeat until done.

### 5. Go all the way

```bash
agent-loop -n 100
```

Auto-loops until all features pass (or 100 iterations, whichever comes first).

## CLI Reference

```
agent-loop -t "description"    First run — initialize a project
agent-loop                     Execute one feature
agent-loop -n 100              Auto-loop up to N iterations
agent-loop status              Print project summary (features, progress, sessions)
agent-loop dashboard           Start the Loop Visualization Studio
agent-loop config init         Generate ~/.config/agent-loop/config.yaml
```

## Dashboard

The Loop Visualization Studio is a read-only web dashboard for watching your project build itself.

```bash
agent-loop dashboard
```

Opens a dark, 5-panel SPA at `http://localhost:8080`:

| Panel | What you see |
|-------|-------------|
| Overview | Progress ring, running/idle status, estimated time remaining |
| Features | Sortable table of all features with pass/fail badges |
| Timeline | Session-by-session activity log parsed from `.claude-progress.txt` |
| Artifacts | Raw state files (feature list, progress log, init.sh) |
| Settings | Current config, git log, project file tree |

Polls every 2 seconds while running, every 30 seconds when idle. No writes, no WebSocket — pure inspection.

## Configuration

Agent Loop merges three YAML layers (deep merge, project wins):

1. **Package defaults** — shipped with the package
2. **`~/.config/agent-loop/config.yaml`** — your global preferences
3. **`.agent-loop/config.yaml`** — project-level overrides

Create your global config with:

```bash
agent-loop config init
```

Key settings:

```yaml
opencode:
  model: "agent-loop/standard"     # provider/model sent to opencode
api:
  base_url: "https://iagent.iauto.com/v1"
  api_key_env: "IAUTO_API_KEY"     # env var name, never the key itself
dashboard:
  port: 8080
  auto_open: true
loop:
  max_iterations: 100
```

Environment variables in config values (`${VAR}` and `${VAR:-default}`) are expanded at runtime. The API key itself never touches disk — only the env var name is stored.

## How It Works

```
┌──────────────────────────────────────────────────────┐
│                  agent-loop -t "..."                  │
│                                                      │
│  Is .claude-progress.txt present?                    │
│    │                                                 │
│    ├── NO  → First run (Initializer Agent)            │
│    │         Creates:                                 │
│    │           • feature_list.json                    │
│    │           • init.sh (build + smoke test)         │
│    │           • .claude-progress.txt (handoff log)   │
│    │           • git init + initial commit            │
│    │                                                 │
│    └── YES → Subsequent run (Execute Agent)           │
│              Reads filesystem state:                  │
│                • Checks progress + feature list       │
│                • Runs init.sh to verify smoke test    │
│                • Implements ONE pending feature       │
│                • Verifies end-to-end                  │
│                • Commits, updates progress, exits     │
└──────────────────────────────────────────────────────┘
```

## The Harness Lineage（本系定位）

`agent-loop` 将 `effective-harness` 的「双 Agent 跨会话」理念固化为**可安装的 Python 包**（CLI + 可视化 dashboard + shell wrapper 三选一交付）：

| 成员 | 定位 | 与 agent-loop 的关系 |
|------|------|----------------------|
| `effective-harness` | 零配置 bash 双 Agent | 同源理念；agent-loop 做成了包 + CLI + dashboard |
| **agent-loop** | 多会话 Init/Execute 编排 | --- 本仓库 |
| `ralph-loop` | 确定性自治循环 | 从「每会话一个 feature」演进到「全自动化直至完成」 |
| `loop-runner` | Generator–Evaluator 循环引擎 | 同为「生成→验证」循环，agent-loop 偏编排、loop-runner 偏执行 |
| `tiny/mid-harness` | 执行引擎 | agent-loop 在其上层做会话编排 |

> 交付三选一：`pip install agent-loop`（完整 CLI + dashboard）/ 便携 shell wrapper（同构双 Agent，零依赖）。

## Feature List Format

```json
{
  "project": "Todo CLI",
  "created": "2026-05-20T15:00:00Z",
  "features": [
    {
      "id": "F0001",
      "category": "setup",
      "priority": 1,
      "description": "Project scaffolding with build system and entry point",
      "steps": [
        "Run go build ./... and confirm exit code 0",
        "Run ./app --help and verify usage output"
      ],
      "passes": false
    }
  ]
}
```

**Rules:**
- Every feature starts `"passes": false` — guilty until proven working
- Execute Agent may only toggle `passes` from `false` to `true`; all other fields are immutable
- `steps[]` must contain concrete, executable verification commands
- Priority 1 = highest, assigned by dependency order

## Design Principles

| Principle | Implementation |
|-----------|---------------|
| **Filesystem as memory** | State lives in JSON, text files, and git — never in agent context |
| **Immutable specification** | Feature list is write-once; only the `passes` flag may change |
| **Incremental contract** | One feature per session, clean state on every exit |
| **Verify before building** | Smoke test runs every session before new work begins |
| **No proprietary infrastructure** | Git, JSON, and shell scripts are the only runtime dependencies |
| **Read-only observability** | Dashboard inspects state but never modifies it |

## Portable Shell Wrapper

If you can't or don't want to install the Python package, copy the `loop/` directory directly into your project:

```bash
cp -r loop/ your-project/
cd your-project
export DEEPSEEK_API_KEY="sk-..."
./loop/run.sh "build a REST API for a todo app"
```

Same two-agent pattern, same state files, no pip needed. Supports both `opencode` and `claude` CLI backends with DeepSeek API auto-configuration. Also includes `auto.sh` for shell-native auto-looping:

```bash
./loop/auto.sh
```

| | Python package | Shell wrapper |
|---|---|---|
| Install | `pip install agent-loop` | `cp -r loop/` |
| Backend | opencode + IAgent | opencode or claude + DeepSeek |
| Dashboard | `agent-loop dashboard` | — |
| Config | 3-layer YAML | env vars |
| Status | `agent-loop status` | — |
| Auto-loop | `agent-loop -n 100` | `./loop/auto.sh` |

Pick the Python package if you want the dashboard and CLI niceties. Pick the shell wrapper if you need zero dependencies or the claude backend.

## Example

See [`examples/todo-cli/`](examples/todo-cli/) for a complete Go CLI project built with Agent Loop — 10 features, all passing, built over 3 sessions.

## Requirements

- **Python 3.10+** (for the package) or **bash + POSIX tools** (for the shell wrapper)
- **Git** installed and configured
- **[OpenCode](https://opencode.ai) CLI** in PATH
- **IAgent API key** (package) or **DeepSeek API key** (shell wrapper)

## License

MIT
