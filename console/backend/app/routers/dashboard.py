"""Dashboard data endpoints — state, features, timeline, artifacts, files, config."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.task_manager import get_task
from app.loop_runner import is_running

router = APIRouter(prefix="/api/tasks", tags=["dashboard"])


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


def estimate_remaining(sessions: list[dict], pending_count: int) -> str | None:
    """Estimate remaining time based on average session duration."""
    if not sessions or pending_count == 0 or len(sessions) < 2:
        return None
    try:
        first_ts = datetime.fromisoformat(sessions[0]["timestamp"])
        last_ts = datetime.fromisoformat(sessions[-1]["timestamp"])
        elapsed = (last_ts - first_ts).total_seconds()
        count = len(sessions)
        avg_seconds = elapsed / (count - 1)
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


@router.get("/{task_id}/state")
async def state_endpoint(task_id: str):
    """Full dashboard state snapshot."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    feature_file = task_dir / "feature_list.json"

    if not feature_file.exists():
        return {
            "project": task["name"],
            "running": is_running(task_id),
            "status": task["status"],
            "features": {"total": 0, "passing": 0, "pending": 0, "list": [], "by_category": {}},
            "session_count": 0,
            "current_feature": None,
            "estimated_remaining": None,
            "last_activity": None,
        }

    try:
        with open(feature_file) as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to read feature_list.json: {e}",
        )

    features = data.get("features")
    if not isinstance(features, list):
        raise HTTPException(
            status_code=500,
            detail="feature_list.json has invalid structure: 'features' must be a list",
        )
    total = len(features)
    passing = sum(1 for f in features if f["passes"])
    pending = total - passing
    pending_features = [f for f in features if not f["passes"]]
    pending_features.sort(key=lambda f: (f["priority"], f["id"]))

    sessions = parse_progress_log(task_dir)
    running = is_running(task_id)
    current_feature = pending_features[0]["id"] if pending_features else None
    estimated = estimate_remaining(sessions, pending)

    progress_file = task_dir / ".claude-progress.txt"
    last_activity = None
    if progress_file.exists():
        mtime = progress_file.stat().st_mtime
        last_activity = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()

    return {
        "project": data.get("project", task["name"]),
        "running": running,
        "status": task["status"],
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
    }


@router.get("/{task_id}/features")
async def features_endpoint(task_id: str):
    """Feature list only."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    feature_file = task_dir / "feature_list.json"
    if not feature_file.exists():
        raise HTTPException(status_code=404, detail="feature_list.json not found")

    with open(feature_file) as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=500, detail=f"Failed to parse feature_list.json: {e}")
    return data["features"]


@router.get("/{task_id}/timeline")
async def timeline_endpoint(task_id: str):
    """Timeline of sessions."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    return parse_progress_log(task_dir)


@router.get("/{task_id}/artifacts")
async def artifacts_endpoint(task_id: str):
    """Artifact contents — feature_list.json, .claude-progress.txt, init.sh."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    artifacts = {}

    feature_file = task_dir / "feature_list.json"
    if feature_file.exists():
        try:
            artifacts["feature_list"] = json.loads(feature_file.read_text())
        except (json.JSONDecodeError, OSError):
            pass  # best-effort: return partial artifacts

    progress_file = task_dir / ".claude-progress.txt"
    if progress_file.exists():
        artifacts["progress_log"] = progress_file.read_text()

    init_sh = task_dir / "init.sh"
    if init_sh.exists():
        artifacts["init_sh"] = init_sh.read_text()

    return artifacts


@router.get("/{task_id}/files")
async def files_endpoint(task_id: str):
    """File tree excluding .git, .agent-loop, node_modules, __pycache__."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    task_dir = Path(task["task_dir"])
    ignores = {".git", ".agent-loop", "node_modules", "__pycache__", ".pytest_cache"}

    def walk(path: Path) -> dict | None:
        name = path.name
        if name in ignores:
            return None
        if name.startswith(".") and name != ".claude-progress.txt":
            if path.is_dir():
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

    tree = walk(task_dir)
    return {"root": tree}


@router.get("/{task_id}/config")
async def config_endpoint(task_id: str):
    """Safe config view."""
    task = await get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    return {
        "model": "agent-loop/standard",
        "api_base_url": os.environ.get("IAUTO_BASE_URL", "https://iagent.iauto.com/v1"),
        "api_key_env": "IAUTO_API_KEY (env var — not the key)",
        "port": int(os.environ.get("CONSOLE_PORT", "8080")),
        "task_dir": task["task_dir"],
    }
