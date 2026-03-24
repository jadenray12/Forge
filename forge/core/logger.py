from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler

from forge.core.platform import get_log_dir


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "module": record.module,
            "message": record.getMessage(),
        }
        return json.dumps(payload, ensure_ascii=True)


def _resolve_log_level() -> int:
    try:
        from forge.core.config import get_config

        configured_level = get_config().server.log_level.upper()
    except (RuntimeError, ValueError, OSError):
        configured_level = "INFO"

    return getattr(logging, configured_level, logging.INFO)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(_resolve_log_level())
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = JSONFormatter()

    file_handler = RotatingFileHandler(
        get_log_dir() / "forge.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
