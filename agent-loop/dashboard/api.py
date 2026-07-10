"""REST API endpoints for the Loop Visualization Studio."""

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, render_template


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
                raw = line.replace("Feature:", "").strip()
                # Extract just the feature ID (e.g. "F0001" from "F0001 - Setup")
                current["feature"] = raw.split(" - ")[0].split()[0]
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
                "list": features,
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

    @app.route("/api/files")
    def api_files():
        """Return project file tree excluding .git, .agent-loop, node_modules, __pycache__."""
        ignores = {".git", ".agent-loop", "node_modules", "__pycache__", ".pytest_cache",
                   "agent_loop.egg-info", ".codegraph"}

        def walk(path: Path) -> dict | None:
            name = path.name
            if name.startswith(".") and name not in (".claude-progress.txt",):
                if path.is_dir():
                    return None
            if name in ignores:
                return None
            if path.is_file():
                try:
                    size = path.stat().st_size
                except OSError:
                    size = 0
                return {"name": name, "type": "file", "size": size}
            children = []
            try:
                for child in sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name)):
                    node = walk(child)
                    if node:
                        children.append(node)
            except PermissionError:
                pass
            return {"name": name, "type": "dir", "children": children}

        tree = walk(project_root)
        return jsonify({"root": tree})

    @app.route("/")
    def index():
        return render_template("index.html")

    return app
