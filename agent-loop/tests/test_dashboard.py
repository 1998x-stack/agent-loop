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


class TestEstimateRemaining:
    def test_returns_none_for_fewer_than_two_sessions(self):
        from dashboard.api import estimate_remaining
        assert estimate_remaining([], 5) is None
        assert estimate_remaining([{"timestamp": "2026-01-01T00:00:00"}], 5) is None

    def test_returns_none_when_no_pending(self):
        from dashboard.api import estimate_remaining
        sessions = [
            {"timestamp": "2026-01-01T00:00:00"},
            {"timestamp": "2026-01-02T00:00:00"},
        ]
        assert estimate_remaining(sessions, 0) is None

    def test_returns_minutes_for_short_estimate(self):
        from dashboard.api import estimate_remaining
        sessions = [
            {"timestamp": "2026-01-01T00:00:00"},
            {"timestamp": "2026-01-01T00:05:00"},
        ]
        result = estimate_remaining(sessions, 1)
        assert result is not None
        assert "min" in result or "< 1min" in result

    def test_returns_hours_for_long_estimate(self):
        from dashboard.api import estimate_remaining
        sessions = [
            {"timestamp": "2026-01-01T00:00:00"},
            {"timestamp": "2026-01-01T02:00:00"},
        ]
        result = estimate_remaining(sessions, 3)
        assert result is not None
        assert "h" in result

    def test_returns_less_than_min_for_very_short(self):
        from dashboard.api import estimate_remaining
        sessions = [
            {"timestamp": "2026-01-01T00:00:00"},
            {"timestamp": "2026-01-01T00:00:30"},
        ]
        result = estimate_remaining(sessions, 1)
        assert result == "< 1min"


class TestCreateApp:
    def test_state_endpoint_returns_error_when_no_project(self, tmp_path):
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/state")
        data = resp.get_json()
        assert data["error"] == "No project found"
        assert data["running"] is False

    def test_state_endpoint_with_project(self, tmp_path):
        feature_file = tmp_path / "feature_list.json"
        feature_file.write_text(json.dumps({
            "project": "Test Project",
            "features": [
                {"id": "F0001", "category": "setup", "passes": True, "priority": 1},
                {"id": "F0002", "category": "data", "passes": False, "priority": 2},
            ],
        }))
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/state")
        data = resp.get_json()
        assert data["project"] == "Test Project"
        assert data["features"]["total"] == 2
        assert data["features"]["passing"] == 1
        assert data["features"]["pending"] == 1
        assert data["features"]["by_category"]["setup"]["total"] == 1
        assert data["current_feature"] == "F0002"

    def test_features_endpoint(self, tmp_path):
        features_data = [
            {"id": "F0001", "category": "setup", "passes": True, "priority": 1},
        ]
        feature_file = tmp_path / "feature_list.json"
        feature_file.write_text(json.dumps({"features": features_data}))
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/features")
        assert resp.get_json() == features_data

    def test_features_endpoint_missing(self, tmp_path):
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/features")
        assert resp.status_code == 404

    def test_timeline_endpoint(self, tmp_path):
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/timeline")
        assert resp.get_json() == []

    def test_artifacts_endpoint(self, tmp_path):
        (tmp_path / "feature_list.json").write_text('{"features": []}')
        (tmp_path / ".claude-progress.txt").write_text("=== Session: 2026-01-01T00:00:00Z ===\n")
        (tmp_path / "init.sh").write_text("echo hello\n")
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/artifacts")
        data = resp.get_json()
        assert "feature_list" in data
        assert "progress_log" in data
        assert "init_sh" in data

    def test_git_log_endpoint(self, tmp_path):
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/git-log")
        assert isinstance(resp.get_json(), list)

    def test_config_endpoint_redacts_api_key(self, tmp_path):
        config_dir = tmp_path / ".agent-loop"
        config_dir.mkdir(parents=True)
        config_file = config_dir / "config.yaml"
        config_file.write_text("api:\n  api_key_env: DEEPSEEK_API_KEY\n  model: deepseek-chat\n")
        app = create_app(tmp_path)
        client = app.test_client()
        resp = client.get("/api/config")
        data = resp.get_json()
        if "api" in data and "api_key_env" in data["api"]:
            assert "env var name" in data["api"]["api_key_env"]
