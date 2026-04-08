from __future__ import annotations

from httpx import ASGITransport, AsyncClient
import pytest

from forge.agent import stream as agent_stream
from forge.agent.state import LoopState, LoopStatus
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


@pytest.mark.asyncio
async def test_agent_status_returns_404_for_unknown_session() -> None:
    app = create_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/agent/status/missing-session")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_chat_endpoint_streams_sse_and_persists_error_state(monkeypatch) -> None:
    class FakeAgentLoop:
        def __init__(self, config, registry) -> None:
            return None

        async def run(self, state, on_token, on_tool_call, on_tool_result):
            state.status = LoopStatus.ERROR
            state.error = "synthetic failure"
            return state

    agent_stream._sessions.clear()
    monkeypatch.setattr("forge.agent.stream.AgentLoop", FakeAgentLoop)
    app = create_app()
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/chat",
            json={"session_id": "session-stream", "messages": [{"role": "user", "content": "hi"}]},
        )
        status = await client.get("/agent/status/session-stream")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: error\ndata: {"message": "synthetic failure"}' in response.text
    assert 'event: done\ndata: {"session_id":"session-stream"' in response.text
    assert status.status_code == 200
    assert status.json()["error"] == "synthetic failure"
