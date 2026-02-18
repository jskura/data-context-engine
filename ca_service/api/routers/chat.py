"""Chat router — proxies chat to CA API with context enrichment."""

from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..dependencies import get_ca_client, get_context_builder
from ...chat.proxy import ChatProxy

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    agent_id: Optional[str] = Field(None, description="Agent to chat with (omit for agent-less mode)")
    question: str = Field(..., description="Natural language question")
    role: Optional[str] = Field(None, description="Persona role for context filtering")
    conversation_id: Optional[str] = Field(None, description="Conversation ID for stateful chat")
    inline_context_mode: str = Field(
        "none",
        description="Context injection mode: none, role_personalized, question_aware",
    )


def _get_proxy() -> ChatProxy:
    return ChatProxy(
        ca_client=get_ca_client(),
        context_builder=get_context_builder(),
    )


@router.post("")
async def chat(req: ChatRequest):
    """Send a chat request and return all events plus the assembled context snapshot."""
    proxy = _get_proxy()
    try:
        events, context_snapshot = await proxy.chat(
            question=req.question,
            agent_id=req.agent_id,
            role=req.role,
            conversation_id=req.conversation_id,
            inline_context_mode=req.inline_context_mode,
        )
        return {
            "events": [
                {
                    "event_type": ev.event_type,
                    "text": ev.text,
                    "sql": ev.sql,
                    "data": ev.data,
                    "chart": ev.chart_base64,
                    **(ev.raw or {}),
                }
                for ev in events
            ],
            "context_snapshot": context_snapshot,
        }
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stream")
async def chat_stream(req: ChatRequest):
    """Send a chat request with SSE streaming response."""
    proxy = _get_proxy()

    async def generate():
        async for chunk in proxy.chat_stream_sse(
            question=req.question,
            agent_id=req.agent_id,
            role=req.role,
            conversation_id=req.conversation_id,
            inline_context_mode=req.inline_context_mode,
        ):
            yield chunk

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
