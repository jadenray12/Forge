from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from forge.agent.client import ModelError, OllamaClient
from forge.agent.registry import ToolRegistry
from forge.agent.state import LoopState, LoopStatus, Message, ToolCall, ToolResult
from forge.core.config import Config
from forge.core.logger import get_logger


class AgentLoop:
    def __init__(self, config: Config, registry: ToolRegistry) -> None:
        self.client = OllamaClient(config)
        self.registry = registry
        self.logger = get_logger("forge.agent.loop")
        self._callback_timeout = 5.0
        self._dispatch_timeout = 30.0
    async def run(
        self,
        state: LoopState,
        on_token: Callable[[str], Awaitable[None]],
        on_tool_call: Callable[[ToolCall], Awaitable[None]],
        on_tool_result: Callable[[ToolResult], Awaitable[None]],
    ) -> LoopState:
        try:
            while True:
                if state.iteration >= state.max_iterations:
                    state.status = LoopStatus.COMPLETE
                    state.messages.append(
                        Message(
                            role="assistant",
                            content="Maximum iteration limit reached. Ending the session.",
                        )
                    )
                    self._touch(state)
                    return state

                state.iteration += 1
                state.status = LoopStatus.THINKING
                self._touch(state)
                self.logger.info(
                    "Agent loop iteration",
                    extra={
                        "iteration": state.iteration,
                        "status": state.status.value,
                        "tokens": state.total_tokens,
                    },
                )

                assistant_text, tool_calls = await self._run_model_step(state, on_token)

                if assistant_text or not tool_calls:
                    state.messages.append(
                        Message(role="assistant", content=assistant_text)
                    )

                if not tool_calls:
                    state.status = LoopStatus.COMPLETE
                    self._touch(state)
                    return state

                for tool_call in tool_calls:
                    state.status = LoopStatus.CALLING_TOOL
                    self._touch(state)
                    state.messages.append(
                        Message(role="assistant", content="", tool_call=tool_call)
                    )
                    await asyncio.wait_for(on_tool_call(tool_call), timeout=self._callback_timeout)

                    state.status = LoopStatus.WAITING_RESULT
                    self._touch(state)
                    tool_result = await self._dispatch_with_retry(tool_call)
                    await asyncio.wait_for(
                        on_tool_result(tool_result), timeout=self._callback_timeout
                    )
                    state.messages.append(
                        Message(
                            role="tool",
                            content=json.dumps(tool_result.output)
                            if tool_result.output is not None
                            else (tool_result.error or ""),
                            tool_result=tool_result,
                        )
                    )
                    self.logger.info(
                        "Tool handled",
                        extra={
                            "iteration": state.iteration,
                            "status": state.status.value,
                            "tool": tool_call.tool_name,
                            "success": tool_result.success,
                        },
                    )

                    if self._detect_repetition(state):
                        state.status = LoopStatus.ERROR
                        state.error = "Repetition detected: same tool call executed 3 times in a row."
                        self._touch(state)
                        return state
        except ModelError as exc:
            state.status = LoopStatus.ERROR
            state.error = str(exc)
            self._touch(state)
            return state
        except Exception as exc:
            state.status = LoopStatus.ERROR
            state.error = str(exc)
            self._touch(state)
            return state

    def _detect_repetition(self, state: LoopState) -> bool:
        tool_calls = [message.tool_call for message in state.messages if message.tool_call]
        if len(tool_calls) < 3:
            return False
        last_three = tool_calls[-3:]
        first = last_three[0]
        return all(
            tool_call.tool_name == first.tool_name and tool_call.arguments == first.arguments
            for tool_call in last_three[1:]
        )

    async def _dispatch_with_retry(
        self,
        tool_call: ToolCall,
        max_retries: int = 3,
    ) -> ToolResult:
        last_result: ToolResult | None = None
        for attempt in range(max_retries + 1):
            last_result = await asyncio.wait_for(
                self.registry.dispatch(tool_call),
                timeout=self._dispatch_timeout,
            )
            last_result.retry_count = attempt
            if last_result.success:
                return last_result
            if attempt < max_retries:
                await asyncio.sleep(2**attempt)
        assert last_result is not None
        return last_result

    async def _run_model_step(
        self,
        state: LoopState,
        on_token: Callable[[str], Awaitable[None]],
    ) -> tuple[str, list[ToolCall]]:
        text_parts: list[str] = []
        raw_tool_calls: dict[int, dict[str, Any]] = {}
        messages = self._build_messages(state)
        tools = self.registry.to_openai_schema()

        async for line in self.client.chat(messages=messages, tools=tools, stream=True):
            if line.strip() == "data: [DONE]":
                continue
            payload_text = line[6:] if line.startswith("data: ") else line
            payload = json.loads(payload_text)
            choice = payload.get("choices", [{}])[0]
            delta = choice.get("delta", {})
            content = delta.get("content")
            if content:
                text_parts.append(content)
                state.total_tokens += max(len(content.split()), 1)
                state.status = LoopStatus.RESPONDING
                self._touch(state)
                await asyncio.wait_for(on_token(content), timeout=self._callback_timeout)
            for item in delta.get("tool_calls", []):
                index = item.get("index", 0)
                entry = raw_tool_calls.setdefault(
                    index,
                    {
                        "id": item.get("id") or str(uuid4()),
                        "name": "",
                        "arguments": "",
                    },
                )
                function = item.get("function", {})
                if function.get("name"):
                    entry["name"] = function["name"]
                if function.get("arguments"):
                    entry["arguments"] += function["arguments"]

        tool_calls: list[ToolCall] = []
        for raw in raw_tool_calls.values():
            arguments = json.loads(raw["arguments"] or "{}")
            tool_calls.append(
                ToolCall(
                    id=raw["id"],
                    tool_name=raw["name"],
                    arguments=arguments,
                    timestamp=datetime.now(timezone.utc),
                )
            )
        return "".join(text_parts), tool_calls

    @staticmethod
    def _build_messages(state: LoopState) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for message in state.messages:
            if message.role == "assistant" and message.tool_call:
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.content or "",
                        "tool_calls": [
                            {
                                "id": message.tool_call.id,
                                "type": "function",
                                "function": {
                                    "name": message.tool_call.tool_name,
                                    "arguments": json.dumps(message.tool_call.arguments),
                                },
                            }
                        ],
                    }
                )
                continue
            if message.role == "tool" and message.tool_result:
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.tool_result.tool_call_id,
                        "content": message.content,
                    }
                )
                continue
            messages.append({"role": message.role, "content": message.content})
        return messages

    @staticmethod
    def _touch(state: LoopState) -> None:
        state.updated_at = datetime.now(timezone.utc)
