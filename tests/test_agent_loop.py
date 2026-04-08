from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from forge.agent.loop import AgentLoop
from forge.agent.registry import ToolRegistry
from forge.agent.state import LoopState, ToolCall, ToolDefinition, ToolParam
from forge.core.config import Config


def stream_chunk(*, content: str | None = None, tool_name: str | None = None, arguments: str = "") -> str:
    delta: dict[str, object] = {}
    if content is not None:
        delta["content"] = content
    if tool_name is not None:
        delta["tool_calls"] = [
            {
                "index": 0,
                "id": "tool-1",
                "function": {"name": tool_name, "arguments": arguments},
            }
        ]
    return f"data: {json.dumps({'choices': [{'delta': delta}]})}"


class FakeClient:
    def __init__(self, responses: list[list[str]]) -> None:
        self._responses = responses
        self.calls = 0

    async def chat(self, messages, tools=None, stream=True):
        response = self._responses[self.calls]
        self.calls += 1
        for chunk in response:
            yield chunk


@pytest.mark.asyncio
async def test_loop_exits_complete_without_tool_calls() -> None:
    loop = AgentLoop(Config(), ToolRegistry())
    loop.client = FakeClient([[stream_chunk(content="Done"), "data: [DONE]"]])
    tokens: list[str] = []

    state = await loop.run(
        state=LoopState(session_id="session-1"),
        on_token=lambda token: record(tokens, token),
        on_tool_call=noop_tool_call,
        on_tool_result=noop_tool_result,
    )

    assert state.status.value == "complete"
    assert tokens == ["Done"]


@pytest.mark.asyncio
async def test_loop_calls_tool_then_completes() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )
    loop = AgentLoop(Config(), registry)
    loop.client = FakeClient(
        [
            [
                stream_chunk(tool_name="echo", arguments='{"message":"hi"}'),
                "data: [DONE]",
            ],
            [stream_chunk(content="All done"), "data: [DONE]"],
        ]
    )
    tool_calls: list[ToolCall] = []
    tool_results: list[object] = []

    state = await loop.run(
        state=LoopState(session_id="session-2"),
        on_token=noop_token,
        on_tool_call=lambda call: record(tool_calls, call),
        on_tool_result=lambda result: record(tool_results, result),
    )

    assert state.status.value == "complete"
    assert len(tool_calls) == 1
    assert len(tool_results) == 1
    assert state.messages[-1].content == "All done"


@pytest.mark.asyncio
async def test_loop_detects_repetition_and_errors() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )
    repeated = [stream_chunk(tool_name="echo", arguments='{"message":"repeat"}'), "data: [DONE]"]
    loop = AgentLoop(Config(), registry)
    loop.client = FakeClient([repeated, repeated, repeated])

    state = await loop.run(
        state=LoopState(session_id="session-3"),
        on_token=noop_token,
        on_tool_call=noop_tool_call,
        on_tool_result=noop_tool_result,
    )

    assert state.status.value == "error"
    assert "Repetition detected" in (state.error or "")


@pytest.mark.asyncio
async def test_loop_stops_at_max_iterations() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )
    repeated = [stream_chunk(tool_name="echo", arguments='{"message":"loop"}'), "data: [DONE]"]
    loop = AgentLoop(Config(), registry)
    loop.client = FakeClient([repeated, repeated, repeated, repeated])

    state = await loop.run(
        state=LoopState(session_id="session-4", max_iterations=2),
        on_token=noop_token,
        on_tool_call=noop_tool_call,
        on_tool_result=noop_tool_result,
    )

    assert state.status.value == "complete"
    assert state.iteration == 2
    assert "Maximum iteration limit reached" in state.messages[-1].content


@pytest.mark.asyncio
async def test_loop_callbacks_fire() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )
    loop = AgentLoop(Config(), registry)
    loop.client = FakeClient(
        [
            [stream_chunk(content="Thinking "), stream_chunk(content="done"), "data: [DONE]"],
        ]
    )
    tokens: list[str] = []

    state = await loop.run(
        state=LoopState(session_id="session-5"),
        on_token=lambda token: record(tokens, token),
        on_tool_call=noop_tool_call,
        on_tool_result=noop_tool_result,
    )

    assert state.status.value == "complete"
    assert tokens == ["Thinking ", "done"]


@pytest.mark.asyncio
async def test_loop_completes_five_step_task_end_to_end() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )
    responses = []
    for step in range(1, 6):
        responses.append(
            [
                stream_chunk(tool_name="echo", arguments=json.dumps({"message": f"step-{step}"})),
                "data: [DONE]",
            ]
        )
    responses.append([stream_chunk(content="Finished"), "data: [DONE]"])

    loop = AgentLoop(Config(), registry)
    loop.client = FakeClient(responses)

    state = await loop.run(
        state=LoopState(session_id="session-6", max_iterations=10),
        on_token=noop_token,
        on_tool_call=noop_tool_call,
        on_tool_result=noop_tool_result,
    )

    tool_calls = [message.tool_call for message in state.messages if message.tool_call]

    assert state.status.value == "complete"
    assert len(tool_calls) == 5
    assert state.messages[-1].content == "Finished"


@pytest.mark.asyncio
async def test_dispatch_with_retry_retries_failed_tool_calls(monkeypatch) -> None:
    attempts = {"count": 0}
    sleeps: list[int] = []
    registry = ToolRegistry()

    def flaky(message: str) -> dict[str, str]:
        attempts["count"] += 1
        if attempts["count"] < 4:
            raise RuntimeError("temporary failure")
        return {"echo": message}

    async def fake_sleep(delay: int) -> None:
        sleeps.append(delay)

    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        flaky,
    )
    loop = AgentLoop(Config(), registry)
    monkeypatch.setattr("forge.agent.loop.asyncio.sleep", fake_sleep)

    result = await loop._dispatch_with_retry(
        ToolCall(
            id="retry-tool",
            tool_name="echo",
            arguments={"message": "hi"},
            timestamp=datetime.now(timezone.utc),
        )
    )

    assert result.success is True
    assert result.retry_count == 3
    assert sleeps == [1, 2, 4]


async def record(items: list, item) -> None:
    items.append(item)


async def noop_token(token: str) -> None:
    return None


async def noop_tool_call(tool_call: ToolCall) -> None:
    return None


async def noop_tool_result(tool_result) -> None:
    return None
