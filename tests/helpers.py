from __future__ import annotations

from pathlib import Path
import shutil
import uuid


def make_test_dir() -> Path:
    base = Path.cwd() / "test-artifacts"
    base.mkdir(exist_ok=True)
    path = base / uuid.uuid4().hex
    path.mkdir()
    return path


def remove_test_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
