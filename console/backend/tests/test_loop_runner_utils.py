"""Tests for loop_runner utility functions (non-subprocess)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import asyncio
from pathlib import Path
from app.loop_runner import (
    is_running, cancel_auto_loop, detect_mode,
    acquire_run_lock, release_run_lock,
)


class TestDetectMode:
    """Tests for mode detection based on .claude-progress.txt presence."""

    def test_returns_init_when_no_progress_file(self, tmpdir):
        mode = asyncio.run(detect_mode(Path(tmpdir)))
        assert mode == "init"

    def test_returns_execute_when_progress_file_exists(self, tmpdir):
        task_dir = Path(str(tmpdir))
        (task_dir / ".claude-progress.txt").write_text("session data")
        mode = asyncio.run(detect_mode(task_dir))
        assert mode == "execute"

    def test_returns_init_when_only_feature_list_exists(self, tmpdir):
        task_dir = Path(str(tmpdir))
        (task_dir / "feature_list.json").write_text('{"features":[]}')
        mode = asyncio.run(detect_mode(task_dir))
        assert mode == "init"


class TestIsRunning:
    """Tests for subprocess tracking."""

    def test_returns_false_for_unknown_task(self):
        assert is_running("nonexistent-task-id") is False

    def test_returns_true_when_task_registered(self):
        from app.loop_runner import _running
        _running["test-task"] = "fake-process"
        try:
            assert is_running("test-task") is True
        finally:
            del _running["test-task"]

    def test_returns_true_for_placeholder(self):
        """is_running should return True even for None placeholder."""
        from app.loop_runner import _running
        _running["test-task"] = None
        try:
            assert is_running("test-task") is True
        finally:
            del _running["test-task"]

    def test_returns_false_after_task_removed(self):
        from app.loop_runner import _running
        _running["temp-task"] = "fake-process"
        del _running["temp-task"]
        assert is_running("temp-task") is False


class TestAcquireReleaseLock:
    """Tests for atomic execution lock."""

    def test_acquire_succeeds_when_free(self):
        assert acquire_run_lock("test-lock") is True
        release_run_lock("test-lock")

    def test_acquire_fails_when_held(self):
        acquire_run_lock("test-lock")
        try:
            assert acquire_run_lock("test-lock") is False
        finally:
            release_run_lock("test-lock")

    def test_acquire_sets_placeholder(self):
        from app.loop_runner import _running
        acquire_run_lock("test-lock")
        try:
            assert "test-lock" in _running
            assert _running["test-lock"] is None
        finally:
            release_run_lock("test-lock")

    def test_release_removes_placeholder(self):
        from app.loop_runner import _running
        acquire_run_lock("test-lock")
        release_run_lock("test-lock")
        assert "test-lock" not in _running

    def test_release_idempotent(self):
        """release_run_lock on non-existent key should not raise."""
        release_run_lock("nonexistent")

    def test_is_running_true_after_acquire(self):
        acquire_run_lock("test-lock")
        try:
            assert is_running("test-lock") is True
        finally:
            release_run_lock("test-lock")

    def test_is_running_false_after_release(self):
        acquire_run_lock("test-lock")
        release_run_lock("test-lock")
        assert is_running("test-lock") is False


class TestCancelAutoLoop:
    """Tests for auto-loop cancellation."""

    def test_returns_false_for_unknown_task(self):
        assert cancel_auto_loop("nonexistent") is False

    def test_signals_existing_loop(self):
        from app.loop_runner import _auto_loop_cancel
        ev = asyncio.Event()
        _auto_loop_cancel["test-task"] = ev
        try:
            assert cancel_auto_loop("test-task") is True
            assert ev.is_set()
        finally:
            del _auto_loop_cancel["test-task"]

    def test_cancel_twice_is_idempotent(self):
        from app.loop_runner import _auto_loop_cancel
        ev = asyncio.Event()
        _auto_loop_cancel["test-task"] = ev
        try:
            assert cancel_auto_loop("test-task") is True
            assert cancel_auto_loop("test-task") is True  # already set
        finally:
            del _auto_loop_cancel["test-task"]
