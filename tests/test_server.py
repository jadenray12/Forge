from __future__ import annotations

from httpx import ASGITransport, AsyncClient
import pytest

from forge.core.config import get_config
from forge.core.server import create_app


@pytest.mark.asyncio
async def test_health_endpoint_returns_expected_payload() -> None:
    app = create_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}


@pytest.mark.asyncio
async def test_config_endpoint_returns_expected_top_level_keys() -> None:
    app = create_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/config")

    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"server", "model", "agent", "permissions"}
    assert payload["server"]["port"] == get_config().server.port
