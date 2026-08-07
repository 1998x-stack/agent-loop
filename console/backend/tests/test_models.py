"""Tests for Pydantic models."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from pydantic import ValidationError
from app.models import (
    TaskCreateRequest,
    TaskResponse,
    TaskListResponse,
    TaskDetailResponse,
    FeatureItem,
    DashboardState,
    SSEEvent,
)


class TestTaskCreateRequest:
    def test_valid_name_accepts_alphanumeric(self):
        req = TaskCreateRequest(name="my-app_v1.0")
        assert req.name == "my-app_v1.0"

    def test_valid_name_min_length(self):
        req = TaskCreateRequest(name="a")
        assert req.name == "a"

    def test_valid_name_max_length(self):
        req = TaskCreateRequest(name="a" * 128)
        assert len(req.name) == 128

    def test_empty_name_rejected(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(name="")

    def test_name_too_long_rejected(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(name="a" * 129)

    def test_name_with_spaces_rejected(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(name="my app")

    def test_name_with_special_chars_rejected(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(name="myapp!@#")

    def test_name_with_slash_rejected(self):
        with pytest.raises(ValidationError):
            TaskCreateRequest(name="my/app")


class TestTaskResponse:
    def test_construct_from_dict(self):
        resp = TaskResponse(
            id="test-123",
            name="myapp",
            status="chatting",
            created_at="2024-01-01T00:00:00Z",
            task_dir="/tasks/test-123",
        )
        assert resp.id == "test-123"
        assert resp.name == "myapp"
        assert resp.status == "chatting"


class TestTaskListResponse:
    def test_empty_list(self):
        resp = TaskListResponse(tasks=[])
        assert resp.tasks == []

    def test_with_tasks(self):
        t = TaskResponse(
            id="t1", name="a", status="chatting",
            created_at="2024-01-01T00:00:00Z", task_dir="/tmp/a",
        )
        resp = TaskListResponse(tasks=[t])
        assert len(resp.tasks) == 1


class TestTaskDetailResponse:
    def test_with_all_fields(self):
        resp = TaskDetailResponse(
            id="t1",
            name="a",
            status="execute",
            created_at="2024-01-01T00:00:00Z",
            task_dir="/tmp/a",
            files=["prompts/init.md", "feature_list.json"],
            has_feature_list=True,
            has_progress=True,
            has_init_sh=False,
        )
        assert resp.has_feature_list is True
        assert resp.has_progress is True
        assert resp.has_init_sh is False
        assert len(resp.files) == 2


class TestFeatureItem:
    def test_all_fields(self):
        f = FeatureItem(
            id="F0001",
            category="setup",
            priority=1,
            description="Initialize project",
            steps=["step 1", "step 2"],
            passes=False,
        )
        assert f.id == "F0001"
        assert f.passes is False
        assert len(f.steps) == 2


class TestSSEEvent:
    def test_status_event(self):
        ev = SSEEvent(
            event="status",
            task_id="t1",
            data={"status": "execute"},
        )
        assert ev.event == "status"
        assert ev.data["status"] == "execute"

    def test_log_event(self):
        ev = SSEEvent(
            event="log",
            task_id="t1",
            data={"line": "hello world"},
        )
        assert ev.event == "log"
