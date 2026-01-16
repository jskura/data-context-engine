"""
Model Chat Router - API endpoints for Talk to My Data Model (Phase 19)

Provides REST and WebSocket endpoints for metadata exploration conversations.

Endpoints:
- POST /model/chat - Send model question (non-streaming)
- POST /model/chat/stream - Send message with SSE streaming
- GET /model/stats - Get graph statistics
- GET /model/rate-limit - Get current rate limit usage

Rate Limiting (per TDD):
- 10 questions per minute per user
- 100 questions per hour per user
"""

import json
import asyncio
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Query, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..models.responses import ResponseStatus
from ...model import (
    ModelChatService,
    get_model_chat_service,
    ModelChatRequest,
    ModelChatResponse,
    ModelStreamChunk,
    ModelStreamChunkType,
    GraphStatsResult,
)
from ...model.rate_limiter import get_rate_limiter, RateLimitConfig


router = APIRouter(prefix="/model", tags=["model-chat"])


# =============================================================================
# Response Models
# =============================================================================

class ModelStatsResponse(BaseModel):
    """Response with graph statistics."""
    status: ResponseStatus
    stats: Optional[GraphStatsResult] = None
    error: Optional[str] = None


class RateLimitResponse(BaseModel):
    """Response with rate limit usage."""
    status: ResponseStatus
    usage: Optional[dict] = None
    error: Optional[str] = None


# =============================================================================
# Rate Limit Helper
# =============================================================================

async def check_rate_limit_or_raise(user_id: Optional[str] = None) -> None:
    """
    Check rate limit and raise HTTPException if exceeded.

    Per TDD: 10 questions/min, 100/hour per user
    """
    rate_limiter = get_rate_limiter()
    allowed, reason = await rate_limiter.check_rate_limit(user_id)

    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=reason,
            headers={"Retry-After": "60"}  # Suggest retry after 1 minute
        )


# =============================================================================
# REST Endpoints
# =============================================================================

@router.post(
    "/chat",
    response_model=ModelChatResponse,
    summary="Send model exploration message",
    description="""
    Send a question about the data model and get a response.

    This endpoint handles metadata exploration questions such as:
    - Schema discovery: "What tables contain customer data?"
    - Lineage queries: "How does dim_customers get populated?"
    - Relationship queries: "What joins to fct_orders?"
    - Comparisons: "What's the difference between X and Y?"
    - Impact analysis: "What breaks if I change this column?"

    The response includes:
    - Natural language answer with concise bullets
    - Graph visualization data (nodes and edges)
    - Source citations for transparency
    - Follow-up question suggestions
    - Phase 17 handoff context if user might want to query actual data

    Rate limits: 10 requests/minute, 100 requests/hour per user.
    """
)
async def send_model_message(
    request: ModelChatRequest,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID")
) -> ModelChatResponse:
    """
    Process a model exploration message.

    Args:
        request: ModelChatRequest with question and context
        x_user_id: Optional user ID from header for rate limiting

    Returns:
        ModelChatResponse with formatted answer and visualization
    """
    # Check rate limit (per TDD: 10/min, 100/hour)
    user_id = x_user_id or request.user_id
    await check_rate_limit_or_raise(user_id)

    service = get_model_chat_service()

    # Ensure service is initialized
    if not service._traverser:
        raise HTTPException(
            status_code=503,
            detail="Model chat service not initialized. Storage connection required."
        )

    response = await service.process_message(request)
    return response


@router.post(
    "/chat/stream",
    summary="Send message with streaming response",
    description="""
    Send a model exploration message and receive streaming updates via SSE.

    Stream chunks include:
    - thinking: Status updates ("Searching for tables...")
    - traversing: Progress during graph traversal
    - graph_update: Partial graph visualization
    - done: Final response ready
    - error: Error occurred

    Use this endpoint for better UX on complex queries that may take time.

    Rate limits: 10 requests/minute, 100 requests/hour per user.
    """
)
async def send_model_message_stream(
    request: ModelChatRequest,
    x_user_id: Optional[str] = Header(None, alias="X-User-ID")
):
    """
    Process a model message with Server-Sent Events streaming.

    Args:
        request: ModelChatRequest with question
        x_user_id: Optional user ID from header for rate limiting

    Returns:
        StreamingResponse with SSE events
    """
    # Check rate limit (per TDD: 10/min, 100/hour)
    user_id = x_user_id or request.user_id
    await check_rate_limit_or_raise(user_id)

    service = get_model_chat_service()

    if not service._traverser:
        raise HTTPException(
            status_code=503,
            detail="Model chat service not initialized"
        )

    async def event_generator():
        """Generate SSE events from stream chunks."""
        try:
            async for chunk in service.process_message_stream(request):
                event_data = chunk.model_dump_json()
                yield f"data: {event_data}\n\n"

                # Small delay to prevent overwhelming the client
                await asyncio.sleep(0.01)

        except Exception as e:
            error_chunk = ModelStreamChunk(
                type=ModelStreamChunkType.ERROR,
                content=str(e)
            )
            yield f"data: {error_chunk.model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.get(
    "/stats",
    response_model=ModelStatsResponse,
    summary="Get graph statistics",
    description="""
    Get statistics about the knowledge graph.

    Returns:
    - Total counts (tables, columns, relationships)
    - Coverage metrics (descriptions, owners, tags)
    - Most connected entities
    - Orphan nodes count
    """
)
async def get_graph_stats() -> ModelStatsResponse:
    """
    Get knowledge graph statistics.

    Returns:
        ModelStatsResponse with graph statistics
    """
    service = get_model_chat_service()

    if not service._traverser:
        return ModelStatsResponse(
            status=ResponseStatus.ERROR,
            error="Model chat service not initialized"
        )

    try:
        stats = await service._traverser.get_statistics()
        return ModelStatsResponse(
            status=ResponseStatus.SUCCESS,
            stats=stats
        )
    except Exception as e:
        return ModelStatsResponse(
            status=ResponseStatus.ERROR,
            error=str(e)
        )


# =============================================================================
# WebSocket Endpoint
# =============================================================================

@router.websocket("/chat/ws")
async def model_chat_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for real-time model chat.

    Protocol:
    1. Client connects
    2. Client sends JSON: {"message": "question", "user_role": "optional"}
    3. Server streams chunks back
    4. Server sends "done" chunk with final response
    5. Repeat from step 2 or close

    Message format (client -> server):
    {
        "message": "What tables contain customer data?",
        "conversation_id": "optional",
        "user_role": "data_engineer",
        "detail_level": "summary"
    }

    Chunk format (server -> client):
    {
        "type": "thinking|traversing|graph_update|done|error",
        "content": "status message",
        "progress": 0.5,
        "nodes_found": 10,
        "partial_graph": {...},
        "message_id": "mmsg_xxx"
    }
    """
    await websocket.accept()

    service = get_model_chat_service()

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_text()

            try:
                message_data = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "content": "Invalid JSON"
                })
                continue

            # Build request
            request = ModelChatRequest(
                message=message_data.get("message", ""),
                conversation_id=message_data.get("conversation_id"),
                user_role=message_data.get("user_role"),
                detail_level=message_data.get("detail_level", "summary")
            )

            if not request.message:
                await websocket.send_json({
                    "type": "error",
                    "content": "Message is required"
                })
                continue

            # Stream response
            async for chunk in service.process_message_stream(request):
                await websocket.send_json(chunk.model_dump())

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({
                "type": "error",
                "content": str(e)
            })
        except Exception:
            pass


# =============================================================================
# Rate Limit Endpoint
# =============================================================================

@router.get(
    "/rate-limit",
    response_model=RateLimitResponse,
    summary="Get rate limit usage",
    description="""
    Get the current rate limit usage for the requesting user.

    Returns usage for both minute and hour windows:
    - used: Number of requests made in the window
    - limit: Maximum allowed requests
    - remaining: Requests remaining before rate limit

    Per TDD: 10 requests/minute, 100 requests/hour per user.
    """
)
async def get_rate_limit_usage(
    x_user_id: Optional[str] = Header(None, alias="X-User-ID")
) -> RateLimitResponse:
    """
    Get rate limit usage for the current user.

    Args:
        x_user_id: Optional user ID from header

    Returns:
        RateLimitResponse with usage statistics
    """
    try:
        rate_limiter = get_rate_limiter()
        usage = await rate_limiter.get_user_usage(x_user_id)

        return RateLimitResponse(
            status=ResponseStatus.SUCCESS,
            usage=usage
        )
    except Exception as e:
        return RateLimitResponse(
            status=ResponseStatus.ERROR,
            error=str(e)
        )
