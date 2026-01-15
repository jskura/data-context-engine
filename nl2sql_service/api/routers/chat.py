"""
Chat Router - API endpoints for Talk to My Data

Provides REST and WebSocket endpoints for conversational data exploration.

Endpoints:
- POST /chat - Send message (non-streaming)
- WebSocket /chat/ws - Real-time streaming chat
- GET /chat/conversations - List conversations
- GET /chat/conversations/{id} - Get conversation
- POST /chat/conversations/{id}/fork - Fork conversation
"""

import json
import asyncio
from typing import Optional, List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..models.responses import ResponseStatus
from ...chat import (
    ChatService,
    get_chat_service,
    ChatRequest,
    ChatResponse,
    Conversation,
    Message,
    StreamChunk,
    StreamChunkType,
)


router = APIRouter(prefix="/chat", tags=["chat"])


# =============================================================================
# REST Endpoints
# =============================================================================

@router.post("", response_model=ChatResponse)
async def send_message(request: ChatRequest) -> ChatResponse:
    """
    Send a chat message and receive a response.

    Non-streaming version - waits for complete response.

    Args:
        request: ChatRequest with message

    Returns:
        ChatResponse with assistant's response
    """
    service = get_chat_service()
    return await service.process_message(request)


@router.post("/stream")
async def send_message_stream(request: ChatRequest):
    """
    Send a chat message with streaming response.

    Uses Server-Sent Events (SSE) for streaming.
    Alternative to WebSocket for simpler client implementations.

    Args:
        request: ChatRequest with message

    Returns:
        StreamingResponse with SSE events
    """
    service = get_chat_service()

    async def event_generator():
        async for chunk in service.process_message_stream(request):
            data = chunk.model_dump_json()
            yield f"data: {data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.get("/conversations")
async def list_conversations(
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    limit: int = Query(20, ge=1, le=100, description="Maximum conversations to return")
) -> List[dict]:
    """
    List conversations.

    Returns conversation summaries sorted by most recently updated.

    Args:
        user_id: Optional filter by user
        limit: Maximum number to return

    Returns:
        List of conversation summaries
    """
    service = get_chat_service()
    return await service.list_conversations(user_id, limit)


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str) -> dict:
    """
    Get a specific conversation with full message history.

    Args:
        conversation_id: Conversation ID

    Returns:
        Full conversation with messages
    """
    service = get_chat_service()
    conversation = await service.get_conversation(conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return conversation.model_dump()


@router.post("/conversations/{conversation_id}/fork")
async def fork_conversation(
    conversation_id: str,
    message_id: Optional[str] = Query(None, description="Message ID to fork from")
) -> dict:
    """
    Fork a conversation for "what-if" exploration.

    Creates a copy of the conversation up to the specified message,
    allowing exploration of alternative paths.

    Args:
        conversation_id: Conversation to fork
        message_id: Optional message ID to fork from (default: latest)

    Returns:
        New forked conversation
    """
    service = get_chat_service()
    forked = await service.fork_conversation(conversation_id, message_id)

    if not forked:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return forked.model_dump()


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str) -> dict:
    """
    Delete a conversation.

    Note: This only removes from cache. Full history retained in Neo4j
    for audit purposes.

    Args:
        conversation_id: Conversation to delete

    Returns:
        Confirmation
    """
    service = get_chat_service()
    conversation = await service.get_conversation(conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Remove from cache (Neo4j retains for audit)
    if conversation_id in service._conversations:
        del service._conversations[conversation_id]

    return {"status": "deleted", "conversation_id": conversation_id}


# =============================================================================
# WebSocket Endpoint
# =============================================================================

@router.websocket("/ws")
async def websocket_chat(websocket: WebSocket):
    """
    WebSocket endpoint for real-time streaming chat.

    Protocol:
    1. Client sends JSON: {"message": "...", "conversation_id": "..."}
    2. Server streams JSON chunks: {"type": "...", "content": "..."}
    3. Server sends final chunk: {"type": "done", "message_id": "..."}

    Client can send multiple messages in sequence.
    """
    await websocket.accept()

    service = get_chat_service()

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()

            try:
                request_data = json.loads(data)
                request = ChatRequest(**request_data)
            except (json.JSONDecodeError, ValueError) as e:
                await websocket.send_json({
                    "type": "error",
                    "content": f"Invalid request: {str(e)}"
                })
                continue

            # Stream response
            try:
                async for chunk in service.process_message_stream(request):
                    await websocket.send_json(chunk.model_dump())

            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "content": f"Processing error: {str(e)}"
                })
                await websocket.send_json({"type": "done"})

    except WebSocketDisconnect:
        pass  # Client disconnected normally


@router.websocket("/ws/{conversation_id}")
async def websocket_chat_conversation(
    websocket: WebSocket,
    conversation_id: str
):
    """
    WebSocket endpoint for a specific conversation.

    Same as /ws but pre-binds to a conversation ID.
    """
    await websocket.accept()

    service = get_chat_service()

    # Verify conversation exists or create it
    conversation = await service.get_conversation(conversation_id)
    if not conversation:
        # Send error and close
        await websocket.send_json({
            "type": "error",
            "content": f"Conversation {conversation_id} not found"
        })
        await websocket.close()
        return

    try:
        while True:
            data = await websocket.receive_text()

            try:
                request_data = json.loads(data)
                # Override conversation_id
                request_data["conversation_id"] = conversation_id
                request = ChatRequest(**request_data)
            except (json.JSONDecodeError, ValueError) as e:
                await websocket.send_json({
                    "type": "error",
                    "content": f"Invalid request: {str(e)}"
                })
                continue

            try:
                async for chunk in service.process_message_stream(request):
                    await websocket.send_json(chunk.model_dump())

            except Exception as e:
                await websocket.send_json({
                    "type": "error",
                    "content": f"Processing error: {str(e)}"
                })
                await websocket.send_json({"type": "done"})

    except WebSocketDisconnect:
        pass


# =============================================================================
# Utility Endpoints
# =============================================================================

@router.get("/health")
async def chat_health() -> dict:
    """
    Health check for chat service.

    Returns:
        Service health status
    """
    service = get_chat_service()
    return {
        "status": "healthy" if service._initialized else "degraded",
        "conversations_cached": len(service._conversations),
        "neo4j_available": (
            service._session_manager.is_available
            if service._session_manager else False
        )
    }
