from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from forge.agent.loop import AgentLoop
from forge.agent.registry import get_registry
from forge.agent.state import ChatRequest, LoopState, LoopStatus, Message
from forge.core.config import get_config

SSE_CONTENT_TYPE = "text/event-stream"

router = APIRouter()
_sessions: dict[str, LoopState] = {}


def format_sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


@router.post("/chat")
async def chat(request: ChatRequest) -> StreamingResponse:
    session_id = request.session_id or str(uuid4())
    state = _sessions.get(
        session_id,
        LoopState(session_id=session_id, max_iterations=get_config().agent.max_iterations),
    )
    if request.messages:
        state.messages = [
            Message(role=message["role"], content=message.get("content", ""))
            for message in request.messages
        ]
    _sessions[session_id] = state
    loop = AgentLoop(get_config(), get_registry())

    async def event_stream() -> AsyncIterator[str]:
        queue: asyncio.Queue[str] = asyncio.Queue()

        async def emit(event: str, payload: str) -> None:
            await queue.put(format_sse(event, payload))

        async def on_token(token: str) -> None:
            await emit("token", token)

        async def on_tool_call(tool_call) -> None:
            await emit("tool_call", tool_call.model_dump_json())

        async def on_tool_result(tool_result) -> None:
            await emit("tool_result", tool_result.model_dump_json())

        task = asyncio.create_task(
            loop.run(
                state=state,
                on_token=on_token,
                on_tool_call=on_tool_call,
                on_tool_result=on_tool_result,
            )
        )

        last_status = state.status
        await emit("status", json.dumps({"status": state.status.value}))

        while not task.done() or not queue.empty():
            try:
                item = await asyncio.wait_for(queue.get(), timeout=0.1)
                yield item
            except TimeoutError:
                if state.status != last_status:
                    last_status = state.status
                    await emit("status", json.dumps({"status": state.status.value}))

        final_state = await task
        _sessions[session_id] = final_state
        if final_state.status == LoopStatus.ERROR and final_state.error:
            yield format_sse("error", json.dumps({"message": final_state.error}))
        yield format_sse("done", final_state.model_dump_json())

    return StreamingResponse(event_stream(), media_type=SSE_CONTENT_TYPE)


@router.get("/agent/status/{session_id}")
async def get_agent_status(session_id: str) -> LoopState:
    state = _sessions.get(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return state
