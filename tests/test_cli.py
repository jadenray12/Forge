from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from forge.cli import cli
from tests.helpers import make_test_dir, remove_test_dir


def test_start_help_exits_zero() -> None:
    runner = CliRunner()

    result = runner.invoke(cli, ["start", "--help"])

    assert result.exit_code == 0


def test_stop_without_pid_file_prints_message_and_exits_zero(monkeypatch) -> None:
    root = make_test_dir()
    try:
        pid_file = root / ".forge" / "forge.pid"
        monkeypatch.setattr("forge.cli.get_pid_file", lambda: pid_file)

        runner = CliRunner()
        result = runner.invoke(cli, ["stop"])

        assert result.exit_code == 0
        assert "Server is not running" in result.output
    finally:
        remove_test_dir(root)
