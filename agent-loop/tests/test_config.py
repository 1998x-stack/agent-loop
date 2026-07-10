import os
import tempfile
from pathlib import Path
import pytest
from agent_loop.config import (
    load_config,
    ConfigError,
    deep_merge,
    expand_env_vars,
    get_package_config_path,
)


class TestDeepMerge:
    def test_override_simple_key(self):
        base = {"a": 1, "b": 2}
        override = {"b": 99}
        result = deep_merge(base, override)
        assert result == {"a": 1, "b": 99}

    def test_merge_nested_dicts(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"y": 99}}
        result = deep_merge(base, override)
        assert result == {"a": {"x": 1, "y": 99}, "b": 3}

    def test_override_adds_new_key(self):
        base = {"a": 1}
        override = {"b": 2}
        result = deep_merge(base, override)
        assert result == {"a": 1, "b": 2}

    def test_override_empty_is_noop(self):
        base = {"a": 1}
        result = deep_merge(base, {})
        assert result == {"a": 1}


class TestExpandEnvVars:
    def test_expand_var(self, monkeypatch):
        monkeypatch.setenv("TEST_KEY", "secret123")
        result = expand_env_vars("${TEST_KEY}")
        assert result == "secret123"

    def test_expand_with_default_when_set(self, monkeypatch):
        monkeypatch.setenv("TEST_KEY", "actual")
        result = expand_env_vars("${TEST_KEY:-default}")
        assert result == "actual"

    def test_expand_default_when_unset(self, monkeypatch):
        monkeypatch.delenv("MISSING_KEY", raising=False)
        result = expand_env_vars("${MISSING_KEY:-fallback}")
        assert result == "fallback"

    def test_plain_string_unchanged(self):
        result = expand_env_vars("https://iagent.iauto.com/v1")
        assert result == "https://iagent.iauto.com/v1"

    def test_dict_recursive_expand(self, monkeypatch):
        monkeypatch.setenv("KEY", "val")
        data = {"url": "https://${KEY}.example.com", "nested": {"token": "${KEY}"}}
        result = expand_env_vars(data)
        assert result == {"url": "https://val.example.com", "nested": {"token": "val"}}


class TestLoadConfig:
    def test_loads_package_defaults(self):
        config = load_config(project_root=Path("/nonexistent"))
        assert config["opencode"]["model"] == "agent-loop/standard"
        assert config["dashboard"]["port"] == 8080
        assert config["loop"]["max_iterations"] == 100

    def test_project_override(self, tmp_path):
        project_config = tmp_path / ".agent-loop" / "config.yaml"
        project_config.parent.mkdir(parents=True)
        project_config.write_text("loop:\n  max_iterations: 50\n")

        config = load_config(project_root=tmp_path)
        assert config["loop"]["max_iterations"] == 50
        assert config["opencode"]["model"] == "agent-loop/standard"  # inherited

    def test_global_config_exists(self, tmp_path, monkeypatch):
        global_dir = tmp_path / "global"
        global_dir.mkdir(parents=True)
        global_config = global_dir / "config.yaml"
        global_config.write_text("loop:\n  max_iterations: 25\n")
        monkeypatch.setattr(
            "agent_loop.config.get_global_config_path",
            lambda: global_config,
        )

        config = load_config(project_root=Path("/nonexistent"))
        assert config["loop"]["max_iterations"] == 25

    def test_project_overrides_global(self, tmp_path, monkeypatch):
        # Global: max_iterations=25
        global_dir = tmp_path / "global"
        global_dir.mkdir(parents=True)
        global_config = global_dir / "config.yaml"
        global_config.write_text("loop:\n  max_iterations: 25\n")
        monkeypatch.setattr(
            "agent_loop.config.get_global_config_path",
            lambda: global_config,
        )

        # Project: max_iterations=10
        project_root = tmp_path / "project"
        project_root.mkdir()
        project_config = project_root / ".agent-loop" / "config.yaml"
        project_config.parent.mkdir()
        project_config.write_text("loop:\n  max_iterations: 10\n")

        config = load_config(project_root=project_root)
        assert config["loop"]["max_iterations"] == 10
