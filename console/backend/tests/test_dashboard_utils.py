"""Tests for dashboard utility functions."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import json
from app.routers.dashboard import (
    parse_progress_log,
    get_feature_categories,
    estimate_remaining,
)


class TestParseProgressLog:
    """Tests for .claude-progress.txt parser."""

    def _write_progress(self, tmpdir, content):
        p = Path(str(tmpdir)) / ".claude-progress.txt"
        p.write_text(content)

    def _dir(self, tmpdir) -> Path:
        return Path(str(tmpdir))

    def test_empty_file_returns_empty_list(self, tmpdir):
        self._write_progress(tmpdir, "")
        result = parse_progress_log(self._dir(tmpdir))
        assert result == []

    def test_missing_file_returns_empty_list(self, tmpdir):
        result = parse_progress_log(self._dir(tmpdir))
        assert result == []

    def test_single_session(self, tmpdir):
        content = """=== Session: 2024-01-01T10:00:00 ===
Agent: init

What was done:
- Created feature_list.json
- Initialized git

Verification:
- All good

Issues/blockers:
- None

Next steps:
- Execute Agent should begin
"""
        self._write_progress(tmpdir, content)
        result = parse_progress_log(self._dir(tmpdir))
        assert len(result) == 1
        s = result[0]
        assert s["agent"] == "init"
        assert s["timestamp"] == "2024-01-01T10:00:00"

    def test_multiple_sessions(self, tmpdir):
        content = """=== Session: 2024-01-01T10:00:00 ===
Agent: init
- setup project

=== Session: 2024-01-01T11:00:00 ===
Agent: execute
Feature: F0001 - Add login
- implemented login
"""
        self._write_progress(tmpdir, content)
        result = parse_progress_log(self._dir(tmpdir))
        assert len(result) == 2
        assert result[0]["agent"] == "init"
        assert result[1]["agent"] == "execute"
        assert result[1]["feature"] == "F0001"

    def test_session_with_feature(self, tmpdir):
        content = """=== Session: 2024-06-15T14:30:00Z ===
Agent: execute
Feature: F0005 - User dashboard
- Added dashboard component
- Wrote integration tests
"""
        self._write_progress(tmpdir, content)
        result = parse_progress_log(self._dir(tmpdir))
        assert len(result) == 1
        assert result[0]["feature"] == "F0005"
        assert len(result[0]["summary"]) == 2

    def test_session_with_no_bullet_points(self, tmpdir):
        content = """=== Session: 2024-01-01T10:00:00 ===
Agent: init
"""
        self._write_progress(tmpdir, content)
        result = parse_progress_log(self._dir(tmpdir))
        assert len(result) == 1
        assert result[0]["summary"] == []

    def test_malformed_session_header_ignored(self, tmpdir):
        content = """=== Session: not-valid
Agent: init
- did something

Some random text here

=== Session: 2024-01-01T12:00:00 ===
Agent: execute
- another thing
"""
        self._write_progress(tmpdir, content)
        result = parse_progress_log(self._dir(tmpdir))
        # Both sessions should be captured regardless of timestamp format
        assert len(result) == 2


class TestGetFeatureCategories:
    def test_empty_features(self):
        result = get_feature_categories([])
        assert result == {}

    def test_single_category(self, tmpdir):
        features = [
            {"id": "F0001", "category": "setup", "passes": False},
            {"id": "F0002", "category": "setup", "passes": True},
        ]
        result = get_feature_categories(features)
        assert result["setup"]["total"] == 2
        assert result["setup"]["passing"] == 1

    def test_multiple_categories(self, tmpdir):
        features = [
            {"id": "F0001", "category": "setup", "passes": True},
            {"id": "F0002", "category": "api", "passes": False},
            {"id": "F0003", "category": "api", "passes": False},
            {"id": "F0004", "category": "ui", "passes": True},
        ]
        result = get_feature_categories(features)
        assert len(result) == 3
        assert result["setup"]["total"] == 1
        assert result["setup"]["passing"] == 1
        assert result["api"]["total"] == 2
        assert result["api"]["passing"] == 0
        assert result["ui"]["passing"] == 1

    def test_missing_category_defaults_to_uncategorized(self, tmpdir):
        features = [
            {"id": "F0001", "passes": False},
        ]
        result = get_feature_categories(features)
        assert result["uncategorized"]["total"] == 1


class TestEstimateRemaining:
    def test_empty_sessions_returns_none(self):
        result = estimate_remaining([], 5)
        assert result is None

    def test_less_than_two_sessions_returns_none(self):
        sessions = [{"timestamp": "2024-01-01T10:00:00"}]
        result = estimate_remaining(sessions, 5)
        assert result is None

    def test_zero_pending_returns_none(self):
        sessions = [
            {"timestamp": "2024-01-01T10:00:00"},
            {"timestamp": "2024-01-01T10:05:00"},
        ]
        result = estimate_remaining(sessions, 0)
        assert result is None

    def test_estimates_minutes(self):
        sessions = [
            {"timestamp": "2024-01-01T10:00:00"},
            {"timestamp": "2024-01-01T10:10:00"},  # 10 min elapsed, 1 interval = 10 min avg
        ]
        result = estimate_remaining(sessions, 3)  # 3 pending * 10 min = 30 min
        assert "min" in result

    def test_three_sessions_exact_value(self):
        """With 3 sessions over 20 min, avg interval = 10 min (2 gaps)."""
        sessions = [
            {"timestamp": "2024-01-01T10:00:00"},
            {"timestamp": "2024-01-01T10:10:00"},
            {"timestamp": "2024-01-01T10:20:00"},
        ]
        result = estimate_remaining(sessions, 5)  # 5 pending * 10 min = 50 min
        assert result == "50min"

    def test_estimates_hours(self):
        sessions = [
            {"timestamp": "2024-01-01T10:00:00"},
            {"timestamp": "2024-01-01T12:00:00"},  # 2 hrs elapsed, 1 interval = 2 hr avg
        ]
        result = estimate_remaining(sessions, 5)  # 5 * 2hr = 10hr
        assert "h" in result

    def test_estimates_less_than_minute(self):
        sessions = [
            {"timestamp": "2024-01-01T10:00:00"},
            {"timestamp": "2024-01-01T10:00:10"},  # 10 sec, 1 interval = 10 sec avg
        ]
        result = estimate_remaining(sessions, 1)  # 1 * 10 sec = 10 sec
        assert result == "< 1min"

    def test_invalid_timestamp_is_handled(self):
        sessions = [
            {"timestamp": "not-a-timestamp"},
            {"timestamp": "2024-01-01T10:00:00"},
        ]
        result = estimate_remaining(sessions, 5)
        assert result is None
