from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from forge.core.config import Config
from forge.core.logger import get_logger

logger = get_logger("forge.agent.client")


class ModelError(Exception):
    """Raised for all Ollama communication failures after retries are exhausted."""
    pass


class OllamaClient:
    def __init__(self, config: Config) -> None:
        self.base_url = config.model.base_url.rstrip("/")
        self.model = config.model.model
        self.max_tokens = config.model.max_tokens
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0))

    async def chat(self,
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
        if tools:
            payload["tools"] = tools

        retryable = (
            httpx.ConnectError,
            httpx.TimeoutException,
            httpx.RemoteProtocolError,
        )
        backoff = [1, 2, 4]

        for attempt, wait in enumerate(backoff, start=1):
            try:
                if stream:
                    async with self._client.stream("POST", url, json=payload) as response:
                        if response.status_code != 200:
                            body = await response.aread()
                            raise ModelError(
                                f"Ollama returned {response.status_code}: "
                                f"{body.decode()[:200]}"
                            )
                        async for line in response.aiter_lines():
                            if not line or line == "data: [DONE]":
                                continue
                            if line.startswith("data: "):
                                yield line[len("data: "):]
                    return  # success — exit retry loop

                else:
                    response = await self._client.post(url, json=payload)
                    if response.status_code != 200:
                        raise ModelError(
                            f"Ollama returned {response.status_code}: "
                            f"{response.text[:200]}"
                        )
                    yield response.text
                    return  # success

            except retryable as exc:
                logger.warning(
                    f"Ollama unreachable (attempt {attempt}/3): {exc}. "
                    f"Retrying in {wait}s..."
                )
                if attempt == 3:
                    raise ModelError(
                        f"Ollama is unreachable at {self.base_url}. "
                        f"Is Ollama running? (tried 3 times)"
                    ) from exc
                await asyncio.sleep(wait)

    async def list_models(self) -> list[str]:
        """
        GET /api/tags — Ollama-specific endpoint, not OpenAI-compat.
        Returns model names or empty list on any error.
        """
        try:
            url = f"{self.base_url.replace('/v1', '')}/api/tags"
            response = await self._client.get(url, timeout=5.0)
            response.raise_for_status()
            data = response.json()
            return [m["name"] for m in data.get("models", [])]
        except Exception as exc:
            logger.warning(f"Could not list Ollama models: {exc}")
            return []

    async def close(self) -> None:
        """Call this on server shutdown to close the httpx client cleanly."""
        await self._client.aclose()