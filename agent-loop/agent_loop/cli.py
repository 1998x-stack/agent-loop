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

    exit_code = run_loop(
        project_root=project_root,
        task=task,
        max_iterations=max_iteration,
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


if __name__ == "__main__":
    main()
