from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys

import click
import uvicorn

from forge.core.config import get_config
from forge.core.platform import get_pid_file, get_project_root
from forge.core.server import create_app


def _write_pid_file(pid_file: Path) -> None:
    pid_file.write_text(str(_current_pid()), encoding="utf-8")


def _current_pid() -> int:
    return os.getpid()


@click.group()
def cli() -> None:
    """FORGE command line interface."""


@cli.command()
def start() -> None:
    """Start the FORGE server."""
    try:
        get_project_root()
    except RuntimeError as exc:
        click.echo(f"Error: {exc}", err=True)
        raise SystemExit(1) from exc

    config = get_config()
    pid_file = get_pid_file()
    _write_pid_file(pid_file)
    click.echo(f"FORGE server started at http://{config.server.host}:{config.server.port}")

    try:
        uvicorn.run(
            create_app(),
            host=config.server.host,
            port=config.server.port,
            log_level=config.server.log_level.lower(),
        )
    finally:
        pid_file.unlink(missing_ok=True)


@cli.command()
def stop() -> None:
    """Stop the FORGE server."""
    pid_file = get_pid_file()
    if not pid_file.is_file():
        click.echo("Server is not running")
        raise SystemExit(0)

    pid_text = pid_file.read_text(encoding="utf-8").strip()
    try:
        pid = int(pid_text)
    except ValueError as exc:
        pid_file.unlink(missing_ok=True)
        raise click.ClickException(f"Invalid PID file contents: {pid_text!r}") from exc

    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                check=True,
                capture_output=True,
                text=True,
            )
        else:
            os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except subprocess.CalledProcessError as exc:
        raise click.ClickException(exc.stderr.strip() or str(exc)) from exc
    finally:
        pid_file.unlink(missing_ok=True)

    click.echo("FORGE server stopped")
