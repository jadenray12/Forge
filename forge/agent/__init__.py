from __future__ import annotations

from forge.agent.registry import get_registry
from forge.agent.state import ToolDefinition, ToolParam


def _register_stub_tools() -> None:
    registry = get_registry()
    if registry.list_tools():
        return

    def echo(message: str) -> dict[str, str]:
        return {"echo": message}

    def add(a: int, b: int) -> dict[str, int]:
        return {"result": a + b}

    registry.register(
        ToolDefinition(
            name="echo",
            description="Echo a message back to the caller.",
            params=[ToolParam(name="message", type="string", description="Message to echo.")],
        ),
        echo,
    )
    registry.register(
        ToolDefinition(
            name="add",
            description="Add two integers together.",
            params=[
                ToolParam(name="a", type="integer", description="First integer."),
                ToolParam(name="b", type="integer", description="Second integer."),
            ],
        ),
        add,
    )


_register_stub_tools()
