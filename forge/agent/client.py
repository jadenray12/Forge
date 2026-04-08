from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from forge.core.config import Config


class ModelError(Exception):
    """Raised for all Ollama communication failures."""


class OllamaClient:
    def __init__(self, config: Config) -> None:
        self.base_url = config.model.base_url.rstrip("/")
        self.model = config.model.model
        self.max_tokens = config.model.max_tokens
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0))

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        stream: bool = True,
    ) -> AsyncGenerator[str, None]:
        url = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "max_tokens": self.max_tokens,
        }
        if tools is not None:
            payload["tools"] = tools

        backoff = [1, 2, 4]
        retryable = (httpx.ConnectError, httpx.TimeoutException)

        for attempt in range(len(backoff) + 1):
            try:
                if stream:
                    async for line in self._stream_chat(url, payload):
                        yield line
                    return

                response = await self._client.post(url, json=payload)
                if response.status_code != 200:
                    raise ModelError(
                        f"Ollama returned {response.status_code}: {response.text[:200]}"
                    )
                try:
                    data = response.json()
                except json.JSONDecodeError as exc:
                    raise ModelError(
                        f"Invalid JSON from Ollama: {response.text[:200]}"
                    ) from exc
                yield json.dumps(data)
                return
            except retryable as exc:
                if attempt >= len(backoff):
                    raise ModelError(
                        f"Ollama is unreachable at {self.base_url}. Is Ollama running?"
                    ) from exc
                await asyncio.sleep(backoff[attempt])

    async def _stream_chat(
        self, url: str, payload: dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        async with self._client.stream("POST", url, json=payload) as response:
            if response.status_code != 200:
                body = await response.aread()
                raise ModelError(
                    f"Ollama returned {response.status_code}: {body.decode('utf-8', errors='replace')[:200]}"
                )

            async for line in response.aiter_lines():
                if not line:
                    continue
                if line.strip() == "data: [DONE]":
                    yield line
                    continue
                payload_text = line[6:] if line.startswith("data: ") else line
                try:
                    json.loads(payload_text)
                except json.JSONDecodeError as exc:
                    raise ModelError(
                        f"Invalid JSON from Ollama stream: {payload_text[:200]}"
                    ) from exc
                yield line

    async def list_models(self) -> list[str]:
        url = self.base_url.removesuffix("/v1") + "/api/tags"
        response = await self._client.get(url)
        if response.status_code != 200:
            raise ModelError(
                f"Ollama returned {response.status_code}: {response.text[:200]}"
            )
        try:
            data = response.json()
        except json.JSONDecodeError as exc:
            raise ModelError(f"Invalid JSON from Ollama: {response.text[:200]}") from exc
        return [model["name"] for model in data.get("models", []) if "name" in model]

    async def aclose(self) -> None:
        await self._client.aclose()
