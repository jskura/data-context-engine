"""
Feedback API Router.

Endpoints for submitting feedback from API consumers (NL2SQL, chat agents)
and querying feedback statistics.

Part of Phase 21.6: Usage-Based Learning Loop.
"""

from fastapi import APIRouter, Depends, Query, HTTPException, status

from ..dependencies import get_feedback_service
from ..models.requests import FeedbackRequest
from ..models.responses import FeedbackResponse, FeedbackStatsResponse
from ..services.feedback_service import FeedbackService


router = APIRouter(
    prefix="/feedback",
    tags=["feedback"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"},
    },
)


@router.post(
    "/",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit feedback",
    description="Submit feedback about graph entities or relationships from API consumers.",
)
async def submit_feedback(
    request: FeedbackRequest,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Submit feedback from NL2SQL, chat agents, or other API consumers."""
    # Validate signal
    valid_signals = {"positive", "negative", "correction"}
    if request.signal not in valid_signals:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid signal: {request.signal}. Must be one of: {valid_signals}",
        )

    # Validate feedback_type is non-empty
    if not request.feedback_type or not request.feedback_type.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="feedback_type must not be empty",
        )

    result = await service.submit_feedback(request.model_dump())
    return FeedbackResponse(**result)


@router.get(
    "/stats",
    response_model=FeedbackStatsResponse,
    summary="Get feedback statistics",
    description="Get aggregated feedback statistics for a time period.",
)
async def get_feedback_stats(
    days: int = Query(default=30, ge=1, le=365, description="Number of days to look back"),
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get aggregated feedback statistics."""
    result = await service.get_stats(days=days)
    return FeedbackStatsResponse(**result)
