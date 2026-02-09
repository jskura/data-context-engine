"""
Reasoning Event API Router.

Endpoints for ingesting reasoning events from conversational agents
and querying event statistics.

Phase 23.1: Adaptive Signal Capture.
"""

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from ..dependencies import get_reasoning_service
from ..models.reasoning import (
    ReasoningEventBatchRequest,
    ReasoningEventBatchResponse,
    ReasoningEventListResponse,
    ReasoningEventResponse,
    ReasoningStatsResponse,
)
from ..services.reasoning_service import ReasoningService

from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/reasoning",
    tags=["reasoning"],
    responses={
        400: {"description": "Invalid request"},
        422: {"description": "Validation error"},
        500: {"description": "Internal server error"},
    },
)


@router.post(
    "/events",
    response_model=ReasoningEventBatchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest reasoning events",
    description=(
        "Accept a batch of reasoning events from any agent. "
        "Events are stored immediately; processing happens in the background."
    ),
)
async def ingest_events(
    request: ReasoningEventBatchRequest,
    background_tasks: BackgroundTasks,
    service: ReasoningService = Depends(get_reasoning_service),
):
    """
    Ingest a batch of reasoning events.

    Events are persisted to Neo4j synchronously (for durability),
    then enqueued for background processing. Duplicate event_ids
    are silently skipped.
    """
    events_data = [e.model_dump() for e in request.events]
    result = await service.ingest_batch(events_data)

    # Enqueue background processing
    if result.accepted > 0:
        background_tasks.add_task(_process_events_background, service, result.event_ids)

    return ReasoningEventBatchResponse(
        accepted=result.accepted,
        duplicates_skipped=result.duplicates_skipped,
        errors=result.errors,
        event_ids=result.event_ids,
        status="accepted",
        timestamp=datetime.utcnow().isoformat() + "Z",
    )


@router.get(
    "/stats",
    response_model=ReasoningStatsResponse,
    summary="Get reasoning event statistics",
    description="Get aggregated reasoning event statistics for a time period.",
)
async def get_reasoning_stats(
    days: int = Query(
        default=30, ge=1, le=365, description="Number of days to look back"
    ),
    service: ReasoningService = Depends(get_reasoning_service),
):
    """Get aggregated reasoning event statistics."""
    result = await service.get_stats(days=days)
    return ReasoningStatsResponse(**result)


@router.get(
    "/events",
    response_model=ReasoningEventListResponse,
    summary="Query reasoning events",
    description="Query reasoning events with filters and pagination.",
)
async def query_events(
    agent_id: str = Query(default=None, description="Filter by agent ID"),
    event_type: str = Query(default=None, description="Filter by event type"),
    user_id: str = Query(default=None, description="Filter by user ID"),
    session_id: str = Query(default=None, description="Filter by session ID"),
    days: int = Query(default=30, ge=1, le=365, description="Time window in days"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    limit: int = Query(default=50, ge=1, le=200, description="Page size"),
    service: ReasoningService = Depends(get_reasoning_service),
):
    """Query reasoning events with filters."""
    result = await service.query_events(
        agent_id=agent_id,
        event_type=event_type,
        user_id=user_id,
        session_id=session_id,
        days=days,
        offset=offset,
        limit=limit,
    )
    events = [ReasoningEventResponse(**e) for e in result["events"]]
    return ReasoningEventListResponse(
        events=events,
        total=result["total"],
        offset=result["offset"],
        limit=result["limit"],
        has_more=result["has_more"],
    )


@router.post(
    "/process",
    summary="Trigger reasoning event processing",
    description="Manually trigger processing of pending reasoning events and session analysis.",
)
async def trigger_processing(
    batch_size: int = Query(default=100, ge=1, le=1000),
    include_session_analysis: bool = Query(default=True, description="Run session pattern detection"),
    service: ReasoningService = Depends(get_reasoning_service),
):
    """Trigger on-demand processing of pending reasoning events."""
    from ...learning.reasoning_processor import ReasoningEventProcessor
    from ...learning.session_analyzer import SessionAnalyzer

    processor = ReasoningEventProcessor(service._storage)
    result = await processor.process_batch(batch_size=batch_size)

    if include_session_analysis:
        analyzer = SessionAnalyzer(service._storage)
        session_result = await analyzer.analyze_sessions()
        result["session_analysis"] = {
            "followed_by_created": session_result.followed_by_created,
            "topically_related_created": session_result.topically_related_created,
            "query_patterns_extracted": session_result.query_patterns_extracted,
        }

    return result


async def _process_events_background(
    service: ReasoningService, event_ids: list[str]
) -> None:
    """
    Background task that processes newly ingested reasoning events.

    Runs the ReasoningEventProcessor on the batch of new events.
    Errors are logged but do not propagate to the caller.
    """
    from ...learning.reasoning_processor import ReasoningEventProcessor

    try:
        processor = ReasoningEventProcessor(service._storage)
        result = await processor.process_batch(batch_size=len(event_ids))
        logger.info(
            f"Processed {result['processed']} reasoning events: "
            f"{result['confidence_adjustments']} confidence adjustments, "
            f"{result['edges_created']} edges created"
        )
    except Exception as e:
        logger.error(f"Background reasoning event processing failed: {e}")
