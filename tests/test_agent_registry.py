from __future__ import annotations

from datetime import datetime, timezone

import pytest

from forge.agent.registry import ToolNotFoundError, ToolRegistry
from forge.agent.state import ToolCall, ToolDefinition, ToolParam


def build_tool_call(name: str, arguments: dict) -> ToolCall:
    return ToolCall(
        id="tool-call",
        tool_name=name,
        arguments=arguments,
        timestamp=datetime.now(timezone.utc),
    )


def test_register_and_get_tool() -> None:
    registry = ToolRegistry()
    definition = ToolDefinition(
        name="echo",
        description="Echo a message.",
        params=[ToolParam(name="message", type="string", description="Input message.")],
    )

    registry.register(definition, lambda message: {"echo": message})

    registered = registry.get("echo")

    assert registered.definition == definition


def test_list_tools_returns_definitions() -> None:
    registry = ToolRegistry()
    definition = ToolDefinition(name="echo", description="Echo.", params=[])
    registry.register(definition, lambda: {"echo": ""})

    assert registry.list_tools() == [definition]


def test_to_openai_schema_returns_function_tools() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="add",
            description="Add two integers.",
            params=[
                ToolParam(name="a", type="integer", description="First integer."),
                ToolParam(name="b", type="integer", description="Second integer."),
            ],
        ),
        lambda a, b: {"result": a + b},
    )

    schema = registry.to_openai_schema()

    assert schema[0]["type"] == "function"
    assert schema[0]["function"]["name"] == "add"
    assert schema[0]["function"]["parameters"]["required"] == ["a", "b"]


@pytest.mark.asyncio
async def test_dispatch_with_valid_args_returns_success() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo.",
            params=[ToolParam(name="message", type="string", description="Message.")],
        ),
        lambda message: {"echo": message},
    )

    result = await registry.dispatch(build_tool_call("echo", {"message": "hi"}))

    assert result.success is True
    assert result.output == {"echo": "hi"}


@pytest.mark.asyncio
async def test_dispatch_wraps_handler_errors() -> None:
    registry = ToolRegistry()

    def explode() -> None:
        raise RuntimeError("boom")

    registry.register(
        ToolDefinition(name="explode", description="Fails.", params=[]),
        explode,
    )

    result = await registry.dispatch(build_tool_call("explode", {}))

    assert result.success is False
    assert result.error == "boom"


def test_get_unknown_tool_raises() -> None:
    registry = ToolRegistry()

    with pytest.raises(ToolNotFoundError):
        registry.get("missing")
