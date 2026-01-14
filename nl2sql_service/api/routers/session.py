"""
Session Endpoint - Manage conversation sessions and user profiles

Handles session state, user preferences, and query history.
All data is stored in Neo4j behavioral graph for learning and analytics.
"""

import time
from typing import Optional, List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import (
    get_session_manager,
    SessionContext,
    UserProfile as UserProfileModel,
    FeedbackType,
)

router = APIRouter(prefix="/session", tags=["session"])


# =============================================================================
# Response Models
# =============================================================================

class SessionInfo(BaseModel):
    """Session information."""
    session_id: str
    user_id: Optional[str] = None
    created_at: str
    last_activity: str
    query_count: int
    tables_referenced: List[str] = Field(default_factory=list)
    active_filters: dict = Field(default_factory=dict)


class CreateSessionRequest(BaseModel):
    """Request to create a new session."""
    user_id: Optional[str] = None


class CreateSessionResponse(BaseModel):
    """Response with new session details."""
    session_id: str
    user_id: Optional[str] = None
    created_at: str


class QueryHistoryItem(BaseModel):
    """A query in session history."""
    query_id: str
    question: str
    sql: Optional[str] = None
    confidence: float = 0.0
    feedback: Optional[str] = None
    timestamp: str


class SessionHistoryResponse(BaseModel):
    """Session with full query history."""
    session_id: str
    user_id: Optional[str] = None
    created_at: str
    last_activity: str
    queries: List[QueryHistoryItem]
    tables_referenced: List[str]


class UserProfile(BaseModel):
    """User profile with preferences and patterns."""
    user_id: str
    preferred_tables: List[str] = Field(default_factory=list)
    default_filters: dict = Field(default_factory=dict)
    sql_style: str = "readable"
    complexity_level: str = "intermediate"
    total_queries: int = 0
    successful_queries: int = 0
    success_rate: float = 0.0
    last_active: str = ""


class UpdateProfileRequest(BaseModel):
    """Request to update user profile."""
    sql_style: Optional[str] = None
    complexity_level: Optional[str] = None
    default_filters: Optional[dict] = None
    vocabulary: Optional[dict] = None  # Personal term mappings


class QueryStatistics(BaseModel):
    """Query statistics for analytics."""
    total_queries: int = 0
    successful_queries: int = 0
    success_rate: float = 0.0
    avg_confidence: float = 0.0
    top_tables: List[str] = Field(default_factory=list)


# =============================================================================
# Session Endpoints
# =============================================================================

@router.post("/create", response_model=CreateSessionResponse)
async def create_session(
    request: CreateSessionRequest,
) -> CreateSessionResponse:
    """
    Create a new conversation session.

    Sessions track:
    - Query history within the session
    - Tables referenced
    - Filters applied
    - Clarifications resolved

    Returns:
        CreateSessionResponse with new session ID.
    """
    session_manager = get_session_manager()
    session = await session_manager.create_session(user_id=request.user_id)

    return CreateSessionResponse(
        session_id=session.session_id,
        user_id=session.user_id,
        created_at=session.created_at
    )


@router.get("/{session_id}", response_model=SessionInfo)
async def get_session(session_id: str) -> SessionInfo:
    """
    Get session information.

    Returns:
        SessionInfo with session details.
    """
    session_manager = get_session_manager()
    session = await session_manager.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    return SessionInfo(
        session_id=session.session_id,
        user_id=session.user_id,
        created_at=session.created_at,
        last_activity=session.last_activity,
        query_count=len(session.queries),
        tables_referenced=list(session.tables_referenced),
        active_filters=session.filters_applied
    )


@router.get("/{session_id}/history", response_model=SessionHistoryResponse)
async def get_session_history(session_id: str) -> SessionHistoryResponse:
    """
    Get full session history with all queries.

    Returns:
        SessionHistoryResponse with complete query history.
    """
    session_manager = get_session_manager()
    session = await session_manager.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    queries = [
        QueryHistoryItem(
            query_id=q.query_id,
            question=q.question,
            sql=q.generated_sql,
            confidence=q.confidence,
            feedback=q.feedback.value if q.feedback else None,
            timestamp=q.timestamp
        )
        for q in session.queries
    ]

    return SessionHistoryResponse(
        session_id=session.session_id,
        user_id=session.user_id,
        created_at=session.created_at,
        last_activity=session.last_activity,
        queries=queries,
        tables_referenced=list(session.tables_referenced)
    )


@router.delete("/{session_id}")
async def end_session(session_id: str) -> dict:
    """
    End a session.

    Session data is preserved in the behavioral graph for learning.

    Returns:
        Confirmation message.
    """
    session_manager = get_session_manager()
    session = await session_manager.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")

    # Session is preserved in Neo4j, just mark as ended
    return {
        "message": f"Session {session_id} ended",
        "preserved": True,
        "query_count": len(session.queries)
    }


# =============================================================================
# User Profile Endpoints
# =============================================================================

@router.get("/user/{user_id}", response_model=UserProfile)
async def get_user_profile(user_id: str) -> UserProfile:
    """
    Get user profile with learned preferences.

    Returns:
        UserProfile with preferences and patterns.
    """
    session_manager = get_session_manager()
    profile = await session_manager.get_user_profile(user_id)

    success_rate = 0.0
    if profile.total_queries > 0:
        success_rate = profile.successful_queries / profile.total_queries

    return UserProfile(
        user_id=profile.user_id,
        preferred_tables=profile.preferred_tables,
        default_filters=profile.default_filters,
        sql_style=profile.sql_style,
        complexity_level=profile.complexity_level,
        total_queries=profile.total_queries,
        successful_queries=profile.successful_queries,
        success_rate=success_rate,
        last_active=profile.last_active
    )


@router.patch("/user/{user_id}", response_model=UserProfile)
async def update_user_profile(
    user_id: str,
    request: UpdateProfileRequest
) -> UserProfile:
    """
    Update user profile preferences.

    Returns:
        Updated UserProfile.
    """
    session_manager = get_session_manager()
    profile = await session_manager.get_user_profile(user_id)

    # Apply updates
    if request.sql_style:
        profile.sql_style = request.sql_style
    if request.complexity_level:
        profile.complexity_level = request.complexity_level
    if request.default_filters:
        profile.default_filters = request.default_filters
    if request.vocabulary:
        profile.vocabulary = request.vocabulary

    # Save updates
    await session_manager.update_user_profile(profile)

    success_rate = 0.0
    if profile.total_queries > 0:
        success_rate = profile.successful_queries / profile.total_queries

    return UserProfile(
        user_id=profile.user_id,
        preferred_tables=profile.preferred_tables,
        default_filters=profile.default_filters,
        sql_style=profile.sql_style,
        complexity_level=profile.complexity_level,
        total_queries=profile.total_queries,
        successful_queries=profile.successful_queries,
        success_rate=success_rate,
        last_active=profile.last_active
    )


# =============================================================================
# Analytics Endpoints
# =============================================================================

@router.get("/stats/global", response_model=QueryStatistics)
async def get_global_statistics() -> QueryStatistics:
    """
    Get global query statistics.

    Returns:
        QueryStatistics for all users.
    """
    session_manager = get_session_manager()
    stats = await session_manager.get_query_statistics()

    return QueryStatistics(
        total_queries=stats.get("total_queries", 0),
        successful_queries=stats.get("successful_queries", 0),
        success_rate=stats.get("success_rate", 0.0),
        avg_confidence=stats.get("avg_confidence", 0.0),
        top_tables=stats.get("top_tables", [])
    )


@router.get("/stats/user/{user_id}", response_model=QueryStatistics)
async def get_user_statistics(user_id: str) -> QueryStatistics:
    """
    Get query statistics for a specific user.

    Returns:
        QueryStatistics for the user.
    """
    session_manager = get_session_manager()
    stats = await session_manager.get_query_statistics(user_id=user_id)

    return QueryStatistics(
        total_queries=stats.get("total_queries", 0),
        successful_queries=stats.get("successful_queries", 0),
        success_rate=stats.get("success_rate", 0.0),
        avg_confidence=stats.get("avg_confidence", 0.0),
        top_tables=stats.get("top_tables", [])
    )
