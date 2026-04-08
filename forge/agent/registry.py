from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

from forge.agent.state import ToolCall, ToolDefinition, ToolParam, ToolResult


class ToolNotFoundError(Exception):
    pass


class ToolValidationError(Exception):
    pass


@dataclass(slots=True)
class RegisteredTool:
    definition: ToolDefinition
    handler: Callable[..., Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(self, tool_def: ToolDefinition, handler: Callable[..., Any]) -> None:
        if tool_def.name in self._tools:
            raise ValueError(f"Tool '{tool_def.name}' is already registered")
        self._tools[tool_def.name] = RegisteredTool(definition=tool_def, handler=handler)

    def get(self, name: str) -> RegisteredTool:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise ToolNotFoundError(f"Tool '{name}' is not registered") from exc

    def list_tools(self) -> list[ToolDefinition]:
        return [registered.definition for registered in self._tools.values()]

    def to_openai_schema(self) -> list[dict[str, Any]]:
        schema: list[dict[str, Any]] = []
        for tool in self._tools.values():
            required = [param.name for param in tool.definition.params if param.required]
            properties = {
                param.name: {
                    "type": param.type,
                    "description": param.description,
                }
                for param in tool.definition.params
            }
            schema.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.definition.name,
                        "description": tool.definition.description,
                        "parameters": {
                            "type": "object",
                            "properties": properties,
                            "required": required,
                        },
                    },
                }
            )
        return schema

    async def dispatch(self, tool_call: ToolCall) -> ToolResult:
        started = perf_counter()
        try:
            registered = self.get(tool_call.tool_name)
            self._validate_arguments(registered.definition.params, tool_call.arguments)
            result = registered.handler(**tool_call.arguments)
            if inspect.isawaitable(result):
                result = await result
            return ToolResult(
                tool_call_id=tool_call.id,
                success=True,
                output=result,
                duration_ms=int((perf_counter() - started) * 1000),
            )
        except Exception as exc:
            return ToolResult(
                tool_call_id=tool_call.id,
                success=False,
                output=None,
                error=str(exc),
                duration_ms=int((perf_counter() - started) * 1000),
            )

    def _validate_arguments(self, params: list[ToolParam], arguments: dict[str, Any]) -> None:
        known = {param.name for param in params}
        extra = set(arguments) - known
        if extra:
            raise ToolValidationError(f"Unexpected arguments: {', '.join(sorted(extra))}")

        for param in params:
            if param.required and param.name not in arguments:
                raise ToolValidationError(f"Missing required argument: {param.name}")
            if param.name not in arguments:
                continue
            value = arguments[param.name]
            if not self._matches_type(param.type, value):
                raise ToolValidationError(
                    f"Argument '{param.name}' must be of type {param.type}"
                )

    @staticmethod
    def _matches_type(expected_type: str, value: Any) -> bool:
        if expected_type == "string":
            return isinstance(value, str)
        if expected_type == "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        if expected_type == "boolean":
            return isinstance(value, bool)
        if expected_type == "object":
            return isinstance(value, dict)
        if expected_type == "array":
            return isinstance(value, list)
        return True


_registry = ToolRegistry()


def get_registry() -> ToolRegistry:
    return _registry
