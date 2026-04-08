from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal, Any
from enum import Enum

class ToolParam(BaseModel):
    name: str
    type: Literal["string", "integer" , "boolean", "object", "array"]
    description: str
    required: bool = True


class ToolDefinition(BaseModel):
    name: str
    description: str
    params: list[ToolParam]
    permission: Literal["read", "project", "system"] = "read"


class ToolCall(BaseModel):
    id: str                    # uuid4 string, generated at creation
    tool_name: str
    arguments: dict[str, Any]  # already parsed from JSON string
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class ToolResult(BaseModel):
    tool_call_id: str          # matches ToolCall.id
    success: bool
    output: Any                # str, dict, list — whatever the tool returns
    error: str | None = None   # populated if success=False
    duration_ms: int           # how long the tool took to run
    retry_count: int = 0       # how many retries were needed


class Message(BaseModel):
    role: Literal["user", "assistant", "tool"]
    content: str
    tool_call: ToolCall | None = None
    tool_result: ToolResult | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

class LoopStatus(str, Enum):
    IDLE         = "idle"
    THINKING     = "thinking"
    CALLING_TOOL = "calling_tool"
    RESPONDING   = "responding"
    COMPLETE     = "complete"
    ERROR        = "error"

class LoopState(BaseModel):
    session_id: str
    status: LoopStatus = LoopStatus.IDLE
    messages: list[Message] = Field(default_factory=list)
    iteration: int = 0
    max_iterations: int = 20
    total_tokens: int = 0
    error: str | None = None
    created_at: datetime = Field(default_factory=datetime.timezone.utc)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ChatRequest(BaseModel):
    session_id: str | None = None   # if None, loop generates a new uuid4
    messages: list[dict]            # raw OpenAI-format dicts from the client
    stream: bool = True