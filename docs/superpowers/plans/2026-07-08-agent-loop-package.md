# Agent Loop Python Package & Visualization Studio — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a `pip install`-able Python package (`agent-loop`) that wraps opencode CLI for the two-agent loop pattern, with double-layer YAML config and a dark-themed local web dashboard for monitoring.

**Architecture:** Two subsystems in one package — `agent_loop/` (CLI runner: mode detection, config, opencode invocation, PID-locked loop control) and `dashboard/` (Flask REST API + vanilla JS SPA with polling). Runner calls opencode as subprocess; dashboard reads filesystem state independently. No shared runtime state between them.

**Tech Stack:** Python 3.10+, click, PyYAML, Flask, vanilla HTML/CSS/JS (no npm/build), opencode CLI

## Global Constraints

- Existing `loop/` directory is NOT modified
- opencode-only backend (no `claude` CLI fallback)
- Dark professional dashboard aesthetic (Grafana/Datadog-inspired)
- PID lock for concurrency protection + running detection
- `{env:VAR_NAME}` syntax for API keys in opencode.jsonc (key never touches disk)
- Double-layer YAML config (project > global > package defaults)
- Zero frontend build step (vanilla HTML/CSS/JS)
- Flavored output = terminal emoji; Dashboard data = JSON
- Python 3.10+ (for `missing_ok=True` on Path.unlink)
- All file paths absolute in instructions below

---

### Task 1: Project Scaffolding & Package Skeleton

**Files:**
- Create: `agent-loop/pyproject.toml`
- Create: `agent-loop/config.yaml`
- Create: `agent-loop/scripts/sync_prompts.py`
- Create: `agent-loop/agent_loop/__init__.py`
- Create: `agent-loop/agent_loop/prompts/init.md`
- Create: `agent-loop/agent_loop/prompts/execute.md`
- Create: `agent-loop/dashboard/__init__.py`

**Interfaces:**
- Produces: Installable package via `pip install -e .` with `agent-loop` CLI entry point
- Produces: `agent_loop.prompts` package with `init.md` and `execute.md` bundled as `package_data`

- [ ] **Step 1: Create directory structure**

```bash
mkdir -p agent-loop/agent_loop/prompts
mkdir -p agent-loop/dashboard/static
mkdir -p agent-loop/dashboard/templates
mkdir -p agent-loop/scripts
mkdir -p agent-loop/tests
```

- [ ] **Step 2: Create pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "agent-loop"
version = "0.1.0"
description = "CLI wrapper for the two-agent AI coding loop pattern with visualization dashboard"
requires-python = ">=3.10"
dependencies = [
    "click>=8.0",
    "pyyaml>=6.0",
    "flask>=3.0",
]
license = {text = "MIT"}

[project.optional-dependencies]
dev = ["pytest>=7.0"]

[project.scripts]
agent-loop = "agent_loop.cli:main"

[tool.setuptools.package-data]
"agent_loop" = ["prompts/*.md"]
"dashboard" = ["static/*", "templates/*"]
```

- [ ] **Step 3: Create agent_loop/__init__.py**

```python
"""Agent Loop — two-agent AI coding loop orchestration."""
```

- [ ] **Step 4: Create dashboard/__init__.py**

```python
"""Loop Visualization Studio — local web dashboard for Agent Loop."""
```

- [ ] **Step 5: Create config.yaml (package defaults)**

```yaml
# Agent Loop — package default configuration.
# Override in ~/.config/agent-loop/config.yaml or ./.agent-loop/config.yaml

opencode:
  model: "agent-loop/standard"

api:
  base_url: "https://iagent.iauto.com/v1"
  api_key_env: "IAUTO_API_KEY"

dashboard:
  port: 8080
  auto_open: true

loop:
  max_iterations: 100
```

- [ ] **Step 6: Create scripts/sync_prompts.py**

```python
#!/usr/bin/env python3
"""Sync prompt files from loop/prompts/ → agent_loop/prompts/.

loop/prompts/ is the canonical source. Run this script after editing prompts there.
"""
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE = REPO_ROOT.parent / "loop" / "prompts"   # existing loop/ sibling
DEST = REPO_ROOT / "agent_loop" / "prompts"

def main():
    if not SOURCE.is_dir():
        print(f"Error: source directory not found: {SOURCE}")
        raise SystemExit(1)

    for src_file in SOURCE.glob("*.md"):
        dst_file = DEST / src_file.name
        shutil.copy2(src_file, dst_file)
        print(f"  {src_file.name} → agent_loop/prompts/")

    print(f"\nSynced {len(list(SOURCE.glob('*.md')))} prompt files.")

if __name__ == "__main__":
    main()
```

- [ ] **Step 7: Run sync script to copy prompts**

```bash
cd agent-loop
python scripts/sync_prompts.py
```

Expected output:
```
  init.md → agent_loop/prompts/
  execute.md → agent_loop/prompts/

Synced 2 prompt files.
```

- [ ] **Step 8: Install package in editable mode**

```bash
cd agent-loop
pip install -e .
```

Expected: no errors, `agent-loop --help` shows help from click (after Task 3).

- [ ] **Step 9: Verify package structure**

```bash
ls -la agent-loop/agent_loop/prompts/
```

Expected: `init.md` and `execute.md` exist and have content.

- [ ] **Step 10: Commit**

```bash
cd agent-loop
git add pyproject.toml config.yaml scripts/ agent_loop/ dashboard/
git commit -m "feat: project scaffolding for agent-loop Python package"
```

---

### Task 2: Config System

**Files:**
- Create: `agent-loop/agent_loop/config.py`
- Create: `agent-loop/tests/test_config.py`
- Create: `agent-loop/tests/__init__.py`

**Interfaces:**
- Produces: `load_config(project_root: Path) -> dict` — merged config dict
- Produces: `ConfigError(Exception)` — raised on missing required values
- Produces: `get_package_config_path() -> Path` — path to bundled config.yaml
- Produces: `get_global_config_path() -> Path` — `~/.config/agent-loop/config.yaml`
- Produces: `get_project_config_path(project_root: Path) -> Path` — `{root}/.agent-loop/config.yaml`

- [ ] **Step 1: Write failing tests for config loading**

File: `agent-loop/tests/__init__.py`
```python
```

File: `agent-loop/tests/test_config.py`
```python
import os
import tempfile
from pathlib import Path
import pytest
from agent_loop.config import (
    load_config,
    ConfigError,
    deep_merge,
    expand_env_vars,
    get_package_config_path,
)


class TestDeepMerge:
    def test_override_simple_key(self):
        base = {"a": 1, "b": 2}
        override = {"b": 99}
        result = deep_merge(base, override)
        assert result == {"a": 1, "b": 99}

    def test_merge_nested_dicts(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"y": 99}}
        result = deep_merge(base, override)
        assert result == {"a": {"x": 1, "y": 99}, "b": 3}

    def test_override_adds_new_key(self):
        base = {"a": 1}
        override = {"b": 2}
        result = deep_merge(base, override)
        assert result == {"a": 1, "b": 2}

    def test_override_empty_is_noop(self):
        base = {"a": 1}
        result = deep_merge(base, {})
        assert result == {"a": 1}


class TestExpandEnvVars:
    def test_expand_var(self, monkeypatch):
        monkeypatch.setenv("TEST_KEY", "secret123")
        result = expand_env_vars("${TEST_KEY}")
        assert result == "secret123"

    def test_expand_with_default_when_set(self, monkeypatch):
        monkeypatch.setenv("TEST_KEY", "actual")
        result = expand_env_vars("${TEST_KEY:-default}")
        assert result == "actual"

    def test_expand_default_when_unset(self, monkeypatch):
        monkeypatch.delenv("MISSING_KEY", raising=False)
        result = expand_env_vars("${MISSING_KEY:-fallback}")
        assert result == "fallback"

    def test_plain_string_unchanged(self):
        result = expand_env_vars("https://iagent.iauto.com/v1")
        assert result == "https://iagent.iauto.com/v1"

    def test_dict_recursive_expand(self, monkeypatch):
        monkeypatch.setenv("KEY", "val")
        data = {"url": "https://${KEY}.example.com", "nested": {"token": "${KEY}"}}
        result = expand_env_vars(data)
        assert result == {"url": "https://val.example.com", "nested": {"token": "val"}}


class TestLoadConfig:
    def test_loads_package_defaults(self):
        config = load_config(project_root=Path("/nonexistent"))
        assert config["opencode"]["model"] == "agent-loop/standard"
        assert config["dashboard"]["port"] == 8080
        assert config["loop"]["max_iterations"] == 100

    def test_project_override(self, tmp_path):
        project_config = tmp_path / ".agent-loop" / "config.yaml"
        project_config.parent.mkdir(parents=True)
        project_config.write_text("loop:\n  max_iterations: 50\n")

        config = load_config(project_root=tmp_path)
        assert config["loop"]["max_iterations"] == 50
        assert config["opencode"]["model"] == "agent-loop/standard"  # inherited

    def test_global_config_exists(self, tmp_path, monkeypatch):
        global_dir = tmp_path / "global"
        global_dir.mkdir(parents=True)
        global_config = global_dir / "config.yaml"
        global_config.write_text("loop:\n  max_iterations: 25\n")
        monkeypatch.setattr(
            "agent_loop.config.get_global_config_path",
            lambda: global_config,
        )

        config = load_config(project_root=Path("/nonexistent"))
        assert config["loop"]["max_iterations"] == 25

    def test_project_overrides_global(self, tmp_path, monkeypatch):
        # Global: max_iterations=25
        global_dir = tmp_path / "global"
        global_dir.mkdir(parents=True)
        global_config = global_dir / "config.yaml"
        global_config.write_text("loop:\n  max_iterations: 25\n")
        monkeypatch.setattr(
            "agent_loop.config.get_global_config_path",
            lambda: global_config,
        )

        # Project: max_iterations=10
        project_root = tmp_path / "project"
        project_root.mkdir()
        project_config = project_root / ".agent-loop" / "config.yaml"
        project_config.parent.mkdir()
        project_config.write_text("loop:\n  max_iterations: 10\n")

        config = load_config(project_root=project_root)
        assert config["loop"]["max_iterations"] == 10
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd agent-loop
python -m pytest tests/test_config.py -v
```

Expected: all tests FAIL (no config module yet)

- [ ] **Step 3: Implement agent_loop/config.py**

```python
"""Double-layer YAML config loader for agent-loop.

Priority: project > global > package defaults. Deep merge at each layer.
"""

import os
import re
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when required config values are missing."""


def get_package_config_path() -> Path:
    """Path to the bundled package-level config.yaml."""
    return Path(__file__).resolve().parent.parent / "config.yaml"


def get_global_config_path() -> Path:
    """Path to the global user config."""
    return Path.home() / ".config" / "agent-loop" / "config.yaml"


def get_project_config_path(project_root: Path) -> Path:
    """Path to the project-level override config."""
    return project_root / ".agent-loop" / "config.yaml"


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base. Returns new dict."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def expand_env_vars(value: Any) -> Any:
    """Recursively expand ${VAR_NAME} and ${VAR_NAME:-default} in strings."""
    if isinstance(value, str):
        # ${VAR_NAME} or ${VAR_NAME:-default}
        def _replace(match):
            var_name = match.group(1)
            default = match.group(2)
            env_val = os.environ.get(var_name)
            if env_val is not None:
                return env_val
            if default is not None:
                return default
            return match.group(0)  # Keep as-is if no default and not set

        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", _replace, value)
    elif isinstance(value, dict):
        return {k: expand_env_vars(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [expand_env_vars(item) for item in value]
    return value


def _load_yaml(path: Path) -> dict:
    """Load a YAML file, returning empty dict if file doesn't exist."""
    if not path.exists():
        return {}
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
            return data if data is not None else {}
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {path}: {e}")


def load_config(project_root: Path) -> dict:
    """Load merged configuration from all three layers, expanding env vars.

    Returns a dict with keys: opencode, api, dashboard, loop.
    Raises ConfigError on missing required values.
    """
    # Layer 3: package defaults
    package_path = get_package_config_path()
    if not package_path.exists():
        raise ConfigError(
            f"Package default config not found at {package_path}. "
            "Reinstall agent-loop or run 'agent-loop config init'."
        )
    config = _load_yaml(package_path)

    # Layer 2: global user config
    global_path = get_global_config_path()
    if global_path.exists():
        config = deep_merge(config, _load_yaml(global_path))

    # Layer 1: project override
    project_path = get_project_config_path(project_root)
    if project_path.exists():
        config = deep_merge(config, _load_yaml(project_path))

    # Expand environment variables everywhere
    config = expand_env_vars(config)

    return config
```

- [ ] **Step 4: Run config tests to verify they pass**

```bash
cd agent-loop
python -m pytest tests/test_config.py -v
```

Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
cd agent-loop
git add agent_loop/config.py tests/
git commit -m "feat: double-layer YAML config with env var expansion"
```

---

### Task 3: CLI Entry Point & Mode Detection

**Files:**
- Create: `agent-loop/agent_loop/cli.py`
- Modify: `agent-loop/agent_loop/__init__.py`

**Interfaces:**
- Produces: `main()` — click CLI entry point (declared in pyproject.toml `[project.scripts]`)
- Produces: `detect_mode(project_root: Path) -> str` — returns `"init"` or `"execute"`
- Consumes: `load_config()` from Task 2

- [ ] **Step 1: Write CLI skeleton with all command stubs**

File: `agent-loop/agent_loop/cli.py`
```python
"""CLI entry point for agent-loop. Registered as 'agent-loop' console script."""

import sys
from pathlib import Path

import click


@click.group(invoke_without_command=True)
@click.option("-t", "--task", default=None, help="Project description (init mode)")
@click.option("-n", "--max-iteration", type=int, default=None,
              help="Max auto-loop iterations (default: 1 = single execute)")
@click.pass_context
def main(ctx, task, max_iteration):
    """Agent Loop — two-agent AI coding loop orchestration.

    First run: agent-loop -t "describe your project"
    Subsequent runs: agent-loop
    Auto-loop: agent-loop -n 100
    """
    if ctx.invoked_subcommand is not None:
        return  # subcommand handles its own logic

    # Import here to avoid circular imports and keep CLI responsive
    from agent_loop.runner import run_loop

    project_root = Path.cwd()
    max_iter = max_iteration if max_iteration is not None else 1

    exit_code = run_loop(
        project_root=project_root,
        task=task,
        max_iterations=max_iter,
    )
    sys.exit(exit_code)


@main.command()
@click.option("--port", default=None, type=int, help="Dashboard port (default: 8080)")
@click.option("--no-open", is_flag=True, help="Don't open browser automatically")
def dashboard(port, no_open):
    """Start Loop Visualization Studio (local web dashboard)."""
    from agent_loop.config import load_config

    project_root = Path.cwd()
    config = load_config(project_root)

    dashboard_port = port or config["dashboard"]["port"]
    auto_open = not no_open and config["dashboard"]["auto_open"]

    from dashboard.server import run_server
    run_server(
        project_root=project_root,
        port=dashboard_port,
        auto_open=auto_open,
    )


@main.command()
def status():
    """Print project status summary."""
    from agent_loop.runner import get_pending_features
    from agent_loop.config import load_config

    project_root = Path.cwd()

    # Check for feature_list.json
    feature_file = project_root / "feature_list.json"
    if not feature_file.exists():
        click.echo("No project found. Run: agent-loop -t \"describe your project\"")
        return

    import json
    with open(feature_file) as f:
        data = json.load(f)

    features = data["features"]
    total = len(features)
    passing = sum(1 for f in features if f["passes"])
    pending = total - passing

    project_name = data.get("project", "Unknown")
    click.echo(f"Project: {project_name}")
    click.echo(f"Features: {total} total, {passing} passing, {pending} pending")

    if pending > 0:
        pending_features = [f for f in features if not f["passes"]]
        # Sort by priority then id
        pending_features.sort(key=lambda f: (f["priority"], f["id"]))
        names = [f"{f['id']} ({f['description'][:50]})" for f in pending_features[:5]]
        click.echo(f"Pending:  {', '.join(names)}")
        if len(pending_features) > 5:
            click.echo(f"          ... and {len(pending_features) - 5} more")

    # Progress log info
    progress_file = project_root / ".claude-progress.txt"
    if progress_file.exists():
        content = progress_file.read_text()
        sessions = [line for line in content.split("\n") if line.startswith("=== Session:")]
        if sessions:
            last = sessions[-1].replace("=== Session:", "").replace("===", "").strip()
            click.echo(f"Last session: {last}")
        click.echo(f"Git commits: {len(sessions)} sessions logged")


@main.command()
def config_init():
    """Generate/reset global config template."""
    # Import here to avoid startup overhead
    from agent_loop.config import get_global_config_path

    config_dir = get_global_config_path().parent
    config_dir.mkdir(parents=True, exist_ok=True)
    config_path = get_global_config_path()

    config_content = """# Agent Loop — global configuration.
# Edit this file to change defaults for all projects.

# OpenCode backend — model name in opencode's provider/model format
opencode:
  model: "agent-loop/standard"        # maps to IAgent via opencode provider config

# API authentication — env var name (NOT the key value itself)
api:
  base_url: "https://iagent.iauto.com/v1"
  api_key_env: "IAUTO_API_KEY"        # env var holding the actual API key

dashboard:
  port: 8080
  auto_open: true

loop:
  max_iterations: 100
"""

    if config_path.exists():
        click.echo(f"Config already exists: {config_path}")
        click.echo("Remove it first to regenerate, or edit it directly.")
        return

    config_path.write_text(config_content)
    click.echo(f"Config created: {config_path}")
    click.echo("Edit this file to set your API key env var name and model preferences.")
```

- [ ] **Step 2: Add mode detection to runner stub**

File: `agent-loop/agent_loop/runner.py` (minimal stub)
```python
"""Runner: mode detection, opencode invocation, loop control."""

import json
import shutil
from pathlib import Path
from typing import Optional


def detect_mode(project_root: Path) -> str:
    """Detect whether we are in init or execute mode.

    Returns "init" if .claude-progress.txt doesn't exist, "execute" otherwise.
    """
    progress_file = project_root / ".claude-progress.txt"
    return "init" if not progress_file.exists() else "execute"


def get_pending_features(project_root: Path) -> list[dict]:
    """Read feature_list.json and return pending features sorted by (priority, id)."""
    feature_file = project_root / "feature_list.json"
    if not feature_file.exists():
        return []

    with open(feature_file) as f:
        data = json.load(f)

    pending = [f for f in data["features"] if not f["passes"]]
    pending.sort(key=lambda f: (f["priority"], f["id"]))
    return pending


def verify_opencode_available():
    """Raise SystemExit if opencode CLI is not found."""
    if not shutil.which("opencode"):
        print(
            "Error: opencode CLI not found.\n"
            "Install it from: https://opencode.ai\n"
            "  npm install -g opencode-ai",
            file=__import__("sys").stderr,
        )
        raise SystemExit(1)


def run_loop(
    project_root: Path,
    task: Optional[str],
    max_iterations: int,
) -> int:
    """Main loop: detect mode, run opencode, loop until done or max iterations.

    Returns exit code: 0=all done, 1=error, 2=max iterations reached.
    """
    # Stub — full implementation in Task 4
    from agent_loop.config import load_config

    verify_opencode_available()

    mode = detect_mode(project_root)

    if mode == "init":
        if not task:
            print(
                "Error: first run requires --task/-t with a project description.",
                file=__import__("sys").stderr,
            )
            return 1
        print(f"[agent-loop] First run — Initializer Agent")
        print(f"[agent-loop] Project: {task}")
        # Full init logic in Task 4
        return 0

    # Execute mode
    pending = get_pending_features(project_root)
    if not pending:
        print("ALL DONE — all features passing")
        return 0

    print(f"[agent-loop] Execute mode — {len(pending)} features pending")
    return 0
```

- [ ] **Step 3: Install and verify CLI works**

```bash
cd agent-loop
pip install -e .
agent-loop --help
```

Expected: shows click help with `-t`, `-n`, and subcommands: `dashboard`, `status`, `config`, `init`

- [ ] **Step 4: Verify status command**

```bash
cd examples/todo-cli
agent-loop status
```

Expected: prints project summary with 10 features, 10 passing, 0 pending.

- [ ] **Step 5: Verify mode detection error cases**

```bash
mkdir /tmp/test-empty && cd /tmp/test-empty
agent-loop
```

Expected: "Error: first run requires --task/-t with a project description."

```bash
cd /tmp/test-empty
agent-loop -t "build a test project"
```

Expected: "[agent-loop] First run — Initializer Agent" (no-op stub)

- [ ] **Step 6: Commit**

```bash
cd agent-loop
git add agent_loop/cli.py agent_loop/runner.py agent_loop/__init__.py
git commit -m "feat: CLI entry point with mode detection and status command"
```

---

### Task 4: Runner — opencode Integration, PID Lock, Loop Control

**Files:**
- Modify: `agent-loop/agent_loop/runner.py` (full implementation)
- Create: `agent-loop/tests/test_runner.py`

**Interfaces:**
- Produces: `run_loop(project_root, task, max_iterations) -> int` — full implementation
- Produces: `run_opencode(prompt, config, project_root) -> subprocess.CompletedProcess`
- Produces: `acquire_lock(project_root) -> bool`
- Produces: `release_lock(project_root) -> None`
- Produces: `ensure_opencode_provider(config) -> None`
- Produces: `get_pending_features(project_root) -> list[dict]`
- Consumes: `load_config()` from Task 2

- [ ] **Step 1: Write failing runner tests**

File: `agent-loop/tests/test_runner.py`
```python
import json
import os
import signal
import tempfile
from pathlib import Path
from unittest import mock

import pytest
from agent_loop.runner import (
    detect_mode,
    get_pending_features,
    acquire_lock,
    release_lock,
    verify_opencode_available,
    LOCK_FILE,
)


class TestDetectMode:
    def test_init_mode_when_no_progress(self, tmp_path):
        assert detect_mode(tmp_path) == "init"

    def test_execute_mode_when_progress_exists(self, tmp_path):
        (tmp_path / ".claude-progress.txt").write_text("test")
        assert detect_mode(tmp_path) == "execute"


class TestGetPendingFeatures:
    def test_returns_empty_when_no_file(self, tmp_path):
        assert get_pending_features(tmp_path) == []

    def test_returns_pending_sorted_by_priority(self, tmp_path):
        data = {
            "project": "Test",
            "features": [
                {"id": "F0003", "priority": 5, "passes": False, "steps": []},
                {"id": "F0001", "priority": 1, "passes": False, "steps": []},
                {"id": "F0002", "priority": 1, "passes": True, "steps": []},
            ],
        }
        (tmp_path / "feature_list.json").write_text(json.dumps(data))
        pending = get_pending_features(tmp_path)
        assert len(pending) == 2
        assert pending[0]["id"] == "F0001"  # priority 1
        assert pending[1]["id"] == "F0003"  # priority 5

    def test_returns_empty_when_all_pass(self, tmp_path):
        data = {
            "project": "Test",
            "features": [
                {"id": "F0001", "priority": 1, "passes": True, "steps": []},
            ],
        }
        (tmp_path / "feature_list.json").write_text(json.dumps(data))
        assert get_pending_features(tmp_path) == []


class TestLock:
    def test_acquire_creates_lock(self, tmp_path):
        result = acquire_lock(tmp_path)
        assert result is True
        lock = tmp_path / LOCK_FILE
        assert lock.exists()
        assert int(lock.read_text().strip()) == os.getpid()

    def test_acquire_blocks_concurrent(self, tmp_path):
        lock = tmp_path / LOCK_FILE
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("99999")  # fake running PID
        # Should return False (PID likely doesn't exist in tests, but could)
        # We'll mock os.kill to simulate live process
        with mock.patch("os.kill") as mock_kill:
            mock_kill.return_value = None  # process exists
            result = acquire_lock(tmp_path)
            assert result is False

    def test_acquire_cleans_stale_lock(self, tmp_path):
        lock = tmp_path / LOCK_FILE
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("1")  # PID 1 unlikely to be this process
        result = acquire_lock(tmp_path)
        assert result is True

    def test_release_removes_own_lock(self, tmp_path):
        lock = tmp_path / LOCK_FILE
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text(str(os.getpid()))
        release_lock(tmp_path)
        assert not lock.exists()

    def test_release_ignores_other_pid_lock(self, tmp_path):
        lock = tmp_path / LOCK_FILE
        lock.parent.mkdir(parents=True, exist_ok=True)
        lock.write_text("99999")
        release_lock(tmp_path)
        assert lock.exists()  # Not our lock, shouldn't delete


class TestVerifyOpencode:
    def test_raises_when_not_found(self):
        with mock.patch("shutil.which", return_value=None):
            with pytest.raises(SystemExit):
                verify_opencode_available()

    def test_passes_when_found(self):
        with mock.patch("shutil.which", return_value="/usr/bin/opencode"):
            verify_opencode_available()  # Should not raise
```

- [ ] **Step 2: Run tests to verify failures**

```bash
cd agent-loop
python -m pytest tests/test_runner.py -v
```

Expected: Several tests FAIL (lock and runner functions are stubs)

- [ ] **Step 3: Implement full runner.py**

File: `agent-loop/agent_loop/runner.py` (replace entire file)
```python
"""Runner: mode detection, opencode invocation, PID lock, loop control."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

LOCK_FILE = ".agent-loop/agent-loop.lock"

TASK_TEMPLATE = """

---
## User Project Description

{task}

---
Begin by analyzing the project description above and creating the four mandatory \
outputs: feature_list.json, init.sh, .claude-progress.txt, and initial git commit."""


def detect_mode(project_root: Path) -> str:
    """Detect whether we are in init or execute mode.

    Returns "init" if .claude-progress.txt doesn't exist, "execute" otherwise.
    """
    progress_file = project_root / ".claude-progress.txt"
    return "init" if not progress_file.exists() else "execute"


def get_pending_features(project_root: Path) -> list[dict]:
    """Read feature_list.json and return pending features sorted by (priority, id)."""
    feature_file = project_root / "feature_list.json"
    if not feature_file.exists():
        return []

    with open(feature_file) as f:
        data = json.load(f)

    pending = [f for f in data["features"] if not f["passes"]]
    pending.sort(key=lambda f: (f["priority"], f["id"]))
    return pending


def verify_opencode_available():
    """Raise SystemExit if opencode CLI is not found."""
    if not shutil.which("opencode"):
        print(
            "Error: opencode CLI not found.\n"
            "Install it from: https://opencode.ai\n"
            "  npm install -g opencode-ai",
            file=__import__("sys").stderr,
        )
        raise SystemExit(1)


def acquire_lock(project_root: Path) -> bool:
    """Acquire PID lock. Returns True if lock acquired, False if already held.

    Stale locks (dead PID) are automatically cleaned up.
    """
    lock_path = project_root / LOCK_FILE
    if lock_path.exists():
        try:
            existing_pid = int(lock_path.read_text().strip())
            os.kill(existing_pid, 0)  # Signal 0 = check if process exists
            print(
                f"Error: Another agent-loop is running (PID {existing_pid})",
                file=__import__("sys").stderr,
            )
            return False
        except (OSError, ValueError):
            # Stale lock — previous process died
            lock_path.unlink(missing_ok=True)

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(str(os.getpid()))
    return True


def release_lock(project_root: Path):
    """Release PID lock. Only removes if we own it."""
    lock_path = project_root / LOCK_FILE
    try:
        if lock_path.exists() and int(lock_path.read_text().strip()) == os.getpid():
            lock_path.unlink()
    except (OSError, ValueError):
        pass  # Already cleaned up or corrupted


def ensure_opencode_provider(config: dict):
    """Ensure opencode.jsonc has an 'agent-loop' provider block.

    Uses {env:VAR} syntax so opencode expands the API key at runtime.
    Never writes the actual key to disk.
    """
    opencode_config_path = Path.home() / ".config" / "opencode" / "opencode.jsonc"

    provider_block = {
        "agent-loop": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Agent Loop (IAgent)",
            "options": {
                "baseURL": config["api"]["base_url"],
                "apiKey": f"{{env:{config['api']['api_key_env']}}}",
            },
            "models": {
                "standard": {
                    "id": "iagent/standard",
                    "name": "IAgent Standard (DeepSeek-V4-Flash)",
                }
            },
        }
    }

    # Read existing config
    if opencode_config_path.exists():
        try:
            # Naive JSONC parse: strip // comments and trailing commas
            raw = opencode_config_path.read_text()
            # Remove // line comments (naive but works for well-formed JSONC)
            lines = []
            for line in raw.split("\n"):
                # Remove // comments (not inside strings, but good enough)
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
                lines.append(line)
            cleaned = "\n".join(lines)

            # Remove trailing commas before ] or }
            import re
            cleaned = re.sub(r",(\s*[}\]])", r"\1", cleaned)

            existing = json.loads(cleaned)
        except (json.JSONDecodeError, Exception):
            # If we can't parse it, back it up and start fresh
            backup = opencode_config_path.with_suffix(".jsonc.bak")
            shutil.copy2(opencode_config_path, backup)
            print(
                f"Warning: Could not parse {opencode_config_path}. "
                f"Backed up to {backup}",
                file=__import__("sys").stderr,
            )
            existing = {}
    else:
        existing = {}

    # Check if agent-loop provider already configured
    existing_providers = existing.get("provider", {})
    if "agent-loop" in existing_providers:
        existing_block = existing_providers["agent-loop"]
        expected_url = config["api"]["base_url"]
        existing_url = (
            existing_block.get("options", {}).get("baseURL", "")
            if isinstance(existing_block, dict)
            else ""
        )
        if existing_url == expected_url:
            return  # Already correctly configured
        # Different URL — update
        print("[agent-loop] Updating opencode agent-loop provider config...")

    # Merge in our provider
    if "provider" not in existing:
        existing["provider"] = {}
    existing["provider"]["agent-loop"] = provider_block["agent-loop"]

    # Write back with pretty formatting
    # We use a simple approach: wrap provider in the top-level structure
    output = {
        **{k: v for k, v in existing.items() if k != "provider"},
        "provider": existing["provider"],
    }

    opencode_config_path.parent.mkdir(parents=True, exist_ok=True)
    opencode_config_path.write_text(json.dumps(output, indent=2) + "\n")


def _load_prompt(name: str) -> str:
    """Load a prompt template from the bundled prompts directory."""
    prompt_dir = Path(__file__).resolve().parent / "prompts"
    prompt_file = prompt_dir / f"{name}.md"
    if not prompt_file.exists():
        raise FileNotFoundError(f"Prompt file not found: {prompt_file}")
    return prompt_file.read_text()


def run_opencode(
    prompt: str,
    config: dict,
    project_root: Path,
) -> subprocess.CompletedProcess:
    """Invoke opencode with the given prompt and config.

    Returns the CompletedProcess from subprocess.run.
    stdout/stderr pass through to terminal — no capture.
    """
    ensure_opencode_provider(config)

    model = config["opencode"]["model"]  # e.g., "agent-loop/standard"

    return subprocess.run(
        ["opencode", "run", "--model", model, prompt],
        cwd=project_root,
        # stdout/stderr pass through to terminal
    )


def run_loop(
    project_root: Path,
    task: Optional[str],
    max_iterations: int,
) -> int:
    """Main loop: detect mode, run opencode, loop until done or max iterations.

    Returns exit code: 0=all done/success, 1=error, 2=max iterations reached.
    """
    from agent_loop.config import load_config

    verify_opencode_available()

    config = load_config(project_root)
    mode = detect_mode(project_root)

    # Init mode
    if mode == "init":
        if not task:
            print(
                "Error: first run requires --task/-t with a project description.",
                file=__import__("sys").stderr,
            )
            return 1

        print(f"[agent-loop] First run — Initializer Agent")
        print(f"[agent-loop] Project: {task}")

        # Create .agent-loop/ directory with project config template
        agent_loop_dir = project_root / ".agent-loop"
        agent_loop_dir.mkdir(parents=True, exist_ok=True)
        project_config = agent_loop_dir / "config.yaml"
        if not project_config.exists():
            project_config.write_text(
                "# Project-level overrides for agent-loop.\n"
                "# Uncomment and modify any settings you want to override.\n\n"
                "# opencode:\n"
                '#   model: "agent-loop/standard"\n\n'
                "# api:\n"
                '#   base_url: "https://iagent.iauto.com/v1"\n'
                '#   api_key_env: "IAUTO_API_KEY"\n'
            )

        init_prompt = _load_prompt("init")
        full_prompt = init_prompt + TASK_TEMPLATE.format(task=task)

        result = run_opencode(full_prompt, config, project_root)
        return result.returncode

    # Execute mode
    for iteration in range(1, max_iterations + 1):
        pending = get_pending_features(project_root)
        if not pending:
            print("\nALL DONE — all features passing")
            return 0

        next_feature = pending[0]
        remaining_count = len(pending)
        print(
            f"\n[agent-loop] Iteration {iteration}/{max_iterations} — "
            f"{remaining_count} pending — next: {next_feature['id']} "
            f"({next_feature['description'][:60]})"
        )

        if not acquire_lock(project_root):
            return 1

        try:
            execute_prompt = _load_prompt("execute")
            result = run_opencode(execute_prompt, config, project_root)

            if result.returncode != 0:
                print(
                    f"\nError: opencode exited with code {result.returncode}",
                    file=__import__("sys").stderr,
                )
                return result.returncode
        finally:
            release_lock(project_root)

    # Max iterations reached
    pending = get_pending_features(project_root)
    if pending:
        ids = ", ".join(f["id"] for f in pending[:5])
        suffix = "..." if len(pending) > 5 else ""
        print(
            f"\nMax iterations ({max_iterations}) reached. "
            f"{len(pending)} pending: {ids}{suffix}"
        )
        return 2

    return 0
```

- [ ] **Step 4: Run runner tests**

```bash
cd agent-loop
python -m pytest tests/test_runner.py -v
```

Expected: all tests PASS

- [ ] **Step 5: Commit**

```bash
cd agent-loop
git add agent_loop/runner.py tests/test_runner.py
git commit -m "feat: runner with opencode integration, PID lock, and loop control"
```

---

### Task 5: Config Init Command & Auto-Generation

**Files:**
- Modify: `agent-loop/agent_loop/cli.py` (already done in Task 3 — verify `config_init` works)
- Create: `agent-loop/agent_loop/config.py` (already has helper functions from Task 2)

**Note:** `config_init` was written in Task 3. This task verifies it works end-to-end.

- [ ] **Step 1: Test config init creates global config**

```bash
mkdir -p /tmp/test-agent-loop-config
HOME=/tmp/test-agent-loop-config agent-loop config init
```

Expected:
```
Config created: /tmp/test-agent-loop-config/.config/agent-loop/config.yaml
Edit this file to set your API key env var name and model preferences.
```

- [ ] **Step 2: Verify generated config content**

```bash
cat /tmp/test-agent-loop-config/.config/agent-loop/config.yaml
```

Expected: Contains `opencode:`, `model: "agent-loop/standard"`, `api_key_env: "IAUTO_API_KEY"`.

- [ ] **Step 3: Test idempotent — second call should warn**

```bash
HOME=/tmp/test-agent-loop-config agent-loop config init
```

Expected:
```
Config already exists: /tmp/test-agent-loop-config/.config/agent-loop/config.yaml
Remove it first to regenerate, or edit it directly.
```

- [ ] **Step 4: Commit** (if any changes were needed)

```bash
# Only if we fixed something in cli.py or config.py
cd agent-loop
git add -u
git commit -m "test: verify config init command works end-to-end"
```

---

### Task 6: Dashboard Server & REST API

**Files:**
- Create: `agent-loop/dashboard/server.py`
- Create: `agent-loop/dashboard/api.py`
- Create: `agent-loop/tests/test_dashboard.py`

**Interfaces:**
- Produces: `run_server(project_root, port, auto_open) -> None` — starts Flask dev server
- Produces: `create_app(project_root) -> Flask` — Flask app factory
- Produces: API endpoints: `/api/state`, `/api/features`, `/api/timeline`, `/api/artifacts`, `/api/git-log`, `/api/config`
- Consumes: `load_config()` from Task 2, `get_pending_features()` from Task 4

- [ ] **Step 1: Write failing API tests**

File: `agent-loop/tests/test_dashboard.py`
```python
"""Tests for dashboard REST API."""

import json
import os
from pathlib import Path

import pytest
from dashboard.api import (
    create_app,
    parse_progress_log,
    get_feature_categories,
    check_running,
)


class TestParseProgressLog:
    def test_extracts_sessions(self, tmp_path):
        log = tmp_path / ".claude-progress.txt"
        log.write_text(
            "=== Session: 2026-01-01T00:00:00Z ===\n"
            "Agent: init\n"
            "What was done:\n"
            "- Created feature_list.json\n\n"
            "=== Session: 2026-01-02T00:00:00Z ===\n"
            "Agent: execute\n"
            "Feature: F0001 - Setup\n"
        )
        sessions = parse_progress_log(tmp_path)
        assert len(sessions) == 2
        assert sessions[0]["agent"] == "init"
        assert sessions[1]["feature"] == "F0001"

    def test_returns_empty_for_missing_file(self, tmp_path):
        sessions = parse_progress_log(tmp_path)
        assert sessions == []


class TestFeatureCategories:
    def test_groups_by_category(self):
        features = [
            {"id": "F0001", "category": "setup", "passes": True},
            {"id": "F0002", "category": "setup", "passes": False},
            {"id": "F0003", "category": "data", "passes": True},
        ]
        result = get_feature_categories(features)
        assert result["setup"] == {"total": 2, "passing": 1}
        assert result["data"] == {"total": 1, "passing": 1}


class TestCheckRunning:
    def test_running_when_lock_exists_and_pid_alive(self, tmp_path, monkeypatch):
        lock = tmp_path / ".agent-loop" / "agent-loop.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text(str(os.getpid()))
        assert check_running(tmp_path) is True

    def test_not_running_when_no_lock(self, tmp_path):
        assert check_running(tmp_path) is False

    def test_not_running_when_stale_lock(self, tmp_path):
        lock = tmp_path / ".agent-loop" / "agent-loop.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text("1")  # PID 1 unlikely to be alive in test
        assert check_running(tmp_path) is False
```

- [ ] **Step 2: Run tests — should fail**

```bash
cd agent-loop
python -m pytest tests/test_dashboard.py -v
```

Expected: FAIL (no api module yet)

- [ ] **Step 3: Implement dashboard/api.py**

File: `agent-loop/dashboard/api.py`
```python
"""REST API endpoints for the Loop Visualization Studio."""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify


def parse_progress_log(project_root: Path) -> list[dict]:
    """Parse .claude-progress.txt into a list of session dicts."""
    progress_file = project_root / ".claude-progress.txt"
    if not progress_file.exists():
        return []

    content = progress_file.read_text()
    sessions = []
    current = None

    for line in content.split("\n"):
        if line.startswith("=== Session:"):
            if current:
                sessions.append(current)
            ts = line.replace("=== Session:", "").replace("===", "").strip()
            current = {
                "timestamp": ts,
                "agent": "",
                "feature": "",
                "summary": [],
            }
        elif current is not None:
            if line.startswith("Agent:"):
                current["agent"] = line.replace("Agent:", "").strip()
            elif line.startswith("Feature:"):
                current["feature"] = line.replace("Feature:", "").strip()
            elif line.startswith("- "):
                current["summary"].append(line[2:].strip())

    if current:
        sessions.append(current)

    return sessions


def get_feature_categories(features: list[dict]) -> dict:
    """Group features by category with pass counts."""
    categories = {}
    for f in features:
        cat = f.get("category", "uncategorized")
        if cat not in categories:
            categories[cat] = {"total": 0, "passing": 0}
        categories[cat]["total"] += 1
        if f["passes"]:
            categories[cat]["passing"] += 1
    return categories


def check_running(project_root: Path) -> bool:
    """Check if an agent-loop is currently running by PID lock."""
    lock_path = project_root / ".agent-loop" / "agent-loop.lock"
    if not lock_path.exists():
        return False
    try:
        pid = int(lock_path.read_text().strip())
        os.kill(pid, 0)  # Check if process exists
        return True
    except (OSError, ValueError):
        return False


def estimate_remaining(
    sessions: list[dict], pending_count: int
) -> str | None:
    """Estimate remaining time based on average session duration."""
    if not sessions or pending_count == 0 or len(sessions) < 2:
        return None

    try:
        first_ts = datetime.fromisoformat(sessions[0]["timestamp"])
        last_ts = datetime.fromisoformat(sessions[-1]["timestamp"])
        elapsed = (last_ts - first_ts).total_seconds()
        count = len(sessions)
        avg_seconds = elapsed / count
        remaining_seconds = avg_seconds * pending_count

        if remaining_seconds < 60:
            return "< 1min"
        elif remaining_seconds < 3600:
            return f"{int(remaining_seconds / 60)}min"
        else:
            hours = remaining_seconds / 3600
            return f"{hours:.1f}h"
    except (ValueError, KeyError):
        return None


def create_app(project_root: Path) -> Flask:
    """Create Flask app for the dashboard."""
    app = Flask(__name__)

    @app.route("/api/state")
    def api_state():
        feature_file = project_root / "feature_list.json"
        if not feature_file.exists():
            return jsonify({"error": "No project found", "running": False})

        with open(feature_file) as f:
            data = json.load(f)

        features = data["features"]
        total = len(features)
        passing = sum(1 for f in features if f["passes"])
        pending = total - passing
        pending_features = [f for f in features if not f["passes"]]
        pending_features.sort(key=lambda f: (f["priority"], f["id"]))

        sessions = parse_progress_log(project_root)
        running = check_running(project_root)

        current_feature = pending_features[0]["id"] if pending_features else None
        estimated = estimate_remaining(sessions, pending)

        progress_file = project_root / ".claude-progress.txt"
        last_activity = None
        if progress_file.exists():
            mtime = progress_file.stat().st_mtime
            last_activity = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()

        return jsonify({
            "project": data.get("project", "Unknown"),
            "running": running,
            "features": {
                "total": total,
                "passing": passing,
                "pending": pending,
                "by_category": get_feature_categories(features),
            },
            "session_count": len(sessions),
            "current_feature": current_feature,
            "estimated_remaining": estimated,
            "last_activity": last_activity,
        })

    @app.route("/api/features")
    def api_features():
        feature_file = project_root / "feature_list.json"
        if not feature_file.exists():
            return jsonify({"error": "feature_list.json not found"}), 404

        with open(feature_file) as f:
            data = json.load(f)

        return jsonify(data["features"])

    @app.route("/api/timeline")
    def api_timeline():
        sessions = parse_progress_log(project_root)
        return jsonify(sessions)

    @app.route("/api/artifacts")
    def api_artifacts():
        artifacts = {}

        feature_file = project_root / "feature_list.json"
        if feature_file.exists():
            artifacts["feature_list"] = json.loads(feature_file.read_text())

        progress_file = project_root / ".claude-progress.txt"
        if progress_file.exists():
            artifacts["progress_log"] = progress_file.read_text()

        init_sh = project_root / "init.sh"
        if init_sh.exists():
            artifacts["init_sh"] = init_sh.read_text()

        return jsonify(artifacts)

    @app.route("/api/git-log")
    def api_git_log():
        try:
            result = subprocess.run(
                ["git", "log", "--oneline", "--all", "-20"],
                capture_output=True,
                text=True,
                cwd=project_root,
                timeout=5,
            )
            if result.returncode != 0:
                return jsonify([])

            commits = []
            for line in result.stdout.strip().split("\n"):
                if line:
                    parts = line.split(" ", 1)
                    commits.append({
                        "hash": parts[0],
                        "message": parts[1] if len(parts) > 1 else "",
                    })
            return jsonify(commits)
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return jsonify([])

    @app.route("/api/config")
    def api_config():
        from agent_loop.config import load_config

        config = load_config(project_root)
        # Redact sensitive info
        safe = dict(config)
        if "api" in safe and "api_key_env" in safe["api"]:
            safe["api"] = dict(safe["api"])
            safe["api"]["api_key_env"] = (
                safe["api"]["api_key_env"] + " (env var name — not the key)"
            )
        return jsonify(safe)

    return app
```

- [ ] **Step 4: Implement dashboard/server.py**

File: `agent-loop/dashboard/server.py`
```python
"""Dashboard server startup."""

import webbrowser
from pathlib import Path

from dashboard.api import create_app


def run_server(project_root: Path, port: int, auto_open: bool):
    """Start the Loop Visualization Studio server.

    Detects project root: checks for feature_list.json in project_root.
    Shows setup page if no project found.
    """
    # Validate project
    feature_file = project_root / "feature_list.json"
    if not feature_file.exists():
        print(
            f"Warning: No feature_list.json found in {project_root}.\n"
            "Dashboard will show 'No project found' state."
        )

    app = create_app(project_root)

    # Print startup info
    url = f"http://localhost:{port}"
    print(f"\n  Loop Visualization Studio")
    print(f"  {url}")
    print(f"  Project: {project_root}")
    print(f"  Press Ctrl+C to stop\n")

    if auto_open:
        webbrowser.open(url)

    app.run(host="127.0.0.1", port=port, debug=False)
```

- [ ] **Step 5: Create dashboard templates/index.html stub**

File: `agent-loop/dashboard/templates/index.html`
```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent Loop Studio</title>
    <link rel="stylesheet" href="/static/style.css">
</head>
<body>
    <div id="app">
        <header>
            <h1>🔄 Agent Loop Studio</h1>
            <span id="status-badge">⏸ Idle</span>
        </header>
        <main>
            <div id="loading">Loading project state...</div>
        </main>
    </div>
    <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 6: Run dashboard API tests**

```bash
cd agent-loop
python -m pytest tests/test_dashboard.py -v
```

Expected: all tests PASS

- [ ] **Step 7: Commit**

```bash
cd agent-loop
git add dashboard/ tests/test_dashboard.py
git commit -m "feat: dashboard Flask server with REST API endpoints"
```

---

### Task 7: Dashboard Frontend — Dark Professional Theme

**Files:**
- Create/Modify: `agent-loop/dashboard/static/style.css` (dark theme)
- Create/Modify: `agent-loop/dashboard/static/app.js` (full SPA)
- Modify: `agent-loop/dashboard/templates/index.html` (full layout)

**Interfaces:**
- Consumes: All REST endpoints from Task 6
- Produces: Interactive SPA with 5 tab panels (Overview, Features, Timeline, Artifacts, Settings)

- [ ] **Step 1: Write full index.html layout**

File: `agent-loop/dashboard/templates/index.html` (replace stub)
```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Agent Loop Studio</title>
    <link rel="stylesheet" href="/static/style.css">
</head>
<body>
    <div id="app">
        <header class="top-bar">
            <div class="top-left">
                <span class="logo">🔄 Agent Loop Studio</span>
                <span id="project-name">—</span>
            </div>
            <div class="top-right">
                <span id="status-badge" class="badge idle">⏸ Idle</span>
            </div>
        </header>
        <div class="layout">
            <nav class="sidebar">
                <button class="nav-btn active" data-panel="overview">
                    <span class="icon">📊</span> Overview
                </button>
                <button class="nav-btn" data-panel="features">
                    <span class="icon">🗂️</span> Features
                </button>
                <button class="nav-btn" data-panel="timeline">
                    <span class="icon">📜</span> Timeline
                </button>
                <button class="nav-btn" data-panel="artifacts">
                    <span class="icon">📄</span> Artifacts
                </button>
                <button class="nav-btn" data-panel="settings">
                    <span class="icon">🔧</span> Settings
                </button>
            </nav>
            <main class="content" id="main-content">
                <div id="loading" class="loading">Loading project state…</div>
            </main>
        </div>
    </div>
    <script src="/static/app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Write dark theme CSS**

File: `agent-loop/dashboard/static/style.css`
```css
/* === Reset & Base === */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

:root {
  --bg-primary: #0d1117;
  --bg-secondary: #161b22;
  --bg-card: #1c2129;
  --bg-hover: #21262d;
  --border: #30363d;
  --text-primary: #e6edf3;
  --text-secondary: #8b949e;
  --text-muted: #6e7681;
  --green: #3fb950;
  --yellow: #d29922;
  --blue: #58a6ff;
  --red: #f85149;
  --purple: #a371f7;
  --font-mono: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
  --font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  --radius: 8px;
}

body {
  background: var(--bg-primary);
  color: var(--text-primary);
  font-family: var(--font-sans);
  line-height: 1.5;
  min-height: 100vh;
}

/* === Top Bar === */
.top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 24px;
  background: var(--bg-secondary);
  border-bottom: 1px solid var(--border);
}
.logo { font-size: 1.1rem; font-weight: 600; }
#project-name { color: var(--text-secondary); margin-left: 8px; font-size: 0.95rem; }

/* === Status Badges === */
.badge {
  padding: 4px 12px;
  border-radius: 20px;
  font-size: 0.85rem;
  font-weight: 500;
}
.badge.running { background: rgba(63, 185, 80, 0.15); color: var(--green); }
.badge.idle { background: rgba(139, 148, 158, 0.15); color: var(--text-secondary); }
.badge.complete { background: rgba(88, 166, 255, 0.15); color: var(--blue); }
.badge.error { background: rgba(248, 81, 73, 0.15); color: var(--red); }

/* === Layout === */
.layout { display: flex; height: calc(100vh - 53px); }
.sidebar {
  width: 200px;
  background: var(--bg-secondary);
  border-right: 1px solid var(--border);
  padding: 16px 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.nav-btn {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 20px;
  background: none;
  border: none;
  color: var(--text-secondary);
  font-size: 0.9rem;
  cursor: pointer;
  transition: all 0.15s;
  text-align: left;
}
.nav-btn:hover { background: var(--bg-hover); color: var(--text-primary); }
.nav-btn.active { background: var(--bg-hover); color: var(--text-primary); border-left: 3px solid var(--blue); }
.nav-btn .icon { font-size: 1.1rem; width: 24px; text-align: center; }

.content { flex: 1; padding: 24px; overflow-y: auto; }
.loading { color: var(--text-muted); padding: 40px; text-align: center; font-size: 1.1rem; }

/* === Summary Cards === */
.summary-cards {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 16px;
  margin-bottom: 24px;
}
.card {
  background: var(--bg-card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  text-align: center;
}
.card .value { font-size: 2rem; font-weight: 700; display: block; }
.card .label { color: var(--text-secondary); font-size: 0.85rem; margin-top: 4px; display: block; }
.card .value.green { color: var(--green); }
.card .value.yellow { color: var(--yellow); }
.card .value.blue { color: var(--blue); }
.card .value.purple { color: var(--purple); }

/* === Progress Bar === */
.progress-section { margin-bottom: 24px; }
.progress-bar-wrap {
  background: var(--bg-primary);
  border-radius: var(--radius);
  height: 12px;
  overflow: hidden;
  margin-top: 8px;
}
.progress-bar {
  height: 100%;
  border-radius: var(--radius);
  transition: width 0.5s ease;
}
.progress-bar.green { background: var(--green); }
.progress-bar.yellow { background: var(--yellow); }

/* === Panels === */
.panel { display: none; }
.panel.active { display: block; }

/* === Feature List === */
.feature-group { margin-bottom: 20px; }
.feature-group h3 {
  color: var(--text-secondary);
  font-size: 0.85rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 8px;
  padding-bottom: 4px;
  border-bottom: 1px solid var(--border);
}
.feature-item {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 4px;
  transition: background 0.1s;
}
.feature-item:hover { background: var(--bg-hover); }
.feature-status {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  margin-top: 4px;
  flex-shrink: 0;
}
.feature-status.pass { background: var(--green); }
.feature-status.pending { background: var(--yellow); }
.feature-status.active { background: var(--blue); animation: pulse 1.5s infinite; }

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.feature-body { flex: 1; }
.feature-id { font-family: var(--font-mono); font-size: 0.8rem; color: var(--text-muted); }
.feature-desc { font-size: 0.95rem; margin-top: 2px; }
.feature-steps {
  margin-top: 8px;
  padding: 8px 12px;
  background: var(--bg-primary);
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: 0.8rem;
  color: var(--text-secondary);
  display: none;
}
.feature-item.expanded .feature-steps { display: block; }

/* === Timeline === */
.timeline-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 8px 0;
  border-bottom: 1px solid var(--border);
}
.timeline-label {
  width: 180px;
  flex-shrink: 0;
  font-family: var(--font-mono);
  font-size: 0.85rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.timeline-track {
  flex: 1;
  display: flex;
  gap: 4px;
}
.timeline-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}
.timeline-dot.done { background: var(--green); }
.timeline-dot.current { background: var(--blue); animation: pulse 1.5s infinite; }
.timeline-dot.pending { background: var(--yellow); opacity: 0.3; }

/* === Artifacts === */
.artifact-tabs { display: flex; gap: 4px; margin-bottom: 16px; }
.artifact-tab {
  padding: 6px 14px;
  background: var(--bg-card);
  border: 1px solid var(--border);
  color: var(--text-secondary);
  border-radius: 4px 4px 0 0;
  cursor: pointer;
  font-size: 0.85rem;
}
.artifact-tab.active { background: var(--bg-primary); color: var(--text-primary); border-bottom-color: var(--bg-primary); }
.artifact-content {
  background: var(--bg-primary);
  border: 1px solid var(--border);
  border-radius: 0 var(--radius) var(--radius) var(--radius);
  padding: 20px;
  font-family: var(--font-mono);
  font-size: 0.82rem;
  white-space: pre-wrap;
  max-height: 500px;
  overflow-y: auto;
}

/* === Settings === */
.settings-table { width: 100%; border-collapse: collapse; }
.settings-table th, .settings-table td {
  text-align: left;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border);
}
.settings-table th {
  color: var(--text-secondary);
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.settings-table td.source { color: var(--text-muted); font-size: 0.85rem; }

/* === Session Log & Git === */
.bottom-panels { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 24px; }
.log-panel { background: var(--bg-card); border: 1px solid var(--border); border-radius: var(--radius); padding: 16px; }
.log-panel h3 { font-size: 0.85rem; color: var(--text-secondary); margin-bottom: 12px; text-transform: uppercase; letter-spacing: 0.05em; }
.log-entry, .git-entry {
  padding: 6px 0;
  border-bottom: 1px solid var(--border);
  font-size: 0.85rem;
}
.log-entry:last-child, .git-entry:last-child { border-bottom: none; }
.git-hash { font-family: var(--font-mono); color: var(--blue); }

/* === Error State === */
.empty-state {
  text-align: center;
  padding: 60px 40px;
  color: var(--text-secondary);
}
.empty-state .icon { font-size: 3rem; margin-bottom: 16px; }
.empty-state h2 { font-size: 1.3rem; margin-bottom: 8px; color: var(--text-primary); }
.empty-state code {
  background: var(--bg-card);
  padding: 2px 8px;
  border-radius: 4px;
  font-family: var(--font-mono);
  color: var(--text-primary);
}

/* === CTA === */
.cta {
  display: inline-block;
  margin-top: 12px;
  padding: 8px 20px;
  background: var(--blue);
  color: #fff;
  border-radius: var(--radius);
  text-decoration: none;
  font-weight: 500;
  cursor: pointer;
}
```

- [ ] **Step 3: Write vanilla JS SPA**

File: `agent-loop/dashboard/static/app.js`
```javascript
// Agent Loop Studio — vanilla JS SPA
const state = { currentPanel: 'overview', pollingInterval: null };

document.addEventListener('DOMContentLoaded', () => {
  setupNavigation();
  fetchState();
  startPolling();
});

function setupNavigation() {
  document.querySelectorAll('.nav-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.currentPanel = btn.dataset.panel;
      renderPanel();
    });
  });
}

function startPolling() {
  state.pollingInterval = setInterval(fetchState, 2000);
}

function stopPolling() {
  if (state.pollingInterval) {
    clearInterval(state.pollingInterval);
    state.pollingInterval = null;
  }
}

async function fetchState() {
  try {
    const res = await fetch('/api/state');
    const data = await res.json();

    if (data.error) {
      renderEmptyState(data.error);
      stopPolling();
      return;
    }

    state.data = data;
    updateTopBar();
    renderPanel();

    if (data.running) {
      state.pollingInterval = state.pollingInterval || setInterval(fetchState, 2000);
    } else {
      clearInterval(state.pollingInterval);
      state.pollingInterval = setInterval(fetchState, 30000);
    }
  } catch (err) {
    console.error('Failed to fetch state:', err);
  }
}

function updateTopBar() {
  const d = state.data;
  document.getElementById('project-name').textContent = d.project;
  const badge = document.getElementById('status-badge');
  badge.className = 'badge';

  if (d.running) {
    badge.classList.add('running');
    badge.textContent = '⏺ Running';
  } else if (d.features.pending === 0) {
    badge.classList.add('complete');
    badge.textContent = '✅ Complete';
  } else {
    badge.classList.add('idle');
    badge.textContent = '⏸ Idle';
  }
}

function renderPanel() {
  if (!state.data) return;
  switch (state.currentPanel) {
    case 'overview': renderOverview(); break;
    case 'features': renderFeatures(); break;
    case 'timeline': renderTimeline(); break;
    case 'artifacts': renderArtifacts(); break;
    case 'settings': renderSettings(); break;
  }
}

function renderOverview() {
  const d = state.data;
  const f = d.features;
  const pct = f.total > 0 ? Math.round((f.passing / f.total) * 100) : 0;

  document.getElementById('main-content').innerHTML = `
    <div class="summary-cards">
      <div class="card"><span class="value purple">${f.total}</span><span class="label">Features</span></div>
      <div class="card"><span class="value green">${f.passing}</span><span class="label">Passing</span></div>
      <div class="card"><span class="value yellow">${f.pending}</span><span class="label">Pending</span></div>
      <div class="card"><span class="value blue">${pct}%</span><span class="label">Complete</span></div>
      <div class="card"><span class="value">${d.session_count}</span><span class="label">Sessions</span></div>
    </div>

    <div class="progress-section">
      <span style="color: var(--text-secondary); font-size: 0.9rem;">Progress</span>
      <div class="progress-bar-wrap">
        <div class="progress-bar ${pct === 100 ? 'green' : 'yellow'}" style="width: ${pct}%"></div>
      </div>
    </div>

    ${d.current_feature ? `<p style="color: var(--text-secondary); margin-bottom: 8px;">→ Next feature: <span style="color: var(--blue); font-family: var(--font-mono);">${d.current_feature}</span></p>` : ''}
    ${d.estimated_remaining ? `<p style="color: var(--text-secondary); margin-bottom: 8px;">⏱ Estimated remaining: <span style="color: var(--text-primary);">${d.estimated_remaining}</span></p>` : ''}

    <div class="bottom-panels">
      <div class="log-panel">
        <h3>Recent Activity</h3>
        <div id="session-log">Loading…</div>
      </div>
      <div class="log-panel">
        <h3>Git History</h3>
        <div id="git-log">Loading…</div>
      </div>
    </div>
  `;

  // Fetch additional data
  fetch('/api/timeline').then(r => r.json()).then(sessions => {
    const el = document.getElementById('session-log');
    if (!el) return;
    const recent = sessions.slice(-5).reverse();
    el.innerHTML = recent.length === 0
      ? '<div class="log-entry" style="color: var(--text-muted);">No sessions yet</div>'
      : recent.map(s => `
        <div class="log-entry">
          <span style="color: var(--text-muted);">${s.timestamp?.slice(0, 16) || '?'}</span>
          ${s.feature ? `<span style="color: var(--blue);"> ${s.feature}</span>` : ''}
          ${s.agent ? `<span style="color: var(--text-secondary);"> (${s.agent})</span>` : ''}
        </div>`).join('');
  });

  fetch('/api/git-log').then(r => r.json()).then(commits => {
    const el = document.getElementById('git-log');
    if (!el) return;
    const recent = commits.slice(0, 5);
    el.innerHTML = recent.length === 0
      ? '<div class="log-entry" style="color: var(--text-muted);">No commits yet</div>'
      : recent.map(c => `
        <div class="git-entry">
          <span class="git-hash">${c.hash}</span>
          <span> ${c.message}</span>
        </div>`).join('');
  });
}

function renderFeatures() {
  const d = state.data;
  if (!d || d.features.total === 0) {
    document.getElementById('main-content').innerHTML = '<div class="loading">No features found.</div>';
    return;
  }

  fetch('/api/features').then(r => r.json()).then(features => {
    if (features.error) {
      document.getElementById('main-content').innerHTML = '<div class="loading">Error loading features.</div>';
      return;
    }
    const groups = {};
    features.forEach(f => {
      const cat = f.category || 'uncategorized';
      if (!groups[cat]) groups[cat] = [];
      groups[cat].push(f);
    });

    const currentId = d.current_feature;
    let html = '';
    for (const [cat, items] of Object.entries(groups)) {
      html += `<div class="feature-group"><h3>${cat} (${items.filter(f => f.passes).length}/${items.length})</h3>`;
      items.forEach(f => {
        const statusClass = f.passes ? 'pass' : (f.id === currentId && d.running ? 'active' : 'pending');
        const statusLabel = f.passes ? '✓' : (f.id === currentId && d.running ? '⟳' : '○');
        html += `
          <div class="feature-item" data-id="${f.id}" onclick="this.classList.toggle('expanded')">
            <div class="feature-status ${statusClass}" title="${statusLabel}"></div>
            <div class="feature-body">
              <span class="feature-id">${f.id}</span>
              <div class="feature-desc">${f.description}</div>
              <div class="feature-steps">${(f.steps || []).map((s, i) => `${i + 1}. ${s}`).join('<br>')}</div>
            </div>
          </div>`;
      });
      html += '</div>';
    }
    document.getElementById('main-content').innerHTML = html;
  });
}

function renderTimeline() {
  fetch('/api/features').then(r => r.json()).then(features => {
    if (!Array.isArray(features)) {
      document.getElementById('main-content').innerHTML = '<div class="loading">No data.</div>';
      return;
    }
    features.sort((a, b) => a.id.localeCompare(b.id));
    let html = '<h3 style="margin-bottom: 16px; color: var(--text-secondary);">Feature Completion Timeline</h3>';
    features.forEach(f => {
      const statusClass = f.passes ? 'done' : (f.id === state.data?.current_feature && state.data?.running ? 'current' : 'pending');
      html += `
        <div class="timeline-row">
          <span class="timeline-label">${f.id} ${f.description.slice(0, 30)}</span>
          <div class="timeline-track">
            <span class="timeline-dot ${statusClass}"></span>
          </div>
        </div>`;
    });
    document.getElementById('main-content').innerHTML = html;
  });
}

function renderArtifacts() {
  document.getElementById('main-content').innerHTML = `
    <div class="artifact-tabs">
      <button class="artifact-tab active" data-artifact="feature-list">feature_list.json</button>
      <button class="artifact-tab" data-artifact="progress">.claude-progress.txt</button>
      <button class="artifact-tab" data-artifact="init-sh">init.sh</button>
    </div>
    <div class="artifact-content" id="artifact-content">Loading…</div>
  `;

  document.querySelectorAll('.artifact-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.artifact-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      loadArtifact(tab.dataset.artifact);
    });
  });

  loadArtifact('feature-list');
}

function loadArtifact(name) {
  fetch('/api/artifacts').then(r => r.json()).then(data => {
    const el = document.getElementById('artifact-content');
    if (!el) return;
    let content;
    switch (name) {
      case 'feature-list':
        content = data.feature_list ? JSON.stringify(data.feature_list, null, 2) : '(not found)';
        break;
      case 'progress':
        content = data.progress_log || '(not found)';
        break;
      case 'init-sh':
        content = data.init_sh || '(not found)';
        break;
    }
    el.textContent = content;
  });
}

function renderSettings() {
  fetch('/api/config').then(r => r.json()).then(config => {
    let html = '<table class="settings-table"><thead><tr><th>Setting</th><th>Value</th><th>Source</th></tr></thead><tbody>';
    const rows = [
      ['Model', config.opencode?.model || '—', 'config.yaml'],
      ['API Base URL', config.api?.base_url || '—', 'config.yaml'],
      ['API Key Env', config.api?.api_key_env || '—', 'config.yaml'],
      ['Dashboard Port', config.dashboard?.port || '—', 'config.yaml'],
      ['Auto-open', config.dashboard?.auto_open ? 'yes' : 'no', 'config.yaml'],
      ['Max Iterations', config.loop?.max_iterations || '—', 'config.yaml'],
    ];
    rows.forEach(([setting, value, source]) => {
      html += `<tr><td>${setting}</td><td>${value}</td><td class="source">${source}</td></tr>`;
    });
    html += '</tbody></table>';
    document.getElementById('main-content').innerHTML = html;
  });
}

function renderEmptyState(message) {
  document.getElementById('main-content').innerHTML = `
    <div class="empty-state">
      <div class="icon">📂</div>
      <h2>No Project Found</h2>
      <p>${message || 'Run <code>agent-loop -t "describe your project"</code> to initialize.'}</p>
      <p style="margin-top: 12px;">Then run <code>agent-loop dashboard</code> again.</p>
    </div>
  `;
}
```

- [ ] **Step 4: Verify templates directory is served by Flask**

Flask serves `static/` and `templates/` automatically when `Flask(__name__)` is created with the correct package. The `dashboard/server.py` already imports `create_app` from `dashboard.api` — Flask should auto-detect the `templates/` and `static/` directories relative to the `dashboard` package.

Add a route in `dashboard/api.py` for the index page:

File: `agent-loop/dashboard/api.py` — add to `create_app()`:
```python
    from flask import render_template

    @app.route("/")
    def index():
        return render_template("index.html")
```

- [ ] **Step 5: Commit**

```bash
cd agent-loop
git add dashboard/
git commit -m "feat: dark dashboard frontend with 5-panel SPA"
```

---

### Task 8: Integration, End-to-End Test & Polish

**Files:**
- Modify: various files for bug fixes discovered during integration

**Goal:** Verify the full flow works with the example todo-cli project.

- [ ] **Step 1: Verify CLI status against example project**

```bash
cd examples/todo-cli
agent-loop status
```

Expected output:
```
Project: Todo CLI
Features: 10 total, 10 passing, 0 pending
Last session: 2026-05-21T16:35:00Z
Git commits: 10 sessions logged
```

- [ ] **Step 2: Verify dashboard starts and API responds**

```bash
cd examples/todo-cli
agent-loop dashboard --no-open --port 8765 &
sleep 2
curl -s http://localhost:8765/api/state | python -m json.tool | head -20
kill %1
```

Expected: JSON output with `"project": "Todo CLI"`, `"features": {"total": 10, ...}`, `"running": false`.

- [ ] **Step 3: Verify dashboard HTML page loads**

```bash
cd examples/todo-cli
agent-loop dashboard --no-open --port 8766 &
sleep 2
curl -s http://localhost:8766/ | head -5
kill %1
```

Expected: HTML starting with `<!DOCTYPE html>` containing "Agent Loop Studio".

- [ ] **Step 4: Verify PID lock protects against concurrent runs**

```bash
cd examples/todo-cli
# Manually create a lock file with current PID
echo $$ > .agent-loop/agent-loop.lock
# Run should fail
agent-loop 2>&1; echo "Exit: $?"
rm .agent-loop/agent-loop.lock
```

Expected: "Error: Another agent-loop is running (PID ...)" — but actually this won't happen because the runner checks for pending features first. The lock is acquired inside the execute loop. For a more direct test, the `acquire_lock` function returns False when a live PID holds the lock.

- [ ] **Step 5: Run full test suite**

```bash
cd agent-loop
python -m pytest tests/ -v
```

Expected: all tests PASS.

- [ ] **Step 6: Create test for empty/new project status**

```bash
mkdir -p /tmp/test-agent-loop-new
cd /tmp/test-agent-loop-new
agent-loop status
```

Expected: "No project found. Run: agent-loop -t "describe your project""

- [ ] **Step 7: Clean up temp files and commit**

```bash
rm -rf /tmp/test-agent-loop-new /tmp/test-agent-loop-config /tmp/test-empty
```

```bash
cd agent-loop
git add -u
git diff --cached --stat
```

If any changes:
```bash
git commit -m "chore: integration fixes and final polish"
```

- [ ] **Step 8: Final verification — pip install from scratch**

```bash
pip uninstall agent-loop -y 2>/dev/null || true
cd agent-loop
pip install -e .
agent-loop --help
agent-loop status  # in examples/todo-cli/
```

Expected: everything works without errors.

---

## Self-Review Checklist

**1. Spec Coverage:**
- [x] Installable CLI (pyproject.toml, Task 1)
- [x] Zero manual copying (embedded prompts, Task 1)
- [x] Double-layer YAML config (Task 2)
- [x] Visualization Studio (Tasks 6, 7)
- [x] Existing loop/ untouched (sync script copies, Task 1)
- [x] CLI commands: -t, -n, dashboard, status, config init (Task 3)
- [x] Mode detection (Task 3, 4)
- [x] Exit codes 0/1/2 (Task 4)
- [x] PID lock + concurrency (Task 4)
- [x] opencode provider management (Task 4)
- [x] Dashboard REST API (Task 6)
- [x] Dashboard dark theme + 5 panels (Task 7)
- [x] Dashboard polling + state detection (Task 7)
- [x] Status command output (Task 3)
- [x] Config init auto-generation (Task 3, 5)

**2. Placeholder Scan:**
- No TBD, TODO, or "implement later"
- All code steps have actual code, not descriptions
- All test steps have actual test code

**3. Type Consistency:**
- `load_config(project_root: Path) -> dict` — consistent across all tasks
- `get_pending_features(project_root: Path) -> list[dict]` — same signature in runner and cli
- `acquire_lock(project_root: Path) -> bool` / `release_lock(project_root: Path) -> None` — same in runner and tests
- `run_loop(project_root, task, max_iterations) -> int` — matches cli.py usage
- `check_running(project_root: Path) -> bool` — same in dashboard api and tests
- `create_app(project_root: Path) -> Flask` — same in server.py and tests
