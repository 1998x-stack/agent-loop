"""Integration tests for dashboard API against the todo-cli example project."""

import json
from pathlib import Path

import pytest
from dashboard.api import create_app

EXAMPLES_DIR = (
    Path(__file__).resolve().parent.parent.parent / "examples" / "todo-cli"
)


@pytest.mark.skipif(
    not EXAMPLES_DIR.is_dir(),
    reason=f"examples/todo-cli not found at {EXAMPLES_DIR}",
)
class TestDashboardIntegration:
    """Dashboard API integration tests using the todo-cli example project."""

    def test_api_state_returns_project_and_features(self):
        """GET /api/state returns project name and feature counts."""
        app = create_app(EXAMPLES_DIR)
        client = app.test_client()

        resp = client.get("/api/state")
        data = resp.get_json()

        assert resp.status_code == 200
        assert "project" in data, f"Missing 'project' key in response: {data}"
        assert data["project"] == "Todo CLI", (
            f"Expected project='Todo CLI', got '{data.get('project')}'"
        )
        assert "features" in data, f"Missing 'features' key in response: {data}"
        assert "total" in data["features"], (
            f"Missing 'features.total' in response: {data['features']}"
        )
        assert data["features"]["total"] == 10, (
            f"Expected 10 features, got {data['features']['total']}"
        )
        assert data["features"]["passing"] == 10, (
            f"Expected 10 passing, got {data['features']['passing']}"
        )
