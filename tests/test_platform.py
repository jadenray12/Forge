from __future__ import annotations

from pathlib import Path

import pytest

from forge.core.platform import (
    get_config_path,
    get_forge_dir,
    get_log_dir,
    get_pid_file,
    get_project_root,
)
from tests.helpers import make_test_dir, remove_test_dir


def test_get_project_root_finds_marker_from_subdirectory(monkeypatch) -> None:
    root = make_test_dir() / "repo"
    try:
        nested = root / "src" / "feature"
        nested.mkdir(parents=True)
        (root / "pyproject.toml").write_text("[project]\nname='forge'\n", encoding="utf-8")
        monkeypatch.chdir(nested)

        assert get_project_root() == root
    finally:
        remove_test_dir(root.parent)


def test_get_project_root_raises_without_marker(monkeypatch) -> None:
    root = make_test_dir()
    try:
        orphan = root / "orphan" / "deep"
        orphan.mkdir(parents=True)
        monkeypatch.chdir(orphan)
        original_is_file = Path.is_file
        original_exists = Path.exists

        def fake_is_file(self: Path) -> bool:
            if self.name == "pyproject.toml":
                return False
            return original_is_file(self)

        def fake_exists(self: Path) -> bool:
            if self.name == ".forge":
                return False
            return original_exists(self)

        monkeypatch.setattr(Path, "is_file", fake_is_file)
        monkeypatch.setattr(Path, "exists", fake_exists)

        with pytest.raises(RuntimeError):
            get_project_root()
    finally:
        remove_test_dir(root)


def test_get_forge_dir_creates_directory_and_returns_paths(monkeypatch) -> None:
    root = make_test_dir() / "repo"
    try:
        root.mkdir()
        (root / "pyproject.toml").write_text("[project]\nname='forge'\n", encoding="utf-8")
        monkeypatch.chdir(root)

        forge_dir = get_forge_dir()
        log_dir = get_log_dir()
        pid_file = get_pid_file()
        config_path = get_config_path()

        assert forge_dir.is_dir()
        assert log_dir.is_dir()
        assert isinstance(forge_dir, Path)
        assert isinstance(log_dir, Path)
        assert isinstance(pid_file, Path)
        assert isinstance(config_path, Path)
    finally:
        remove_test_dir(root.parent)
