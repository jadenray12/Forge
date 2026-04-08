from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import tomllib
from typing import Any

from pydantic import BaseModel, ConfigDict
from pydantic_settings import BaseSettings, SettingsConfigDict

from forge.core.platform import get_config_path


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765
    log_level: str = "info"


class ModelConfig(BaseModel):
    base_url: str = "http://localhost:11434/v1"
    model: str = "qwen3.5:0.8b"
    max_tokens: int = 4096


class AgentConfig(BaseModel):
    max_iterations: int = 20


class PermissionsConfig(BaseModel):
    web_access: bool = False
    shell_access: bool = False


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FORGE_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    server: ServerConfig = ServerConfig()
    model: ModelConfig = ModelConfig()
    agent: AgentConfig = AgentConfig()
    permissions: PermissionsConfig = PermissionsConfig()


def _load_toml_config(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or get_config_path()
    if not path.is_file():
        return {}

    with path.open("rb") as handle:
        data = tomllib.load(handle)

    if not isinstance(data, dict):
        raise ValueError(f"Config file {path} did not parse into a table")

    return data


@lru_cache(maxsize=1)
def get_config() -> Config:
    data = _load_toml_config()
    return Config.model_validate(data)
