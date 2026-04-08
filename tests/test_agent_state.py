from __future__ import annotations

from datetime import datetime, timezone

from forge.agent.state import LoopState, Message, ToolCall, ToolResult


def test_loop_state_serializes_and_deserializes_cleanly() -> None:
    state = LoopState(
        session_id="session-1",
        messages=[Message(role="user", content="hello")],
    )

    payload = state.model_dump()
    restored = LoopState.model_validate(payload)

    assert restored.session_id == state.session_id
    assert restored.messages[0].content == "hello"


def test_loop_state_model_dump_json_returns_valid_json() -> None:
    state = LoopState(session_id="session-2")

    restored = LoopState.model_validate_json(state.model_dump_json())

    assert restored.session_id == "session-2"


def test_tool_call_and_result_round_trip_json() -> None:
    tool_call = ToolCall(
        id="call-1",
        tool_name="echo",
        arguments={"message": "hi"},
        timestamp=datetime.now(timezone.utc),
    )
    tool_result = ToolResult(
        tool_call_id=tool_call.id,
        success=True,
        output={"echo": "hi"},
        duration_ms=12,
    )

    restored_call = ToolCall.model_validate_json(tool_call.model_dump_json())
    restored_result = ToolResult.model_validate_json(tool_result.model_dump_json())

    assert restored_call.arguments == {"message": "hi"}
    assert restored_result.output == {"echo": "hi"}
