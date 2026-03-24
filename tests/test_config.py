from __future__ import annotations

from pathlib import Path

from forge.core.config import Config, _load_toml_config, get_config
from tests.helpers import make_test_dir, remove_test_dir


def test_config_uses_defaults_when_toml_is_absent(monkeypatch) -> None:
    root = make_test_dir()
    try:
        missing_path = root / ".forge" / "config.toml"
        monkeypatch.setattr("forge.core.config.get_config_path", lambda: missing_path)
        get_config.cache_clear()

        config = get_config()

        assert config.server.host == "127.0.0.1"
        assert config.server.port == 8765
        assert config.server.log_level == "info"
        assert config.model.base_url == "http://localhost:11434/v1"
        assert config.model.model == "llama3"
        assert config.model.max_tokens == 4096
        assert config.agent.max_iterations == 20
        assert config.permissions.web_access is False
        assert config.permissions.shell_access is False
    finally:
        get_config.cache_clear()
        remove_test_dir(root)


def test_config_loads_values_from_toml_file() -> None:
    root = make_test_dir()
    try:
        config_path = root / "config.toml"
        config_path.write_text(
            "\n".join(
                [
                    "[server]",
                    'host = "0.0.0.0"',
                    "port = 9000",
                    'log_level = "debug"',
                    "",
                    "[model]",
                    'base_url = "http://localhost:9999/v1"',
                    'model = "codellama"',
                    "max_tokens = 2048",
                    "",
                    "[agent]",
                    "max_iterations = 8",
                    "",
                    "[permissions]",
                    "web_access = true",
                    "shell_access = true",
                ]
            ),
            encoding="utf-8",
        )

        data = _load_toml_config(config_path)
        config = Config.model_validate(data)

        assert config.server.host == "0.0.0.0"
        assert config.server.port == 9000
        assert config.server.log_level == "debug"
        assert config.model.base_url == "http://localhost:9999/v1"
        assert config.model.model == "codellama"
        assert config.model.max_tokens == 2048
        assert config.agent.max_iterations == 8
        assert config.permissions.web_access is True
        assert config.permissions.shell_access is True
    finally:
        remove_test_dir(root)


def test_nested_model_access_works(monkeypatch) -> None:
    root = make_test_dir()
    try:
        config_path = root / "config.toml"
        config_path.write_text("[server]\nport = 8765\n", encoding="utf-8")
        monkeypatch.setattr("forge.core.config.get_config_path", lambda: config_path)
        get_config.cache_clear()

        config = get_config()

        assert config.server.port == 8765
    finally:
        get_config.cache_clear()
        remove_test_dir(root)
