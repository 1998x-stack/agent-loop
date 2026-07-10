"""Double-layer YAML config loader for agent-loop.

Priority: project > global > package defaults. Deep merge at each layer.
"""

import os
import re
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when required config values are missing."""


def get_package_config_path() -> Path:
    """Path to the bundled package-level config.yaml."""
    return Path(__file__).resolve().parent / "config.yaml"


def get_global_config_path() -> Path:
    """Path to the global user config."""
    return Path.home() / ".config" / "agent-loop" / "config.yaml"


def get_project_config_path(project_root: Path) -> Path:
    """Path to the project-level override config."""
    return project_root / ".agent-loop" / "config.yaml"


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base. Returns new dict."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def expand_env_vars(value: Any) -> Any:
    """Recursively expand ${VAR_NAME} and ${VAR_NAME:-default} in strings."""
    if isinstance(value, str):
        def _replace(match):
            var_name = match.group(1)
            default = match.group(2)
            env_val = os.environ.get(var_name)
            if env_val is not None:
                return env_val
            if default is not None:
                return default
            return match.group(0)  # Keep as-is if no default and not set

        return re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", _replace, value)
    elif isinstance(value, dict):
        return {k: expand_env_vars(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [expand_env_vars(item) for item in value]
    return value


def _load_yaml(path: Path) -> dict:
    """Load a YAML file, returning empty dict if file doesn't exist."""
    if not path.exists():
        return {}
    try:
        with open(path) as f:
            data = yaml.safe_load(f)
            return data if data is not None else {}
    except yaml.YAMLError as e:
        raise ConfigError(f"Invalid YAML in {path}: {e}")


def load_config(project_root: Path) -> dict:
    """Load merged configuration from all three layers, expanding env vars.

    Priority: project > global > package defaults.

    Returns a dict with keys: opencode, api, dashboard, loop.
    Raises ConfigError on missing required values.
    """
    # Layer 1 (lowest): package defaults
    package_path = get_package_config_path()
    if not package_path.exists():
        raise ConfigError(
            f"Package default config not found at {package_path}. "
            "Reinstall agent-loop or run 'agent-loop config init'."
        )
    config = _load_yaml(package_path)

    # Layer 2: global user config
    global_path = get_global_config_path()
    if global_path.exists():
        config = deep_merge(config, _load_yaml(global_path))

    # Layer 3 (highest): project override
    project_path = get_project_config_path(project_root)
    if project_path.exists():
        config = deep_merge(config, _load_yaml(project_path))

    # Expand environment variables everywhere
    config = expand_env_vars(config)

    return config
