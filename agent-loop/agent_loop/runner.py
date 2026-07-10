"""Runner: mode detection, opencode invocation, PID lock, loop control."""

import json
import os
import re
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
    max_iterations: Optional[int] = None,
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
    if task is not None:
        print(
            "Error: project already initialized. Run without -t to continue.",
            file=__import__("sys").stderr,
        )
        return 1

    is_default_single = max_iterations is None
    effective_max = max_iterations if max_iterations is not None else 1

    for iteration in range(1, effective_max + 1):
        pending = get_pending_features(project_root)
        if not pending:
            print("\nALL DONE — all features passing")
            return 0

        next_feature = pending[0]
        remaining_count = len(pending)
        print(
            f"\n[agent-loop] Iteration {iteration}/{effective_max} — "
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

    # Default single-run: return 0 regardless of remaining features
    if is_default_single:
        return 0

    # Max iterations reached
    pending = get_pending_features(project_root)
    if pending:
        ids = ", ".join(f["id"] for f in pending[:5])
        suffix = "..." if len(pending) > 5 else ""
        print(
            f"\nMax iterations ({effective_max}) reached. "
            f"{len(pending)} pending: {ids}{suffix}"
        )
        return 2

    return 0
