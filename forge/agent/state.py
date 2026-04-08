from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ToolParam(BaseModel):
    name: str
    type: str
    description: str
    required: bool = True


class ToolDefinition(BaseModel):
    name: str
    description: str
    params: list[ToolParam]
    permission: str = "read"


class ToolCall(BaseModel):
    id: str
    tool_name: str
    arguments: dict[str, Any]
    timestamp: datetime


class ToolResult(BaseModel):
    tool_call_id: str
    success: bool
    output: Any
    error: str | None = None
    duration_ms: int
    retry_count: int = 0


class Message(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_call: ToolCall | None = None
    tool_result: ToolResult | None = None
    timestamp: datetime = Field(default_factory=utc_now)


class LoopStatus(str, Enum):
    IDLE = "idle"
    THINKING = "thinking"
    CALLING_TOOL = "calling_tool"
    WAITING_RESULT = "waiting_result"
    RESPONDING = "responding"
    COMPLETE = "complete"
    ERROR = "error"


class LoopState(BaseModel):
    session_id: str
    status: LoopStatus = LoopStatus.IDLE
    messages: list[Message] = Field(default_factory=list)
    iteration: int = 0
    max_iterations: int = 20
    total_tokens: int = 0
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    def model_dump_json(self, **kwargs: Any) -> str:
        return super().model_dump_json(**kwargs)


class ChatRequest(BaseModel):
    session_id: str | None = None
    messages: list[dict]
    stream: bool = True
