"""Integration tests for agent-loop CLI (runner)."""

import subprocess
import sys
from pathlib import Path

import pytest

EXAMPLES_DIR = (
    Path(__file__).resolve().parent.parent.parent / "examples" / "todo-cli"
)


@pytest.mark.skipif(
    not EXAMPLES_DIR.is_dir(),
    reason=f"examples/todo-cli not found at {EXAMPLES_DIR}",
)
class TestRunnerIntegration:
    """Run agent-loop CLI commands against the todo-cli example project."""

    def test_status_shows_project_name_and_passing_count(self):
        """Running 'agent-loop status' against todo-cli shows project info."""
        result = subprocess.run(
            [sys.executable, "-m", "agent_loop.cli", "status"],
            cwd=EXAMPLES_DIR,
            capture_output=True,
            text=True,
            timeout=30,
        )

        assert result.returncode == 0, (
            f"status exited with {result.returncode}.\n"
            f"stdout: {result.stdout}\n"
            f"stderr: {result.stderr}"
        )
        assert "Todo CLI" in result.stdout, (
            f"Expected 'Todo CLI' in output.\nGot:\n{result.stdout}"
        )
        assert "10 passing" in result.stdout, (
            f"Expected '10 passing' in output.\nGot:\n{result.stdout}"
        )

    def test_status_on_empty_dir_shows_no_project(self, tmp_path):
        """Running 'agent-loop status' in an empty dir shows guidance."""
        result = subprocess.run(
            [sys.executable, "-m", "agent_loop.cli", "status"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0
        assert "No project found" in result.stdout
