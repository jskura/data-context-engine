"""
Chat Router - API endpoints for Talk to My Data

Provides REST and WebSocket endpoints for conversational data exploration.

Endpoints:
- POST /chat - Send message (non-streaming)
- WebSocket /chat/ws - Real-time streaming chat
- GET /chat/conversations - List conversations
- GET /chat/conversations/{id} - Get conversation
- POST /chat/conversations/{id}/fork - Fork conversation
- POST /chat/conversations/{id}/share - Create share link
- GET /chat/shared/{share_id} - Access shared conversation
"""

import json
import asyncio
from typing import Optional, List
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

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
    SharePermission,
    ShareLink,
    get_collaboration_manager,
)


router = APIRouter(prefix="/chat", tags=["chat"])


# =============================================================================
# Share Request/Response Models
# =============================================================================

class ShareRequest(BaseModel):
    """Request to create a share link."""
    permission: str = Field(
        default="view_only",
        description="Permission level: view_only, view_fork, or full_access"
    )
    expires_in_hours: Optional[int] = Field(
        None,
        ge=1,
        le=720,  # Max 30 days
        description="Hours until link expires (None = never)"
    )
    max_views: Optional[int] = Field(
        None,
        ge=1,
        le=1000,
        description="Maximum views before link expires"
    )


class ShareResponse(BaseModel):
    """Response with share link details."""
    share_id: str
    share_url: str
    token: str  # Only returned once!
    permission: str
    expires_at: Optional[str]
    max_views: Optional[int]


class ChatFeedbackRequest(BaseModel):
    """Request to submit feedback on a chat message."""
    message_id: str = Field(..., description="ID of the message to rate")
    feedback_type: str = Field(
        ...,
        description="Type: thumbs_up, thumbs_down, or correction"
    )
    comment: Optional[str] = Field(None, description="Optional comment")
    corrected_sql: Optional[str] = Field(
        None,
        description="Corrected SQL if feedback_type is correction"
    )


class ChatFeedbackResponse(BaseModel):
    """Response after submitting chat feedback."""
    success: bool
    message: str
    learning_impact: Optional[str] = None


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
# Sharing Endpoints (Phase 17.4)
# =============================================================================

@router.post("/conversations/{conversation_id}/share", response_model=ShareResponse)
async def create_share_link(
    conversation_id: str,
    request: ShareRequest
) -> ShareResponse:
    """
    Create a shareable link for a conversation.

    Generates a secure link that can be shared with others.
    The token is only returned once - store it safely!

    Args:
        conversation_id: Conversation to share
        request: Share settings (permission, expiration, max views)

    Returns:
        ShareResponse with share URL and token
    """
    service = get_chat_service()
    conversation = await service.get_conversation(conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Parse permission
    try:
        permission = SharePermission(request.permission)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid permission. Must be one of: {[p.value for p in SharePermission]}"
        )

    # Create share link
    collab_manager = get_collaboration_manager()
    share_link = collab_manager.create_share_link(
        conversation_id=conversation_id,
        permission=permission,
        expires_in_hours=request.expires_in_hours,
        max_views=request.max_views
    )

    # Build share URL (frontend will handle this)
    base_url = "/chat"  # Relative URL
    share_url = f"{base_url}/shared/{share_link.id}"

    return ShareResponse(
        share_id=share_link.id,
        share_url=share_url,
        token=share_link.token,  # Only time we return the raw token!
        permission=share_link.permission.value,
        expires_at=share_link.expires_at.isoformat() if share_link.expires_at else None,
        max_views=share_link.max_views
    )


@router.get("/shared/{share_id}")
async def access_shared_conversation(
    share_id: str,
    token: str = Query(..., description="Share token")
) -> dict:
    """
    Access a shared conversation.

    Validates the share token and returns the conversation if valid.
    Records the view for analytics.

    Args:
        share_id: Share link ID
        token: Share token (from URL)

    Returns:
        Conversation data (based on permission level)
    """
    collab_manager = get_collaboration_manager()

    # Validate token
    share_link = collab_manager.validate_share_token(share_id, token)
    if not share_link:
        raise HTTPException(
            status_code=403,
            detail="Invalid or expired share link"
        )

    # Get conversation
    service = get_chat_service()
    conversation = await service.get_conversation(share_link.conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Record view
    collab_manager.record_share_access(share_id)

    # Return based on permission
    conv_data = conversation.model_dump()
    conv_data["share_permission"] = share_link.permission.value
    conv_data["is_shared"] = True

    # Remove sensitive info for view-only
    if share_link.permission == SharePermission.VIEW_ONLY:
        conv_data["user_id"] = None  # Don't expose owner

    return conv_data


@router.get("/conversations/{conversation_id}/shares")
async def list_conversation_shares(conversation_id: str) -> List[dict]:
    """
    List all share links for a conversation.

    Returns active and expired shares (for management).

    Args:
        conversation_id: Conversation ID

    Returns:
        List of share link summaries
    """
    service = get_chat_service()
    conversation = await service.get_conversation(conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    collab_manager = get_collaboration_manager()
    shares = collab_manager.get_conversation_shares(conversation_id)

    return [
        {
            "share_id": s.id,
            "permission": s.permission.value,
            "status": s.status.value,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat() if s.expires_at else None,
            "view_count": s.view_count,
            "is_valid": s.is_valid()
        }
        for s in shares
    ]


@router.delete("/shares/{share_id}")
async def revoke_share_link(share_id: str) -> dict:
    """
    Revoke a share link.

    Makes the link permanently invalid.

    Args:
        share_id: Share link ID to revoke

    Returns:
        Confirmation
    """
    collab_manager = get_collaboration_manager()

    if not collab_manager.revoke_share_link(share_id):
        raise HTTPException(status_code=404, detail="Share link not found")

    return {"status": "revoked", "share_id": share_id}


# =============================================================================
# Feedback Endpoint (Phase 17.5)
# =============================================================================

@router.post("/conversations/{conversation_id}/feedback", response_model=ChatFeedbackResponse)
async def submit_chat_feedback(
    conversation_id: str,
    request: ChatFeedbackRequest,
    user_id: Optional[str] = Query(None, description="User ID for learning"),
    user_role: Optional[str] = Query(None, description="User role for role-based learning")
) -> ChatFeedbackResponse:
    """
    Submit feedback on a chat message.

    Feedback is used to:
    - Improve SQL generation for similar queries
    - Learn user and role preferences
    - Track satisfaction metrics

    Args:
        conversation_id: Conversation containing the message
        request: Feedback details
        user_id: Optional user ID for personalized learning
        user_role: Optional role for role-based learning

    Returns:
        ChatFeedbackResponse with success status and learning impact
    """
    service = get_chat_service()
    conversation = await service.get_conversation(conversation_id)

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Find the message
    message = next(
        (m for m in conversation.messages if m.id == request.message_id),
        None
    )
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    # Validate feedback type
    valid_types = ["thumbs_up", "thumbs_down", "correction"]
    if request.feedback_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid feedback_type. Must be one of: {valid_types}"
        )

    # Process feedback via service
    feedback_data = {
        "comment": request.comment,
        "corrected_sql": request.corrected_sql,
    }

    success = await service.process_feedback(
        conversation_id=conversation_id,
        message_id=request.message_id,
        feedback_type=request.feedback_type,
        feedback_data=feedback_data,
        user_id=user_id,
        user_role=user_role
    )

    # Determine learning impact
    if request.feedback_type == "thumbs_up":
        learning_impact = "Positive feedback recorded - this pattern will be reinforced"
    elif request.feedback_type == "thumbs_down":
        learning_impact = "Negative feedback recorded - will investigate for improvements"
    elif request.feedback_type == "correction":
        learning_impact = "SQL correction recorded - will improve similar future queries"
    else:
        learning_impact = None

    return ChatFeedbackResponse(
        success=success,
        message="Feedback recorded successfully" if success else "Feedback recording failed",
        learning_impact=learning_impact
    )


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
