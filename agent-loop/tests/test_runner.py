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
