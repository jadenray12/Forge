from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from forge import __version__
from forge.agent.stream import router as agent_router
from forge.core.config import get_config
from forge.core.logger import get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = get_config()
    logger = get_logger("forge.server")
    app.state.config = config
    app.state.logger = logger
    logger.info(
        "Server starting",
        extra={
            "host": config.server.host,
            "port": config.server.port,
            "version": __version__,
        },
    )
    try:
        yield
    finally:
        logger.info("Server shutdown complete")


def create_app() -> FastAPI:
    app = FastAPI(title="FORGE", version=__version__, lifespan=lifespan)
    app.include_router(agent_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/config")
    async def config() -> dict[str, object]:
        return get_config().model_dump()

    return app
