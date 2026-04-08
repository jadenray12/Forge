from __future__ import annotations

import asyncio

import httpx
import pytest

from forge.agent.client import ModelError, OllamaClient
from forge.core.config import Config


class FakeStreamResponse:
    def __init__(self, status_code: int = 200, lines: list[str] | None = None, body: bytes = b"") -> None:
        self.status_code = status_code
        self._lines = lines or []
        self._body = body

    async def __aenter__(self) -> "FakeStreamResponse":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    async def aiter_lines(self):
        for line in self._lines:
            yield line

    async def aread(self) -> bytes:
        return self._body


class FakeResponse:
    def __init__(self, status_code: int, text: str, json_payload=None) -> None:
        self.status_code = status_code
        self.text = text
        self._json_payload = json_payload

    def json(self):
        if self._json_payload is None:
            raise ValueError("No JSON payload")
        return self._json_payload


@pytest.mark.asyncio
async def test_chat_streams_successfully() -> None:
    client = OllamaClient(Config())

    class FakeHTTPClient:
        def stream(self, method: str, url: str, json: dict):
            return FakeStreamResponse(
                lines=[
                    'data: {"choices":[{"delta":{"content":"hello "}}]}',
                    'data: {"choices":[{"delta":{"content":"world"}}]}',
                    "data: [DONE]",
                ]
            )

    client._client = FakeHTTPClient()

    chunks = [chunk async for chunk in client.chat(messages=[{"role": "user", "content": "hi"}])]

    assert chunks[-1] == "data: [DONE]"
    assert "hello" in chunks[0]


@pytest.mark.asyncio
async def test_chat_retries_and_raises_model_error_on_connect_failure(monkeypatch) -> None:
    client = OllamaClient(Config())
    sleeps: list[int] = []

    async def fake_sleep(delay: int) -> None:
        sleeps.append(delay)

    class FakeHTTPClient:
        def stream(self, method: str, url: str, json: dict):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    client._client = FakeHTTPClient()

    with pytest.raises(ModelError, match="Ollama is unreachable"):
        [chunk async for chunk in client.chat(messages=[{"role": "user", "content": "hi"}])]

    assert sleeps == [1, 2, 4]


@pytest.mark.asyncio
async def test_chat_raises_model_error_on_non_200_response() -> None:
    client = OllamaClient(Config())

    class FakeHTTPClient:
        def stream(self, method: str, url: str, json: dict):
            return FakeStreamResponse(status_code=500, body=b"server error")

    client._client = FakeHTTPClient()

    with pytest.raises(ModelError, match="Ollama returned 500"):
        [chunk async for chunk in client.chat(messages=[{"role": "user", "content": "hi"}])]


@pytest.mark.asyncio
async def test_retry_backoff_timing(monkeypatch) -> None:
    client = OllamaClient(Config())
    sleeps: list[int] = []

    async def fake_sleep(delay: int) -> None:
        sleeps.append(delay)

    class FakeHTTPClient:
        def stream(self, method: str, url: str, json: dict):
            raise httpx.TimeoutException("slow")

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    client._client = FakeHTTPClient()

    with pytest.raises(ModelError):
        [chunk async for chunk in client.chat(messages=[{"role": "user", "content": "hi"}])]

    assert sleeps == [1, 2, 4]
