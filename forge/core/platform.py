from __future__ import annotations

from pathlib import Path


def get_project_root() -> Path:
    current = Path.cwd().resolve()

    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file() or (candidate / ".forge").exists():
            return candidate

    raise RuntimeError(
        f"Could not determine project root from {current}; no pyproject.toml or .forge directory found"
    )


def get_forge_dir() -> Path:
    forge_dir = get_project_root() / ".forge"
    forge_dir.mkdir(parents=True, exist_ok=True)
    return forge_dir


def get_log_dir() -> Path:
    log_dir = get_forge_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def get_pid_file() -> Path:
    return get_forge_dir() / "forge.pid"


def get_config_path() -> Path:
    return get_forge_dir() / "config.toml"
