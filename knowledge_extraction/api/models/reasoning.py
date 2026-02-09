"""
Request and response models for the Reasoning Event API.

Phase 23.1: Adaptive Signal Capture.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator


class ReasoningEventRequest(BaseModel):
    """A single reasoning event in a batch submission."""

    event_id: str = Field(
        description="Unique event ID (UUID). Duplicate IDs are silently skipped."
    )
    event_type: str = Field(
        description=(
            "Event type: disambiguation, table_selection, join_path, "
            "metric_interpretation, filter_application, context_assembly, "
            "query_generation, query_correction, outcome"
        )
    )
    agent_id: str = Field(
        description="Agent identifier (e.g., 'nl2sql_v1', 'chat_v1', 'google_ca_v1')"
    )
    timestamp: Optional[str] = Field(
        default=None,
        description="ISO 8601 timestamp. Defaults to server time if omitted."
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Session ID for grouping events within a conversation"
    )
    user_id: Optional[str] = Field(
        default=None,
        description="User identifier"
    )
    user_role: Optional[str] = Field(
        default=None,
        description="User role (sales, marketing, finance, engineering)"
    )
    chosen_entity_ids: List[str] = Field(
        default_factory=list,
        description="Entity IDs selected/chosen by the agent"
    )
    rejected_entity_ids: List[str] = Field(
        default_factory=list,
        description="Entity IDs considered but not selected"
    )
    relationship_ids_used: List[str] = Field(
        default_factory=list,
        description="Relationship IDs traversed during reasoning"
    )
    rationale: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Human-readable reasoning explanation"
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Agent's self-assessed confidence (0.0-1.0)"
    )
    context_snapshot: Dict[str, Any] = Field(
        default_factory=dict,
        description="Agent-specific context (query text, concepts, intent, etc.)"
    )
    user_accepted: Optional[bool] = Field(
        default=None,
        description="Whether the user accepted the outcome (for outcome events)"
    )
    user_correction: Optional[str] = Field(
        default=None,
        max_length=5000,
        description="User's correction text (for query_correction events)"
    )

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, v: str) -> str:
        valid_types = {
            "disambiguation", "table_selection", "join_path",
            "metric_interpretation", "filter_application", "context_assembly",
            "query_generation", "query_correction", "outcome",
        }
        if v not in valid_types:
            raise ValueError(f"Invalid event_type: {v}. Must be one of: {valid_types}")
        return v

    model_config = ConfigDict(extra="forbid")


class ReasoningEventBatchRequest(BaseModel):
    """Batch submission of reasoning events (up to 100)."""

    events: List[ReasoningEventRequest] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of reasoning events (1-100)"
    )

    model_config = ConfigDict(extra="forbid")


class ReasoningEventBatchResponse(BaseModel):
    """Response after submitting a batch of reasoning events."""

    accepted: int = Field(description="Number of events accepted")
    duplicates_skipped: int = Field(description="Number of duplicate event_ids skipped")
    errors: List[str] = Field(
        default_factory=list,
        description="Error messages for rejected events"
    )
    event_ids: List[str] = Field(description="IDs of accepted events")
    status: str = Field(default="accepted", description="Batch status")
    timestamp: str = Field(description="ISO 8601 timestamp")

    model_config = ConfigDict(extra="forbid")


class ReasoningStatsResponse(BaseModel):
    """Aggregated reasoning event statistics."""

    total_events: int = Field(description="Total events in period")
    by_type: Dict[str, int] = Field(description="Event count by type")
    by_agent: Dict[str, int] = Field(description="Event count by agent")
    unique_sessions: int = Field(description="Distinct session IDs")
    unique_users: int = Field(description="Distinct user IDs")
    unprocessed_count: int = Field(description="Events pending processing")
    processing_stats: Dict[str, Any] = Field(
        default_factory=dict,
        description="Processing pipeline metrics"
    )
    period_days: int = Field(description="Period in days for these stats")

    model_config = ConfigDict(extra="forbid")


class ReasoningEventResponse(BaseModel):
    """A single reasoning event in query results."""

    event_id: str = Field(description="Unique event ID")
    event_type: str = Field(description="Event type")
    agent_id: str = Field(description="Agent that emitted this event")
    timestamp: str = Field(description="ISO 8601 timestamp")
    session_id: Optional[str] = Field(default=None)
    user_id: Optional[str] = Field(default=None)
    user_role: Optional[str] = Field(default=None)
    chosen_entity_ids: List[str] = Field(default_factory=list)
    rejected_entity_ids: List[str] = Field(default_factory=list)
    rationale: Optional[str] = Field(default=None)
    confidence: float = Field(default=0.5)
    user_accepted: Optional[bool] = Field(default=None)
    processed: bool = Field(default=False)

    model_config = ConfigDict(extra="forbid")


class ReasoningEventListResponse(BaseModel):
    """Paginated list of reasoning events."""

    events: List[ReasoningEventResponse] = Field(description="Reasoning events")
    total: int = Field(description="Total matching events")
    offset: int = Field(description="Current offset")
    limit: int = Field(description="Page size")
    has_more: bool = Field(description="Whether more results exist")

    model_config = ConfigDict(extra="forbid")
