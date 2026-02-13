"""
Feedback Endpoint - Collect user feedback for learning

Handles thumbs up/down feedback, corrections, and learning updates.
Phase 23.5: Now emits reasoning events to Graph API for adaptive learning.
"""

from typing import Optional, List
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from datetime import datetime

from ..models.requests import FeedbackRequest
from ..dependencies import get_graph_api_client
from ..reasoning_emitter import build_reasoning_event, emit_events

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/feedback", tags=["feedback"])


async def _update_query_record_outcome(
    graph_client,
    request_id: str,
    outcome: str,
    corrected_sql: str,
    score: int,
) -> None:
    """Fire-and-forget: update QueryRecord outcome via Graph API."""
    try:
        await graph_client.update_query_record_outcome(
            request_id=request_id,
            outcome=outcome,
            corrected_sql=corrected_sql,
            score=score,
        )
    except Exception as e:
        logger.debug(f"Failed to update QueryRecord outcome: {e}")


class FeedbackResponse(BaseModel):
    """Response after submitting feedback."""
    feedback_id: str
    request_id: str
    received_at: str
    impact: str  # What the feedback will affect


class FeedbackStats(BaseModel):
    """Aggregated feedback statistics."""
    total_queries: int
    thumbs_up: int
    thumbs_down: int
    neutral: int
    correction_rate: float
    satisfaction_rate: float


@router.post("", response_model=FeedbackResponse)
async def submit_feedback(
    request: FeedbackRequest,
    background_tasks: BackgroundTasks,
) -> FeedbackResponse:
    """
    Submit feedback on a generated SQL query.

    Feedback is stored in the behavioral graph and used to:
    - Improve future SQL generation
    - Learn user preferences
    - Identify common errors to avoid
    - Update synonym mappings

    Args:
        request: FeedbackRequest with score, optional comment, and optional correction

    Returns:
        FeedbackResponse with confirmation and impact description.
    """
    import uuid

    feedback_id = f"fb_{uuid.uuid4().hex[:12]}"
    received_at = datetime.utcnow().isoformat()

    # Determine impact and event type based on feedback
    if request.corrected_sql:
        impact = "SQL correction recorded - will improve future generation for similar queries"
        event_type = "user_correction"
    elif request.score == 1:
        impact = "Positive feedback recorded - this pattern will be reinforced"
        event_type = "outcome_positive"
    elif request.score == -1:
        impact = "Negative feedback recorded - will investigate and improve"
        event_type = "outcome_negative"
    else:
        impact = "Neutral feedback recorded"
        event_type = "outcome_positive"

    # Emit reasoning event (fire-and-forget)
    event = build_reasoning_event(
        event_type=event_type,
        confidence=abs(request.score) if request.score != 0 else 0.5,
        rationale=request.comment or f"User feedback score={request.score}",
        user_accepted=request.score >= 0,
        user_correction=request.corrected_sql,
        context_snapshot={
            "feedback_id": feedback_id,
            "request_id": request.request_id,
            "score": request.score,
        },
    )
    graph_client = get_graph_api_client()
    background_tasks.add_task(emit_events, graph_client, [event])

    # Update QueryRecord outcome in background
    if request.score == 1:
        outcome = "accepted"
    elif request.corrected_sql:
        outcome = "corrected"
    elif request.score == -1:
        outcome = "abandoned"
    else:
        outcome = None

    if outcome:
        background_tasks.add_task(
            _update_query_record_outcome,
            graph_client,
            request.request_id,
            outcome,
            request.corrected_sql,
            request.score,
        )

    return FeedbackResponse(
        feedback_id=feedback_id,
        request_id=request.request_id,
        received_at=received_at,
        impact=impact
    )


@router.get("/stats", response_model=FeedbackStats)
async def get_feedback_stats() -> FeedbackStats:
    """
    Get aggregated feedback statistics.

    Returns:
        FeedbackStats with overall satisfaction metrics.
    """
    # TODO: Query Neo4j for actual stats

    # Mock stats for now
    total = 100
    thumbs_up = 72
    thumbs_down = 18
    neutral = 10
    corrections = 15

    return FeedbackStats(
        total_queries=total,
        thumbs_up=thumbs_up,
        thumbs_down=thumbs_down,
        neutral=neutral,
        correction_rate=corrections / total if total > 0 else 0,
        satisfaction_rate=thumbs_up / (thumbs_up + thumbs_down) if (thumbs_up + thumbs_down) > 0 else 0
    )


class QueryFeedback(BaseModel):
    """Feedback record for a specific query."""
    feedback_id: str
    request_id: str
    question: str
    score: int
    comment: Optional[str]
    corrected_sql: Optional[str]
    created_at: str


@router.get("/query/{request_id}", response_model=Optional[QueryFeedback])
async def get_query_feedback(request_id: str) -> Optional[QueryFeedback]:
    """
    Get feedback for a specific query.

    Returns:
        QueryFeedback if feedback exists, None otherwise.
    """
    # TODO: Query Neo4j
    return None


class RecentFeedbackResponse(BaseModel):
    """List of recent feedback entries."""
    feedback: List[QueryFeedback]
    total: int


@router.get("/recent", response_model=RecentFeedbackResponse)
async def get_recent_feedback(
    limit: int = 10,
    score_filter: Optional[int] = None
) -> RecentFeedbackResponse:
    """
    Get recent feedback entries.

    Args:
        limit: Maximum number of entries to return
        score_filter: Filter by specific score (-1, 0, 1)

    Returns:
        RecentFeedbackResponse with list of feedback entries.
    """
    # TODO: Query Neo4j with filters
    return RecentFeedbackResponse(
        feedback=[],
        total=0
    )


class SynonymSuggestion(BaseModel):
    """A suggested synonym learned from feedback."""
    term: str
    suggested_synonym: str
    confidence: float
    source_queries: int


@router.get("/learned/synonyms", response_model=List[SynonymSuggestion])
async def get_learned_synonyms() -> List[SynonymSuggestion]:
    """
    Get synonyms learned from user feedback and corrections.

    These are terms that users have corrected or clarified,
    suggesting they should be treated as synonyms.

    Returns:
        List of SynonymSuggestion entries.
    """
    # TODO: Analyze feedback patterns in Neo4j
    return []


class LearningInsight(BaseModel):
    """An insight learned from feedback patterns."""
    insight_type: str  # "common_error", "pattern", "preference"
    description: str
    frequency: int
    suggested_action: str


@router.get("/insights", response_model=List[LearningInsight])
async def get_learning_insights() -> List[LearningInsight]:
    """
    Get insights learned from feedback patterns.

    Analyzes feedback to identify:
    - Common errors in SQL generation
    - User preference patterns
    - Terms that need better handling

    Returns:
        List of LearningInsight entries.
    """
    # TODO: Analyze feedback patterns
    return []
