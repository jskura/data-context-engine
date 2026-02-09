# Phase 23 Implementation TDD: Adaptive Signal Capture & Reasoning-Driven Personalization

**Version**: 1.0
**Date**: 2026-02-08
**Status**: Ready for Implementation
**Depends on**: Phase 21 (Learning Loop — complete)
**PRD**: `docs/design/PHASE_23_ADAPTIVE_SIGNALS_PRD.md`
**Handoff**: `docs/tdd/PHASE_23_HANDOFF_PROMPT.md`

---

## Context

Phase 21 built the learning infrastructure: `FeedbackProcessor`, `ConfidenceAdjuster`, `PatternDetector`, `UserPreferenceStore`, and `RoleScorer`. These work but receive almost no signal — the NL2SQL feedback endpoint is stubbed with TODO comments, agent reasoning traces are discarded, and personalization uses hardcoded regex patterns.

Phase 23 closes the loop by (1) building a generic reasoning event ingestion API, (2) processing events in real-time to update graph confidence, preferences, and patterns, (3) making personalization data-driven, and (4) instrumenting NL2SQL to emit events.

**Current state**: Learning infrastructure exists but starved of data. NL2SQL feedback is stubbed. Personalization is static (4 roles, regex).
**Target state**: Every query feeds the graph. Personalization adapts from observed behavior. Agent reasoning accumulates into graph knowledge.

## Implementation Sequence

Execute sub-phases sequentially (23.1 through 23.5). Within each sub-phase:
1. Add data models (dataclasses in `learning/models.py`, Pydantic in `api/models/`)
2. Create processing logic (new files in `learning/`)
3. Create API service layer (new file in `api/services/`)
4. Create router (new file in `api/routers/`)
5. Wire into app (`api/routers/__init__.py`, `api/main.py`, `api/dependencies.py`)
6. Write tests

---

# PHASE 23.1: Reasoning Event Ingestion API

Core API for receiving and storing reasoning events from any agent.

## 23.1.1 — Data Models

### Internal Models — additions to `knowledge_extraction/learning/models.py`

Append these after the existing `FeedbackConfig` class:

```python
# =============================================================================
# Reasoning Event Models (Phase 23)
# =============================================================================

class ReasoningEventType(str, Enum):
    """Type of reasoning event emitted by agents."""

    DISAMBIGUATION = "disambiguation"
    TABLE_SELECTION = "table_selection"
    JOIN_PATH = "join_path"
    METRIC_INTERPRETATION = "metric_interpretation"
    FILTER_APPLICATION = "filter_application"
    CONTEXT_ASSEMBLY = "context_assembly"
    QUERY_GENERATION = "query_generation"
    QUERY_CORRECTION = "query_correction"
    OUTCOME = "outcome"


class ProcessingStatus(str, Enum):
    """Processing state for a reasoning event."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ReasoningEvent:
    """
    A single reasoning event emitted by an agent.

    This is the universal contract — every agent (NL2SQL, Chat, Google CA)
    emits the same structure. Agent-specific context goes in context_snapshot.
    """

    event_id: str
    event_type: ReasoningEventType
    agent_id: str
    timestamp: datetime

    # Session and user context
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    user_role: Optional[str] = None

    # What was decided
    chosen_entity_ids: List[str] = field(default_factory=list)
    rejected_entity_ids: List[str] = field(default_factory=list)
    relationship_ids_used: List[str] = field(default_factory=list)

    # Why
    rationale: Optional[str] = None
    confidence: float = 0.5
    context_snapshot: Dict[str, Any] = field(default_factory=dict)

    # Outcome (may be set via separate outcome event)
    user_accepted: Optional[bool] = None
    user_correction: Optional[str] = None

    # Processing state
    processed: bool = False
    processed_at: Optional[datetime] = None

    def to_neo4j_properties(self) -> Dict[str, Any]:
        """Convert to Neo4j-safe property dict."""
        import json
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "agent_id": self.agent_id,
            "timestamp": self.timestamp.isoformat(),
            "session_id": self.session_id,
            "user_id": self.user_id,
            "user_role": self.user_role,
            "chosen_entity_ids": self.chosen_entity_ids,
            "rejected_entity_ids": self.rejected_entity_ids,
            "relationship_ids_used": self.relationship_ids_used,
            "rationale": self.rationale,
            "confidence": self.confidence,
            "context_snapshot": json.dumps(self.context_snapshot) if self.context_snapshot else None,
            "user_accepted": self.user_accepted,
            "user_correction": self.user_correction,
            "processed": self.processed,
            "processed_at": self.processed_at.isoformat() if self.processed_at else None,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReasoningEvent":
        """Create from dictionary (e.g., Neo4j query result)."""
        import json
        ctx = data.get("context_snapshot")
        if isinstance(ctx, str):
            try:
                ctx = json.loads(ctx)
            except (json.JSONDecodeError, TypeError):
                ctx = {}
        return cls(
            event_id=data["event_id"],
            event_type=ReasoningEventType(data["event_type"]),
            agent_id=data["agent_id"],
            timestamp=(
                datetime.fromisoformat(str(data["timestamp"]))
                if isinstance(data.get("timestamp"), str)
                else data.get("timestamp", datetime.utcnow())
            ),
            session_id=data.get("session_id"),
            user_id=data.get("user_id"),
            user_role=data.get("user_role"),
            chosen_entity_ids=data.get("chosen_entity_ids", []),
            rejected_entity_ids=data.get("rejected_entity_ids", []),
            relationship_ids_used=data.get("relationship_ids_used", []),
            rationale=data.get("rationale"),
            confidence=data.get("confidence", 0.5),
            context_snapshot=ctx or {},
            user_accepted=data.get("user_accepted"),
            user_correction=data.get("user_correction"),
            processed=data.get("processed", False),
            processed_at=(
                datetime.fromisoformat(str(data["processed_at"]))
                if data.get("processed_at")
                else None
            ),
        )


@dataclass
class ReasoningEventBatchResult:
    """Result of storing a batch of reasoning events."""

    accepted: int = 0
    duplicates_skipped: int = 0
    errors: List[str] = field(default_factory=list)
    event_ids: List[str] = field(default_factory=list)


class ReasoningConfig(BaseModel):
    """Configuration for reasoning event processing."""

    # Agent reasoning threshold: how many consistent events before acting
    agent_consensus_threshold: int = Field(
        default=5, ge=2, le=50,
        description="Minimum consistent agent events before creating graph edges"
    )

    # Session window for grouping events
    session_window_minutes: int = Field(
        default=30, ge=5, le=120,
        description="Time window for grouping events into sessions"
    )

    # Processing batch size
    batch_size: int = Field(
        default=100, ge=10, le=1000,
        description="Maximum events to process per batch"
    )

    # Event retention
    retention_days: int = Field(
        default=90, ge=7, le=365,
        description="Days to retain processed events"
    )

    # Entity validation mode
    strict_entity_validation: bool = Field(
        default=False,
        description="If True, reject events referencing non-existent entity IDs"
    )

    model_config = {"extra": "forbid"}
```

### API Request/Response Models — new file `knowledge_extraction/api/models/reasoning.py`

```python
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
```

## 23.1.2 — Neo4j Schema

### Index Creation (run once at startup or via migration)

```cypher
// Index on event_id for idempotent MERGE and lookups
CREATE INDEX reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.event_id);

// Index on processed flag for batch processing queries
CREATE INDEX reasoning_event_processed IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.processed);

// Index on session_id for session reconstruction
CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id);

// Index on agent_id for per-agent stats
CREATE INDEX reasoning_event_agent IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.agent_id);

// Index on timestamp for time-range queries
CREATE INDEX reasoning_event_timestamp IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.timestamp);

// Index on user_id for per-user queries
CREATE INDEX reasoning_event_user IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.user_id);
```

### Event Storage Query

```cypher
// Store a single reasoning event (idempotent via MERGE on event_id)
MERGE (re:ReasoningEvent {event_id: $event_id})
ON CREATE SET
    re.event_type = $event_type,
    re.agent_id = $agent_id,
    re.timestamp = datetime($timestamp),
    re.session_id = $session_id,
    re.user_id = $user_id,
    re.user_role = $user_role,
    re.chosen_entity_ids = $chosen_entity_ids,
    re.rejected_entity_ids = $rejected_entity_ids,
    re.relationship_ids_used = $relationship_ids_used,
    re.rationale = $rationale,
    re.confidence = $confidence,
    re.context_snapshot = $context_snapshot,
    re.user_accepted = $user_accepted,
    re.user_correction = $user_correction,
    re.processed = false,
    re.created_at = datetime()
RETURN re.event_id AS event_id, true AS created
```

### ABOUT Edge Creation (link event to referenced entities)

```cypher
// Link reasoning event to chosen entities via :ABOUT
MATCH (re:ReasoningEvent {event_id: $event_id})
UNWIND $entity_ids AS eid
MATCH (e:Entity)
WHERE e.id = eid OR e.canonical_id = eid
MERGE (re)-[:ABOUT]->(e)
```

### Stats Query

```cypher
// Aggregated stats for a time period
MATCH (re:ReasoningEvent)
WHERE re.timestamp > datetime() - duration({days: $days})
WITH re
RETURN
    count(re) AS total_events,
    count(DISTINCT re.session_id) AS unique_sessions,
    count(DISTINCT re.user_id) AS unique_users
```

```cypher
// Breakdown by type and agent
MATCH (re:ReasoningEvent)
WHERE re.timestamp > datetime() - duration({days: $days})
RETURN
    re.event_type AS event_type,
    re.agent_id AS agent_id,
    count(*) AS cnt
```

### Unprocessed Count Query

```cypher
MATCH (re:ReasoningEvent)
WHERE re.processed = false
RETURN count(re) AS unprocessed_count
```

### Paginated Event Query

```cypher
MATCH (re:ReasoningEvent)
WHERE ($agent_id IS NULL OR re.agent_id = $agent_id)
  AND ($event_type IS NULL OR re.event_type = $event_type)
  AND ($user_id IS NULL OR re.user_id = $user_id)
  AND ($session_id IS NULL OR re.session_id = $session_id)
  AND re.timestamp > datetime() - duration({days: $days})
WITH re ORDER BY re.timestamp DESC
SKIP $offset LIMIT $limit
RETURN re.event_id AS event_id,
       re.event_type AS event_type,
       re.agent_id AS agent_id,
       re.timestamp AS timestamp,
       re.session_id AS session_id,
       re.user_id AS user_id,
       re.user_role AS user_role,
       re.chosen_entity_ids AS chosen_entity_ids,
       re.rejected_entity_ids AS rejected_entity_ids,
       re.rationale AS rationale,
       re.confidence AS confidence,
       re.user_accepted AS user_accepted,
       re.processed AS processed
```

## 23.1.3 — Service Layer

### New file: `knowledge_extraction/api/services/reasoning_service.py`

```python
"""
Reasoning Event Service for the Graph Exploration API.

Provides business logic for ingesting, querying, and processing
reasoning events from conversational agents.

Phase 23.1: Adaptive Signal Capture.
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...storage.neo4j_adapter import Neo4jAdapter
from ...learning.models import (
    ReasoningEvent,
    ReasoningEventType,
    ReasoningEventBatchResult,
    ReasoningConfig,
)

logger = logging.getLogger(__name__)


class ReasoningService:
    """
    Service layer for reasoning event operations.

    Uses the sync Neo4jAdapter (same pattern as FeedbackService).
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        config: Optional[ReasoningConfig] = None,
    ):
        self._storage = storage
        self._config = config or ReasoningConfig()

    async def ingest_batch(
        self, events_data: List[Dict[str, Any]]
    ) -> ReasoningEventBatchResult:
        """
        Ingest a batch of reasoning events.

        Stores events in Neo4j, creates :ABOUT edges to referenced entities.
        Duplicate event_ids are silently skipped (idempotent).

        Args:
            events_data: List of event dicts from API request

        Returns:
            ReasoningEventBatchResult with acceptance counts
        """
        result = ReasoningEventBatchResult()

        for event_data in events_data:
            try:
                event_id = event_data["event_id"]
                timestamp = event_data.get("timestamp")
                if timestamp is None:
                    timestamp = datetime.utcnow().isoformat()

                context_snapshot = event_data.get("context_snapshot", {})
                context_json = (
                    json.dumps(context_snapshot) if context_snapshot else None
                )

                # MERGE to handle idempotency
                store_query = """
                MERGE (re:ReasoningEvent {event_id: $event_id})
                ON CREATE SET
                    re.event_type = $event_type,
                    re.agent_id = $agent_id,
                    re.timestamp = datetime($timestamp),
                    re.session_id = $session_id,
                    re.user_id = $user_id,
                    re.user_role = $user_role,
                    re.chosen_entity_ids = $chosen_entity_ids,
                    re.rejected_entity_ids = $rejected_entity_ids,
                    re.relationship_ids_used = $relationship_ids_used,
                    re.rationale = $rationale,
                    re.confidence = $confidence,
                    re.context_snapshot = $context_snapshot,
                    re.user_accepted = $user_accepted,
                    re.user_correction = $user_correction,
                    re.processed = false,
                    re.created_at = datetime()
                RETURN re.event_id AS event_id,
                       re.created_at IS NOT NULL AS was_created
                """
                results = self._storage.query(store_query, {
                    "event_id": event_id,
                    "event_type": event_data["event_type"],
                    "agent_id": event_data["agent_id"],
                    "timestamp": timestamp,
                    "session_id": event_data.get("session_id"),
                    "user_id": event_data.get("user_id"),
                    "user_role": event_data.get("user_role"),
                    "chosen_entity_ids": event_data.get("chosen_entity_ids", []),
                    "rejected_entity_ids": event_data.get("rejected_entity_ids", []),
                    "relationship_ids_used": event_data.get("relationship_ids_used", []),
                    "rationale": event_data.get("rationale"),
                    "confidence": event_data.get("confidence", 0.5),
                    "context_snapshot": context_json,
                    "user_accepted": event_data.get("user_accepted"),
                    "user_correction": event_data.get("user_correction"),
                })

                # Check if this was a new creation or a duplicate
                if results and results[0].get("was_created"):
                    result.accepted += 1
                    result.event_ids.append(event_id)
                else:
                    result.duplicates_skipped += 1

                # Create :ABOUT edges to referenced entities
                all_entity_ids = (
                    event_data.get("chosen_entity_ids", [])
                    + event_data.get("rejected_entity_ids", [])
                )
                if all_entity_ids:
                    about_query = """
                    MATCH (re:ReasoningEvent {event_id: $event_id})
                    UNWIND $entity_ids AS eid
                    MATCH (e:Entity)
                    WHERE e.id = eid OR e.canonical_id = eid
                    MERGE (re)-[:ABOUT]->(e)
                    """
                    try:
                        self._storage.query(about_query, {
                            "event_id": event_id,
                            "entity_ids": all_entity_ids,
                        })
                    except Exception as e:
                        logger.warning(
                            f"Failed to create ABOUT edges for {event_id}: {e}"
                        )

            except Exception as e:
                error_msg = f"Failed to store event {event_data.get('event_id', '?')}: {e}"
                logger.warning(error_msg)
                result.errors.append(error_msg)

        return result

    async def get_stats(self, days: int = 30) -> Dict[str, Any]:
        """
        Get aggregated reasoning event statistics.

        Args:
            days: Number of days to look back

        Returns:
            Dict with stats breakdown
        """
        # Totals
        totals_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.timestamp > datetime() - duration({days: $days})
        RETURN
            count(re) AS total_events,
            count(DISTINCT re.session_id) AS unique_sessions,
            count(DISTINCT re.user_id) AS unique_users
        """
        try:
            totals = self._storage.query(totals_query, {"days": days})
        except Exception as e:
            logger.warning(f"Failed to get reasoning stats totals: {e}")
            totals = []

        total_events = totals[0].get("total_events", 0) if totals else 0
        unique_sessions = totals[0].get("unique_sessions", 0) if totals else 0
        unique_users = totals[0].get("unique_users", 0) if totals else 0

        # Breakdowns
        breakdown_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.timestamp > datetime() - duration({days: $days})
        RETURN
            re.event_type AS event_type,
            re.agent_id AS agent_id,
            count(*) AS cnt
        """
        try:
            breakdown = self._storage.query(breakdown_query, {"days": days})
        except Exception as e:
            logger.warning(f"Failed to get reasoning stats breakdown: {e}")
            breakdown = []

        by_type: Dict[str, int] = {}
        by_agent: Dict[str, int] = {}
        for row in breakdown:
            et = row.get("event_type", "unknown")
            ag = row.get("agent_id", "unknown")
            cnt = row.get("cnt", 0)
            by_type[et] = by_type.get(et, 0) + cnt
            by_agent[ag] = by_agent.get(ag, 0) + cnt

        # Unprocessed count
        unprocessed_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.processed = false
        RETURN count(re) AS unprocessed_count
        """
        try:
            unprocessed = self._storage.query(unprocessed_query, {})
            unprocessed_count = (
                unprocessed[0].get("unprocessed_count", 0) if unprocessed else 0
            )
        except Exception:
            unprocessed_count = 0

        return {
            "total_events": total_events,
            "by_type": by_type,
            "by_agent": by_agent,
            "unique_sessions": unique_sessions,
            "unique_users": unique_users,
            "unprocessed_count": unprocessed_count,
            "processing_stats": {},
            "period_days": days,
        }

    async def query_events(
        self,
        agent_id: Optional[str] = None,
        event_type: Optional[str] = None,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        days: int = 30,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """
        Query reasoning events with filters.

        Returns:
            Dict with events list, total count, pagination info
        """
        # Count query
        count_query = """
        MATCH (re:ReasoningEvent)
        WHERE ($agent_id IS NULL OR re.agent_id = $agent_id)
          AND ($event_type IS NULL OR re.event_type = $event_type)
          AND ($user_id IS NULL OR re.user_id = $user_id)
          AND ($session_id IS NULL OR re.session_id = $session_id)
          AND re.timestamp > datetime() - duration({days: $days})
        RETURN count(re) AS total
        """
        params = {
            "agent_id": agent_id,
            "event_type": event_type,
            "user_id": user_id,
            "session_id": session_id,
            "days": days,
            "offset": offset,
            "limit": limit,
        }

        try:
            count_result = self._storage.query(count_query, params)
            total = count_result[0].get("total", 0) if count_result else 0
        except Exception:
            total = 0

        # Data query
        data_query = """
        MATCH (re:ReasoningEvent)
        WHERE ($agent_id IS NULL OR re.agent_id = $agent_id)
          AND ($event_type IS NULL OR re.event_type = $event_type)
          AND ($user_id IS NULL OR re.user_id = $user_id)
          AND ($session_id IS NULL OR re.session_id = $session_id)
          AND re.timestamp > datetime() - duration({days: $days})
        WITH re ORDER BY re.timestamp DESC
        SKIP $offset LIMIT $limit
        RETURN re.event_id AS event_id,
               re.event_type AS event_type,
               re.agent_id AS agent_id,
               re.timestamp AS timestamp,
               re.session_id AS session_id,
               re.user_id AS user_id,
               re.user_role AS user_role,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.rejected_entity_ids AS rejected_entity_ids,
               re.rationale AS rationale,
               re.confidence AS confidence,
               re.user_accepted AS user_accepted,
               re.processed AS processed
        """
        try:
            rows = self._storage.query(data_query, params)
        except Exception as e:
            logger.warning(f"Failed to query reasoning events: {e}")
            rows = []

        events = []
        for row in rows:
            ts = row.get("timestamp")
            if hasattr(ts, "isoformat"):
                ts = ts.isoformat()
            elif hasattr(ts, "to_native"):
                ts = ts.to_native().isoformat()
            else:
                ts = str(ts)
            events.append({
                "event_id": row.get("event_id"),
                "event_type": row.get("event_type"),
                "agent_id": row.get("agent_id"),
                "timestamp": ts,
                "session_id": row.get("session_id"),
                "user_id": row.get("user_id"),
                "user_role": row.get("user_role"),
                "chosen_entity_ids": row.get("chosen_entity_ids", []),
                "rejected_entity_ids": row.get("rejected_entity_ids", []),
                "rationale": row.get("rationale"),
                "confidence": row.get("confidence", 0.5),
                "user_accepted": row.get("user_accepted"),
                "processed": row.get("processed", False),
            })

        return {
            "events": events,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": total > offset + limit,
        }

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes for ReasoningEvent nodes if they don't exist."""
        indexes = [
            "CREATE INDEX reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.event_id)",
            "CREATE INDEX reasoning_event_processed IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.processed)",
            "CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id)",
            "CREATE INDEX reasoning_event_agent IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.agent_id)",
            "CREATE INDEX reasoning_event_timestamp IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.timestamp)",
            "CREATE INDEX reasoning_event_user IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.user_id)",
        ]
        for idx_query in indexes:
            try:
                self._storage.query(idx_query, {})
            except Exception as e:
                logger.warning(f"Failed to create index: {e}")
```

## 23.1.4 — Router

### New file: `knowledge_extraction/api/routers/reasoning.py`

```python
"""
Reasoning Event API Router.

Endpoints for ingesting reasoning events from conversational agents
and querying event statistics.

Phase 23.1: Adaptive Signal Capture.
"""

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

    # Enqueue background processing (Phase 23.2 wires the actual processor)
    # For now, just log that events are ready for processing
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


async def _process_events_background(
    service: ReasoningService, event_ids: list[str]
) -> None:
    """
    Background task placeholder for event processing.

    Phase 23.2 replaces this with actual processing pipeline calls.
    """
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"Queued {len(event_ids)} reasoning events for processing")
```

## 23.1.5 — Wiring

### Modify `knowledge_extraction/api/dependencies.py`

Add after the `get_feedback_service` function:

```python
from .services.reasoning_service import ReasoningService

def get_reasoning_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ReasoningService:
    """Get reasoning service instance."""
    return ReasoningService(storage)
```

### Modify `knowledge_extraction/api/routers/__init__.py`

Add import and export:

```python
from .reasoning import router as reasoning_router

# Add to __all__:
"reasoning_router",
```

### Modify `knowledge_extraction/api/main.py`

Add import:

```python
from .routers import (
    # ... existing imports ...
    reasoning_router,
)
```

Add router registration (after `resolution_router` line):

```python
app.include_router(reasoning_router, prefix=API_V1_PREFIX)
```

Add to the root endpoint's `"endpoints"` dict:

```python
"reasoning": f"{API_V1_PREFIX}/reasoning",
```

### Modify `knowledge_extraction/learning/models.py`

Add the `ReasoningEventType`, `ProcessingStatus`, `ReasoningEvent`, `ReasoningEventBatchResult`, and `ReasoningConfig` classes as specified in 23.1.1.

### Modify `knowledge_extraction/learning/__init__.py`

Add exports:

```python
from .models import (
    # ... existing imports ...
    ReasoningEvent,
    ReasoningEventType,
    ReasoningEventBatchResult,
    ReasoningConfig,
)

# Add to __all__:
"ReasoningEvent",
"ReasoningEventType",
"ReasoningEventBatchResult",
"ReasoningConfig",
```

## 23.1.6 — File Inventory

| Action | File Path |
|--------|-----------|
| **Create** | `knowledge_extraction/api/models/reasoning.py` |
| **Create** | `knowledge_extraction/api/services/reasoning_service.py` |
| **Create** | `knowledge_extraction/api/routers/reasoning.py` |
| **Modify** | `knowledge_extraction/learning/models.py` — add `ReasoningEventType`, `ProcessingStatus`, `ReasoningEvent`, `ReasoningEventBatchResult`, `ReasoningConfig` |
| **Modify** | `knowledge_extraction/learning/__init__.py` — add exports |
| **Modify** | `knowledge_extraction/api/dependencies.py` — add `get_reasoning_service` |
| **Modify** | `knowledge_extraction/api/routers/__init__.py` — add `reasoning_router` |
| **Modify** | `knowledge_extraction/api/main.py` — add router registration |
| **Create** | `tests/unit/test_reasoning_service.py` |
| **Create** | `tests/unit/test_reasoning_models.py` |
| **Create** | `tests/e2e/test_reasoning_api.py` |

## 23.1.7 — Verification

```bash
# Unit tests for models
python3 -m pytest tests/unit/test_reasoning_models.py -v

# Unit tests for service (mock storage)
python3 -m pytest tests/unit/test_reasoning_service.py -v

# E2E test (requires Neo4j)
python3 -m pytest tests/e2e/test_reasoning_api.py -v -o "addopts="

# Manual smoke test
curl -X POST http://localhost:8000/api/v1/reasoning/events \
  -H "Content-Type: application/json" \
  -d '{
    "events": [{
      "event_id": "test-001",
      "event_type": "table_selection",
      "agent_id": "nl2sql_v1",
      "chosen_entity_ids": ["bigquery:proj.ds.orders"],
      "rejected_entity_ids": ["bigquery:proj.ds.raw_orders"],
      "confidence": 0.8,
      "context_snapshot": {"query": "revenue by region"}
    }]
  }'

# Verify stats
curl http://localhost:8000/api/v1/reasoning/stats?days=7

# Verify event listing
curl http://localhost:8000/api/v1/reasoning/events?limit=10
```

---

# PHASE 23.2: Real-Time Signal Processing

Background task pipeline that processes events as they arrive.

## 23.2.1 — Signal Weight Constants

These constants define the explicit weight hierarchy (user choices > agent reasoning):

```python
# In knowledge_extraction/learning/reasoning_processor.py

# Signal weights — user choices dominate
SIGNAL_WEIGHTS = {
    "query_correction": 1.0,      # User corrected SQL — strongest signal
    "disambiguation": 0.8,        # User picked between options
    "outcome_positive": 0.5,      # User accepted result (thumbs up)
    "outcome_negative": 0.5,      # User rejected result (thumbs down)
    "agent_consensus": 0.3,       # N consistent agent decisions
}

# Agent consensus threshold (configurable via ReasoningConfig)
DEFAULT_AGENT_CONSENSUS_THRESHOLD = 5
```

## 23.2.2 — Processing Pipeline

### New file: `knowledge_extraction/learning/reasoning_processor.py`

```python
"""
Reasoning Event Processor.

Processes reasoning events to update graph confidence, create preference edges,
learn synonyms, and track patterns. Runs as background tasks.

Phase 23.2: Real-Time Signal Processing.
"""

import json
import logging
import math
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..core.storage_adapter import GraphStorageAdapter
from ..personalization.preferences import UserPreferenceStore
from .confidence_adjuster import ConfidenceAdjuster
from .models import (
    ReasoningConfig,
    ReasoningEvent,
    ReasoningEventType,
)

logger = logging.getLogger(__name__)

# Signal weights — user choices dominate over agent reasoning
SIGNAL_WEIGHTS = {
    "query_correction": 1.0,
    "disambiguation": 0.8,
    "outcome_positive": 0.5,
    "outcome_negative": 0.5,
    "agent_consensus": 0.3,
}

DEFAULT_AGENT_CONSENSUS_THRESHOLD = 5


class ReasoningEventProcessor:
    """
    Main processor for reasoning events.

    Dispatches events to specialized sub-processors based on event type
    and source (user vs agent).

    Processing is idempotent: re-processing an already-processed event
    has no additional effect (events are marked processed in Neo4j).
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[ReasoningConfig] = None,
    ):
        self._storage = storage
        self._config = config or ReasoningConfig()
        self._adjuster = ConfidenceAdjuster(storage)
        self._preference_store = UserPreferenceStore(storage)
        self._user_choice_processor = UserChoiceProcessor(storage, self._adjuster)
        self._agent_reasoning_processor = AgentReasoningProcessor(
            storage, self._adjuster, self._config.agent_consensus_threshold
        )
        self._outcome_processor = OutcomeProcessor(storage, self._adjuster)

    async def process_batch(self, batch_size: int = 100) -> Dict[str, Any]:
        """
        Process a batch of unprocessed reasoning events.

        Fetches unprocessed events, dispatches to appropriate processor,
        and marks events as processed.

        Args:
            batch_size: Maximum events to process

        Returns:
            Dict with processing statistics
        """
        stats = {
            "processed": 0,
            "user_choices_processed": 0,
            "agent_events_processed": 0,
            "outcomes_processed": 0,
            "preference_updates": 0,
            "confidence_adjustments": 0,
            "edges_created": 0,
            "errors": [],
        }

        # Fetch unprocessed events
        events = await self._fetch_unprocessed(batch_size)
        if not events:
            return stats

        processed_ids: List[str] = []

        for event in events:
            try:
                event_type = event.get("event_type", "")
                event_stats = await self._dispatch_event(event)

                # Merge sub-stats
                stats["confidence_adjustments"] += event_stats.get("confidence_adjustments", 0)
                stats["edges_created"] += event_stats.get("edges_created", 0)
                stats["preference_updates"] += event_stats.get("preference_updates", 0)

                if event_type in ("query_correction", "disambiguation"):
                    stats["user_choices_processed"] += 1
                elif event_type == "outcome":
                    stats["outcomes_processed"] += 1
                else:
                    stats["agent_events_processed"] += 1

                processed_ids.append(event["event_id"])
                stats["processed"] += 1

                # Update user preferences if user_id present
                user_id = event.get("user_id")
                chosen = event.get("chosen_entity_ids", [])
                if user_id and chosen:
                    try:
                        self._preference_store.get_or_create_user(
                            user_id, role=event.get("user_role")
                        )
                        self._preference_store.record_interaction(user_id, chosen)
                        stats["preference_updates"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to update preferences for {user_id}: {e}")

            except Exception as e:
                error_msg = f"Error processing event {event.get('event_id', '?')}: {e}"
                logger.warning(error_msg)
                stats["errors"].append(error_msg)
                # Still mark as processed to avoid infinite retry
                processed_ids.append(event.get("event_id", ""))

        # Mark processed
        if processed_ids:
            await self._mark_processed(processed_ids)

        return stats

    async def _dispatch_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch event to appropriate sub-processor."""
        event_type = event.get("event_type", "")

        if event_type == "query_correction":
            return await self._user_choice_processor.process_correction(event)
        elif event_type == "disambiguation":
            return await self._user_choice_processor.process_disambiguation(event)
        elif event_type == "outcome":
            return await self._outcome_processor.process_outcome(event)
        elif event_type in (
            "table_selection", "join_path", "context_assembly",
            "metric_interpretation", "filter_application",
        ):
            return await self._agent_reasoning_processor.process_agent_event(event)
        elif event_type == "query_generation":
            # Query generation events are informational; no graph update
            return {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}
        else:
            logger.warning(f"Unknown event type: {event_type}")
            return {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

    async def _fetch_unprocessed(self, limit: int) -> List[Dict[str, Any]]:
        """Fetch unprocessed reasoning events from Neo4j."""
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.processed = false
        WITH re ORDER BY re.timestamp ASC
        LIMIT $limit
        RETURN re.event_id AS event_id,
               re.event_type AS event_type,
               re.agent_id AS agent_id,
               re.timestamp AS timestamp,
               re.session_id AS session_id,
               re.user_id AS user_id,
               re.user_role AS user_role,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.rejected_entity_ids AS rejected_entity_ids,
               re.relationship_ids_used AS relationship_ids_used,
               re.rationale AS rationale,
               re.confidence AS confidence,
               re.context_snapshot AS context_snapshot,
               re.user_accepted AS user_accepted,
               re.user_correction AS user_correction
        """
        try:
            return self._storage.query(query, {"limit": limit})
        except Exception as e:
            logger.warning(f"Failed to fetch unprocessed reasoning events: {e}")
            return []

    async def _mark_processed(self, event_ids: List[str]) -> int:
        """Mark reasoning events as processed."""
        if not event_ids:
            return 0
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.event_id IN $ids
        SET re.processed = true,
            re.processed_at = datetime()
        RETURN count(re) AS updated
        """
        try:
            results = self._storage.query(query, {"ids": event_ids})
            return results[0].get("updated", 0) if results else 0
        except Exception as e:
            logger.warning(f"Failed to mark events as processed: {e}")
            return 0


class UserChoiceProcessor:
    """
    Processes user-driven events: query corrections and disambiguations.

    These are high-confidence signals (weight 0.8-1.0) that create
    immediate graph updates.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
    ):
        self._storage = storage
        self._adjuster = adjuster

    async def process_correction(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a query_correction event.

        Creates PREFERRED_OVER edges between chosen and rejected entities.
        Adjusts confidence on relationships involving chosen entities.

        Weight: 1.0 (strongest signal).
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])
        context_snapshot = event.get("context_snapshot")
        if isinstance(context_snapshot, str):
            try:
                context_snapshot = json.loads(context_snapshot)
            except (json.JSONDecodeError, TypeError):
                context_snapshot = {}

        query_text = ""
        if context_snapshot:
            query_text = context_snapshot.get("query", context_snapshot.get("question", ""))

        # Create PREFERRED_OVER edges for each chosen->rejected pair
        for chosen_id in chosen:
            for rejected_id in rejected:
                try:
                    create_query = """
                    MATCH (c:Entity)
                    WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                    MATCH (r:Entity)
                    WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                    MERGE (c)-[rel:PREFERRED_OVER]->(r)
                    ON CREATE SET
                        rel.confidence = 0.7,
                        rel.evidence_type = 'user_correction',
                        rel.occurrence_count = 1,
                        rel.context = $context,
                        rel.created_at = datetime(),
                        rel.source = 'reasoning_processor'
                    ON MATCH SET
                        rel.occurrence_count = coalesce(rel.occurrence_count, 0) + 1,
                        rel.confidence = CASE
                            WHEN rel.occurrence_count > 5 THEN 0.95
                            WHEN rel.occurrence_count > 3 THEN 0.85
                            ELSE 0.7 + (coalesce(rel.occurrence_count, 0) * 0.03)
                        END,
                        rel.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "chosen_id": chosen_id,
                        "rejected_id": rejected_id,
                        "context": query_text[:500] if query_text else None,
                    })
                    stats["edges_created"] += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create PREFERRED_OVER {chosen_id}->{rejected_id}: {e}"
                    )

        return stats

    async def process_disambiguation(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a disambiguation event.

        Creates PREFERRED_OVER edges and learns synonyms from the
        disambiguation context.

        Weight: 0.8.
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])
        context_snapshot = event.get("context_snapshot")
        if isinstance(context_snapshot, str):
            try:
                context_snapshot = json.loads(context_snapshot)
            except (json.JSONDecodeError, TypeError):
                context_snapshot = {}

        # Create PREFERRED_OVER edges (same as correction but lower starting confidence)
        for chosen_id in chosen:
            for rejected_id in rejected:
                try:
                    create_query = """
                    MATCH (c:Entity)
                    WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                    MATCH (r:Entity)
                    WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                    MERGE (c)-[rel:PREFERRED_OVER]->(r)
                    ON CREATE SET
                        rel.confidence = 0.6,
                        rel.evidence_type = 'user_disambiguation',
                        rel.occurrence_count = 1,
                        rel.created_at = datetime(),
                        rel.source = 'reasoning_processor'
                    ON MATCH SET
                        rel.occurrence_count = coalesce(rel.occurrence_count, 0) + 1,
                        rel.confidence = CASE
                            WHEN rel.occurrence_count > 5 THEN 0.90
                            WHEN rel.occurrence_count > 3 THEN 0.80
                            ELSE 0.6 + (coalesce(rel.occurrence_count, 0) * 0.04)
                        END,
                        rel.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "chosen_id": chosen_id,
                        "rejected_id": rejected_id,
                    })
                    stats["edges_created"] += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create PREFERRED_OVER (disambig) {chosen_id}->{rejected_id}: {e}"
                    )

        # Learn synonym if term is in context
        if context_snapshot:
            term = context_snapshot.get("term", context_snapshot.get("disambiguated_term"))
            if term and chosen:
                try:
                    synonym_query = """
                    MERGE (syn:LearnedSynonym {term: toLower($term)})
                    ON CREATE SET
                        syn.entity_id = $entity_id,
                        syn.occurrence_count = 1,
                        syn.confidence = 0.6,
                        syn.created_at = datetime(),
                        syn.source = 'reasoning_processor'
                    ON MATCH SET
                        syn.occurrence_count = coalesce(syn.occurrence_count, 0) + 1,
                        syn.confidence = CASE
                            WHEN syn.occurrence_count > 5 THEN 0.9
                            ELSE 0.6 + (coalesce(syn.occurrence_count, 0) * 0.05)
                        END,
                        syn.updated_at = datetime()
                    """
                    self._storage.query(synonym_query, {
                        "term": term,
                        "entity_id": chosen[0],
                    })
                except Exception as e:
                    logger.warning(f"Failed to learn synonym '{term}': {e}")

        return stats


class AgentReasoningProcessor:
    """
    Processes agent-driven events: table_selection, join_path, etc.

    These are low-confidence signals individually. Only after N consistent
    events (threshold) do they create graph updates.

    Individual agent events: NO graph update.
    N consistent agent events: weight 0.3.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
        consensus_threshold: int = DEFAULT_AGENT_CONSENSUS_THRESHOLD,
    ):
        self._storage = storage
        self._adjuster = adjuster
        self._consensus_threshold = consensus_threshold

    async def process_agent_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process an agent reasoning event.

        Checks if this event creates consensus with prior events
        (same entity pair chosen N times). If so, creates edges.

        Returns:
            Dict with processing statistics
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        event_type = event.get("event_type")
        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])

        if not chosen:
            return stats

        # Check for consensus on chosen->rejected pairs
        for chosen_id in chosen:
            for rejected_id in rejected:
                consensus_count = await self._check_consensus(
                    chosen_id, rejected_id, event_type
                )
                if consensus_count >= self._consensus_threshold:
                    # Create PREFERRED_OVER with agent_consensus evidence
                    try:
                        create_query = """
                        MATCH (c:Entity)
                        WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                        MATCH (r:Entity)
                        WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                        MERGE (c)-[rel:PREFERRED_OVER]->(r)
                        ON CREATE SET
                            rel.confidence = 0.5,
                            rel.evidence_type = 'agent_consensus',
                            rel.occurrence_count = $count,
                            rel.created_at = datetime(),
                            rel.source = 'reasoning_processor'
                        ON MATCH SET
                            rel.occurrence_count = $count,
                            rel.confidence = CASE
                                WHEN $count > 20 THEN 0.85
                                WHEN $count > 10 THEN 0.75
                                ELSE 0.5 + ($count * 0.02)
                            END,
                            rel.updated_at = datetime()
                        """
                        self._storage.query(create_query, {
                            "chosen_id": chosen_id,
                            "rejected_id": rejected_id,
                            "count": consensus_count,
                        })
                        stats["edges_created"] += 1
                    except Exception as e:
                        logger.warning(
                            f"Failed to create agent consensus PREFERRED_OVER: {e}"
                        )

        # Check for USED_WITH consensus (entities chosen together)
        if len(chosen) >= 2:
            await self._check_cooccurrence_consensus(chosen, event_type, stats)

        return stats

    async def _check_consensus(
        self, chosen_id: str, rejected_id: str, event_type: str
    ) -> int:
        """
        Count how many times chosen_id was preferred over rejected_id
        in events of the same type.
        """
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.event_type = $event_type
          AND $chosen_id IN re.chosen_entity_ids
          AND $rejected_id IN re.rejected_entity_ids
        RETURN count(re) AS consensus_count
        """
        try:
            results = self._storage.query(query, {
                "event_type": event_type,
                "chosen_id": chosen_id,
                "rejected_id": rejected_id,
            })
            return results[0].get("consensus_count", 0) if results else 0
        except Exception as e:
            logger.warning(f"Failed to check consensus: {e}")
            return 0

    async def _check_cooccurrence_consensus(
        self,
        entity_ids: List[str],
        event_type: str,
        stats: Dict[str, Any],
    ) -> None:
        """
        Check if pairs of entities are consistently chosen together.
        Creates USED_WITH edges when threshold is met.
        """
        for i in range(len(entity_ids)):
            for j in range(i + 1, len(entity_ids)):
                eid_a, eid_b = entity_ids[i], entity_ids[j]

                query = """
                MATCH (re:ReasoningEvent)
                WHERE re.event_type = $event_type
                  AND $eid_a IN re.chosen_entity_ids
                  AND $eid_b IN re.chosen_entity_ids
                RETURN count(re) AS co_count
                """
                try:
                    results = self._storage.query(query, {
                        "event_type": event_type,
                        "eid_a": eid_a,
                        "eid_b": eid_b,
                    })
                    co_count = results[0].get("co_count", 0) if results else 0
                except Exception:
                    co_count = 0

                if co_count >= self._consensus_threshold:
                    try:
                        create_query = """
                        MATCH (a:Entity)
                        WHERE a.id = $eid_a OR a.canonical_id = $eid_a
                        MATCH (b:Entity)
                        WHERE b.id = $eid_b OR b.canonical_id = $eid_b
                        MERGE (a)-[rel:USED_WITH]-(b)
                        ON CREATE SET
                            rel.confidence = 0.5,
                            rel.evidence_type = 'agent_co_occurrence',
                            rel.occurrence_count = $count,
                            rel.created_at = datetime(),
                            rel.source = 'reasoning_processor'
                        ON MATCH SET
                            rel.occurrence_count = $count,
                            rel.confidence = CASE
                                WHEN $count > 20 THEN 0.85
                                WHEN $count > 10 THEN 0.75
                                ELSE 0.5 + ($count * 0.02)
                            END,
                            rel.updated_at = datetime()
                        """
                        self._storage.query(create_query, {
                            "eid_a": eid_a,
                            "eid_b": eid_b,
                            "count": co_count,
                        })
                        stats["edges_created"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to create USED_WITH edge: {e}")


class OutcomeProcessor:
    """
    Processes outcome events (user_accepted = true/false).

    Retroactively boosts or reduces confidence on entities and
    relationships used in the session.

    Weight: 0.5 for both positive and negative outcomes.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
    ):
        self._storage = storage
        self._adjuster = adjuster

    async def process_outcome(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process an outcome event.

        Finds all entities referenced in the same session and adjusts
        their relationship confidence based on the outcome.
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        user_accepted = event.get("user_accepted")
        session_id = event.get("session_id")

        if user_accepted is None or not session_id:
            return stats

        signal = "positive" if user_accepted else "negative"

        # Find all relationships used in this session
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.session_id = $session_id
          AND re.relationship_ids_used IS NOT NULL
          AND size(re.relationship_ids_used) > 0
        UNWIND re.relationship_ids_used AS rel_id
        RETURN DISTINCT rel_id
        """
        try:
            results = self._storage.query(query, {"session_id": session_id})
        except Exception as e:
            logger.warning(f"Failed to find session relationships: {e}")
            return stats

        # For each relationship used in the session, adjust confidence
        for row in results:
            rel_id = row.get("rel_id")
            if not rel_id:
                continue

            # Parse relationship ID (format: "source_id->rel_type->target_id")
            parts = rel_id.split("->")
            if len(parts) == 3:
                source_id, rel_type, target_id = parts
                try:
                    await self._adjuster.adjust_relationship(
                        source_id=source_id,
                        target_id=target_id,
                        rel_type=rel_type,
                        signal=signal,
                        user_count=1,
                    )
                    stats["confidence_adjustments"] += 1
                except Exception as e:
                    logger.warning(f"Failed to adjust confidence for {rel_id}: {e}")

        return stats
```

## 23.2.3 — Wire Processing into Background Tasks

### Modify `knowledge_extraction/api/routers/reasoning.py`

Replace the `_process_events_background` function:

```python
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
```

### Add a trigger endpoint to the router

Add to `knowledge_extraction/api/routers/reasoning.py`:

```python
@router.post(
    "/process",
    summary="Trigger reasoning event processing",
    description="Manually trigger processing of pending reasoning events.",
)
async def trigger_processing(
    batch_size: int = Query(default=100, ge=1, le=1000),
    service: ReasoningService = Depends(get_reasoning_service),
):
    """Trigger on-demand processing of pending reasoning events."""
    from ...learning.reasoning_processor import ReasoningEventProcessor

    processor = ReasoningEventProcessor(service._storage)
    result = await processor.process_batch(batch_size=batch_size)
    return result
```

## 23.2.4 — File Inventory

| Action | File Path |
|--------|-----------|
| **Create** | `knowledge_extraction/learning/reasoning_processor.py` |
| **Modify** | `knowledge_extraction/api/routers/reasoning.py` — replace background task, add `/process` endpoint |
| **Create** | `tests/unit/test_reasoning_processor.py` |
| **Create** | `tests/unit/test_user_choice_processor.py` |
| **Create** | `tests/unit/test_agent_reasoning_processor.py` |

---

# PHASE 23.3: Session-Level Pattern Discovery

Extend existing `PatternDetector` to learn from reasoning event sessions.

## 23.3.1 — Extend Discovery Models

### Modify `knowledge_extraction/discovery/models.py`

Add `TOPICALLY_RELATED` to `DiscoveredRelationshipType`:

```python
class DiscoveredRelationshipType(Enum):
    # ... existing values ...

    # Topical co-occurrence (symmetric) — Phase 23
    # Entities that repeatedly appear together in reasoning sessions
    TOPICALLY_RELATED = "topically_related"
```

## 23.3.2 — Session Analyzer

### New file: `knowledge_extraction/learning/session_analyzer.py`

```python
"""
Session Analyzer for Reasoning Events.

Groups reasoning events by session, detects sequential patterns
(FOLLOWED_BY), topical clusters (TOPICALLY_RELATED), and extracts
query patterns.

Phase 23.3: Session-Level Pattern Discovery.
"""

import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from ..core.storage_adapter import GraphStorageAdapter
from .models import ReasoningConfig

logger = logging.getLogger(__name__)

DEFAULT_CONFIDENCE = 0.6


@dataclass
class SessionAnalysisResult:
    """Result of session-level pattern analysis."""

    sessions_analyzed: int = 0
    followed_by_created: int = 0
    topically_related_created: int = 0
    query_patterns_extracted: int = 0
    errors: List[str] = field(default_factory=list)


class SessionAnalyzer:
    """
    Analyzes reasoning event sessions to discover patterns.

    Works alongside the existing PatternDetector (which analyzes Feedback
    nodes). This class analyzes ReasoningEvent nodes.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        min_occurrences: int = 5,
        min_users: int = 2,
        session_window_minutes: int = 30,
    ):
        self._storage = storage
        self._min_occurrences = min_occurrences
        self._min_users = min_users
        self._session_window_minutes = session_window_minutes

    async def analyze_sessions(self) -> SessionAnalysisResult:
        """
        Run all session-level pattern detectors.

        Returns:
            SessionAnalysisResult with creation counts
        """
        result = SessionAnalysisResult()

        # Detect FOLLOWED_BY from reasoning event sequences
        followed_by = await self.detect_followed_by_from_reasoning()
        result.followed_by_created = followed_by

        # Detect TOPICALLY_RELATED clusters
        topically_related = await self.detect_topically_related()
        result.topically_related_created = topically_related

        # Extract query patterns
        query_patterns = await self.extract_query_patterns()
        result.query_patterns_extracted = query_patterns

        return result

    async def detect_followed_by_from_reasoning(self) -> int:
        """
        Detect FOLLOWED_BY patterns from reasoning event sessions.

        Finds entity pairs that are referenced in sequence within the
        same session (ordered by timestamp, within the session window).

        Returns:
            Number of FOLLOWED_BY edges created
        """
        query = """
        MATCH (re1:ReasoningEvent)-[:ABOUT]->(e1:Entity)
        WHERE re1.session_id IS NOT NULL
        WITH re1, e1
        MATCH (re2:ReasoningEvent)-[:ABOUT]->(e2:Entity)
        WHERE re2.session_id = re1.session_id
          AND re2.timestamp > re1.timestamp
          AND duration.between(re1.timestamp, re2.timestamp).minutes <= $window
          AND e1.id <> e2.id
        RETURN e1.id AS from_id, e2.id AS to_id,
               re1.user_id AS user_id,
               count(*) AS pair_count
        """
        try:
            results = self._storage.query(
                query, {"window": self._session_window_minutes}
            )
        except Exception as e:
            logger.warning(f"Failed to query reasoning sequential patterns: {e}")
            return 0

        if not results:
            return 0

        # Aggregate by entity pair
        pair_stats: Dict[Tuple[str, str], Dict] = defaultdict(
            lambda: {"count": 0, "users": set()}
        )
        for row in results:
            from_id = row.get("from_id")
            to_id = row.get("to_id")
            user_id = row.get("user_id")
            count = row.get("pair_count", 1)
            if from_id and to_id:
                key = (from_id, to_id)
                pair_stats[key]["count"] += count
                if user_id:
                    pair_stats[key]["users"].add(user_id)

        # Create FOLLOWED_BY edges for pairs meeting thresholds
        created = 0
        for (from_id, to_id), stats in pair_stats.items():
            if (
                stats["count"] >= self._min_occurrences
                and len(stats["users"]) >= self._min_users
            ):
                try:
                    create_query = """
                    MATCH (e1:Entity {id: $from_id})
                    MATCH (e2:Entity {id: $to_id})
                    MERGE (e1)-[r:FOLLOWED_BY]->(e2)
                    ON CREATE SET
                        r.confidence = $confidence,
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.created_at = datetime(),
                        r.source = 'session_analyzer'
                    ON MATCH SET
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "from_id": from_id,
                        "to_id": to_id,
                        "confidence": DEFAULT_CONFIDENCE,
                        "count": stats["count"],
                        "user_count": len(stats["users"]),
                    })
                    created += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create FOLLOWED_BY {from_id}->{to_id}: {e}"
                    )

        return created

    async def detect_topically_related(self) -> int:
        """
        Detect TOPICALLY_RELATED clusters from session co-occurrence.

        Entities that repeatedly appear in the same session (across
        multiple sessions and users) are topically related.

        Returns:
            Number of TOPICALLY_RELATED edges created
        """
        query = """
        MATCH (re1:ReasoningEvent)-[:ABOUT]->(e1:Entity)
        WHERE re1.session_id IS NOT NULL
        WITH re1.session_id AS sid, e1
        MATCH (re2:ReasoningEvent)-[:ABOUT]->(e2:Entity)
        WHERE re2.session_id = sid
          AND e1.id < e2.id
        WITH e1.id AS id_a, e2.id AS id_b,
             collect(DISTINCT sid) AS sessions,
             count(DISTINCT re2.user_id) AS user_count
        WHERE size(sessions) >= $min_occurrences
          AND user_count >= $min_users
        RETURN id_a, id_b, size(sessions) AS session_count, user_count
        """
        try:
            results = self._storage.query(query, {
                "min_occurrences": self._min_occurrences,
                "min_users": self._min_users,
            })
        except Exception as e:
            logger.warning(f"Failed to query topical clusters: {e}")
            return 0

        if not results:
            return 0

        created = 0
        for row in results:
            id_a = row.get("id_a")
            id_b = row.get("id_b")
            session_count = row.get("session_count", 0)
            user_count = row.get("user_count", 0)

            if not id_a or not id_b:
                continue

            # Confidence scales with evidence
            confidence = min(0.95, DEFAULT_CONFIDENCE + 0.05 * (session_count - self._min_occurrences))

            try:
                create_query = """
                MATCH (a:Entity {id: $id_a})
                MATCH (b:Entity {id: $id_b})
                MERGE (a)-[r:TOPICALLY_RELATED]-(b)
                ON CREATE SET
                    r.confidence = $confidence,
                    r.session_count = $session_count,
                    r.distinct_users = $user_count,
                    r.evidence_type = 'session_co_occurrence',
                    r.created_at = datetime(),
                    r.source = 'session_analyzer'
                ON MATCH SET
                    r.session_count = $session_count,
                    r.distinct_users = $user_count,
                    r.confidence = $confidence,
                    r.updated_at = datetime()
                """
                self._storage.query(create_query, {
                    "id_a": id_a,
                    "id_b": id_b,
                    "confidence": confidence,
                    "session_count": session_count,
                    "user_count": user_count,
                })
                created += 1
            except Exception as e:
                logger.warning(
                    f"Failed to create TOPICALLY_RELATED {id_a}<->{id_b}: {e}"
                )

        return created

    async def extract_query_patterns(self) -> int:
        """
        Extract keyword-to-entity mappings from reasoning event context snapshots.

        Parses context_snapshot JSON to find query text, then associates
        keywords with chosen entities.

        Returns:
            Number of query patterns extracted
        """
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.context_snapshot IS NOT NULL
          AND re.chosen_entity_ids IS NOT NULL
          AND size(re.chosen_entity_ids) > 0
        RETURN re.context_snapshot AS context_snapshot,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.user_role AS user_role,
               re.event_type AS event_type
        LIMIT 1000
        """
        try:
            results = self._storage.query(query, {})
        except Exception as e:
            logger.warning(f"Failed to query for pattern extraction: {e}")
            return 0

        if not results:
            return 0

        # Aggregate keyword -> entity mappings
        keyword_entity_counts: Dict[Tuple[str, str], int] = defaultdict(int)
        role_entity_counts: Dict[Tuple[str, str], int] = defaultdict(int)

        for row in results:
            ctx_raw = row.get("context_snapshot")
            if not ctx_raw:
                continue

            try:
                if isinstance(ctx_raw, str):
                    ctx = json.loads(ctx_raw)
                elif isinstance(ctx_raw, dict):
                    ctx = ctx_raw
                else:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue

            query_text = ctx.get("query", ctx.get("question", ""))
            if not query_text:
                continue

            chosen = row.get("chosen_entity_ids", [])
            user_role = row.get("user_role")

            # Extract simple keywords (words > 3 chars, lowercase)
            words = [
                w.strip(".,!?;:\"'()[]{}").lower()
                for w in query_text.split()
                if len(w.strip(".,!?;:\"'()[]{}")) > 3
            ]

            for word in words:
                for entity_id in chosen:
                    keyword_entity_counts[(word, entity_id)] += 1

            if user_role:
                for entity_id in chosen:
                    role_entity_counts[(user_role, entity_id)] += 1

        # Store patterns that meet threshold
        extracted = 0
        for (keyword, entity_id), count in keyword_entity_counts.items():
            if count >= self._min_occurrences:
                try:
                    store_query = """
                    MERGE (qp:QueryPattern {keyword: $keyword, entity_id: $entity_id})
                    ON CREATE SET
                        qp.occurrence_count = $count,
                        qp.created_at = datetime(),
                        qp.source = 'session_analyzer'
                    ON MATCH SET
                        qp.occurrence_count = $count,
                        qp.updated_at = datetime()
                    """
                    self._storage.query(store_query, {
                        "keyword": keyword,
                        "entity_id": entity_id,
                        "count": count,
                    })
                    extracted += 1
                except Exception as e:
                    logger.warning(f"Failed to store query pattern: {e}")

        return extracted
```

## 23.3.3 — Wire Session Analyzer into Processing

### Modify `knowledge_extraction/api/routers/reasoning.py`

Add session analysis to the `/process` endpoint:

```python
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
```

## 23.3.4 — File Inventory

| Action | File Path |
|--------|-----------|
| **Create** | `knowledge_extraction/learning/session_analyzer.py` |
| **Modify** | `knowledge_extraction/discovery/models.py` — add `TOPICALLY_RELATED` to enum |
| **Modify** | `knowledge_extraction/api/routers/reasoning.py` — update `/process` endpoint |
| **Create** | `tests/unit/test_session_analyzer.py` |

---

# PHASE 23.4: Adaptive Personalization

Evolve personalization from hardcoded rules to data-driven profiles.

## 23.4.1 — Adaptive Weighting Formula

The `RoleRelevanceScore.calculate_total()` method currently uses fixed weights:
- name_pattern_score: 0.4
- domain_match_score: 0.3
- user_preference_score: 0.3

Phase 23.4 makes the preference weight adaptive:

```
preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))
name_weight = (1.0 - preference_weight) * 0.571    # proportional to original 0.4/0.7
domain_weight = (1.0 - preference_weight) * 0.429   # proportional to original 0.3/0.7

// With 0 feedback: weights = (0.4, 0.3, 0.3) — same as today
// With 1 feedback:  pref=0.35, name=0.37, domain=0.28
// With 7 feedback:  pref=0.45, name=0.31, domain=0.24
// With 31 feedback: pref=0.55, name=0.26, domain=0.19
// With 127 feedback: pref=0.65, name=0.20, domain=0.15
// With 255+ feedback: pref=0.70, name=0.17, domain=0.13
```

## 23.4.2 — Modify RoleRelevanceScore

### Modify `knowledge_extraction/personalization/models.py`

Replace the `calculate_total` method on `RoleRelevanceScore`:

```python
import math


@dataclass
class RoleRelevanceScore:
    """Score indicating how relevant an entity is to a specific role."""

    entity_id: str
    role: RoleType
    name_pattern_score: float = 0.0
    domain_match_score: float = 0.0
    user_preference_score: float = 0.0
    total_score: float = 0.0
    feedback_count: int = 0  # NEW: number of feedback/reasoning events for this user

    def calculate_total(self) -> float:
        """
        Calculate weighted total score with adaptive weighting.

        With 0 feedback, uses original 40/30/30 weights.
        As feedback_count grows, preference_weight increases toward 0.7,
        making learned preferences dominate over hardcoded patterns.

        Formula:
            preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))
            remaining = 1.0 - preference_weight
            name_weight = remaining * (4/7)  # proportional to original 0.4 out of 0.7
            domain_weight = remaining * (3/7)  # proportional to original 0.3 out of 0.7
        """
        preference_weight = min(0.7, 0.3 + 0.05 * math.log2(self.feedback_count + 1))
        remaining = 1.0 - preference_weight
        name_weight = remaining * (4.0 / 7.0)
        domain_weight = remaining * (3.0 / 7.0)

        self.total_score = (
            name_weight * self.name_pattern_score
            + domain_weight * self.domain_match_score
            + preference_weight * self.user_preference_score
        )
        return self.total_score
```

Add `import math` to the top of the file.

### Extend UserProfile

Add concept affinity fields to `UserProfile`:

```python
@dataclass
class UserProfile:
    """A user profile stored in Neo4j."""

    user_id: str
    role: Optional[RoleType] = None
    department: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_active: datetime = field(default_factory=datetime.utcnow)
    query_count: int = 0
    preferred_entity_ids: List[str] = field(default_factory=list)
    # Phase 23.4 additions:
    concept_affinities: Dict[str, float] = field(default_factory=dict)  # concept -> weight
    feedback_count: int = 0  # total reasoning events for adaptive weighting
    learned_role: Optional[str] = None  # role inferred from behavior (may differ from assigned)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": f"user:{self.user_id}",
            "user_id": self.user_id,
            "role": self.role.value if self.role else None,
            "department": self.department,
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
            "query_count": self.query_count,
            "feedback_count": self.feedback_count,
            "learned_role": self.learned_role,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        return cls(
            user_id=data["user_id"],
            role=RoleType.from_string(data["role"]) if data.get("role") else None,
            department=data.get("department"),
            created_at=(
                datetime.fromisoformat(str(data["created_at"]))
                if data.get("created_at")
                else datetime.utcnow()
            ),
            last_active=(
                datetime.fromisoformat(str(data["last_active"]))
                if data.get("last_active")
                else datetime.utcnow()
            ),
            query_count=data.get("query_count", 0),
            feedback_count=data.get("feedback_count", 0),
            learned_role=data.get("learned_role"),
        )
```

## 23.4.3 — Modify RoleScorer for Adaptive Weighting

### Modify `knowledge_extraction/personalization/role_scorer.py`

Update `score_entities` to pass feedback_count to RoleRelevanceScore:

```python
def score_entities(
    self,
    entity_ids: List[str],
    role: RoleType,
    user_id: Optional[str] = None,
) -> List[RoleRelevanceScore]:
    if not entity_ids:
        return []

    scores = []
    entity_data = self._fetch_entity_data(entity_ids)
    preferences = self._fetch_user_preferences(user_id) if user_id else {}
    feedback_count = self._fetch_user_feedback_count(user_id) if user_id else 0

    for entity_id in entity_ids:
        data = entity_data.get(entity_id, {})
        score = RoleRelevanceScore(
            entity_id=entity_id,
            role=role,
            feedback_count=feedback_count,
        )

        score.name_pattern_score = self._score_name_patterns(
            data.get("name", ""), role
        )
        score.domain_match_score = self._score_domain_match(data, role)
        score.user_preference_score = preferences.get(entity_id, 0.0)

        score.calculate_total()
        scores.append(score)

    return scores
```

Add the new helper method:

```python
def _fetch_user_feedback_count(self, user_id: str) -> int:
    """
    Fetch the total number of reasoning events for a user.

    Used to determine adaptive weighting: more events = heavier
    preference weight in RoleRelevanceScore.
    """
    query = """
    MATCH (re:ReasoningEvent)
    WHERE re.user_id = $user_id
    RETURN count(re) AS feedback_count
    """
    try:
        results = self._storage.query(query, {"user_id": user_id})
        return results[0].get("feedback_count", 0) if results else 0
    except Exception:
        return 0
```

## 23.4.4 — Concept Affinity Edges

### New Neo4j operations in ReasoningEventProcessor

Add to `knowledge_extraction/learning/reasoning_processor.py`, in the `ReasoningEventProcessor.process_batch` method, after the user preference update block:

```python
# Update concept affinities if context contains query text
context_snapshot = event.get("context_snapshot")
if isinstance(context_snapshot, str):
    try:
        context_snapshot = json.loads(context_snapshot)
    except (json.JSONDecodeError, TypeError):
        context_snapshot = {}

if user_id and chosen and context_snapshot:
    query_text = context_snapshot.get("query", context_snapshot.get("question", ""))
    if query_text:
        concepts = [
            w.strip(".,!?;:\"'()[]{}").lower()
            for w in query_text.split()
            if len(w.strip(".,!?;:\"'()[]{}")) > 3
        ]
        for concept in concepts[:10]:  # Limit to top 10 words
            for entity_id in chosen[:5]:  # Limit to top 5 entities
                try:
                    affinity_query = """
                    MATCH (u:Entity {id: $user_id})
                    MATCH (e:Entity)
                    WHERE e.id = $entity_id OR e.canonical_id = $entity_id
                    MERGE (u)-[r:CONCEPT_AFFINITY {concept: $concept}]->(e)
                    ON CREATE SET
                        r.weight = 0.5,
                        r.occurrence_count = 1,
                        r.created_at = datetime()
                    ON MATCH SET
                        r.occurrence_count = coalesce(r.occurrence_count, 0) + 1,
                        r.weight = CASE
                            WHEN r.occurrence_count > 10 THEN 0.95
                            WHEN r.occurrence_count > 5 THEN 0.85
                            ELSE 0.5 + (coalesce(r.occurrence_count, 0) * 0.05)
                        END,
                        r.updated_at = datetime()
                    """
                    self._storage.query(affinity_query, {
                        "user_id": f"user:{user_id}",
                        "entity_id": entity_id,
                        "concept": concept,
                    })
                except Exception as e:
                    logger.debug(f"Failed to update concept affinity: {e}")
```

## 23.4.5 — Personalization Profile API

### New file: `knowledge_extraction/api/routers/personalization.py`

```python
"""
Personalization API Router.

Endpoints for querying learned user profiles and role data.

Phase 23.4: Adaptive Personalization.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, ConfigDict
from typing import Any, Dict, List, Optional

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...personalization.preferences import UserPreferenceStore

router = APIRouter(
    prefix="/personalization",
    tags=["personalization"],
)


class UserProfileResponse(BaseModel):
    """Learned user profile."""

    user_id: str = Field(description="User identifier")
    role: Optional[str] = Field(default=None, description="Assigned role")
    learned_role: Optional[str] = Field(default=None, description="Role inferred from behavior")
    feedback_count: int = Field(default=0, description="Total reasoning events")
    query_count: int = Field(default=0, description="Total queries")
    top_entities: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Most preferred entities with scores"
    )
    concept_affinities: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Learned concept-entity associations"
    )
    adaptive_weights: Dict[str, float] = Field(
        default_factory=dict,
        description="Current adaptive weighting for role scoring"
    )

    model_config = ConfigDict(extra="forbid")


@router.get(
    "/profile/{user_id}",
    response_model=UserProfileResponse,
    summary="Get learned user profile",
)
async def get_user_profile(
    user_id: str,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Return learned profile for a user."""
    import math

    pref_store = UserPreferenceStore(storage)
    user = pref_store.get_user(user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    # Get top preferred entities
    top_entities = pref_store.get_user_preferences(user_id, limit=20)

    # Get feedback count from reasoning events
    feedback_query = """
    MATCH (re:ReasoningEvent)
    WHERE re.user_id = $user_id
    RETURN count(re) AS feedback_count
    """
    try:
        fb_results = storage.query(feedback_query, {"user_id": user_id})
        feedback_count = fb_results[0].get("feedback_count", 0) if fb_results else 0
    except Exception:
        feedback_count = 0

    # Get concept affinities
    affinity_query = """
    MATCH (u:Entity {id: $user_node_id})-[r:CONCEPT_AFFINITY]->(e:Entity)
    RETURN r.concept AS concept,
           e.id AS entity_id,
           e.name AS entity_name,
           r.weight AS weight,
           r.occurrence_count AS count
    ORDER BY r.weight DESC
    LIMIT 30
    """
    try:
        affinities = storage.query(affinity_query, {"user_node_id": f"user:{user_id}"})
    except Exception:
        affinities = []

    # Calculate adaptive weights
    preference_weight = min(0.7, 0.3 + 0.05 * math.log2(feedback_count + 1))
    remaining = 1.0 - preference_weight
    name_weight = remaining * (4.0 / 7.0)
    domain_weight = remaining * (3.0 / 7.0)

    return UserProfileResponse(
        user_id=user_id,
        role=user.role.value if user.role else None,
        learned_role=getattr(user, "learned_role", None),
        feedback_count=feedback_count,
        query_count=user.query_count,
        top_entities=top_entities,
        concept_affinities=[
            {
                "concept": a.get("concept"),
                "entity_id": a.get("entity_id"),
                "entity_name": a.get("entity_name"),
                "weight": a.get("weight", 0.0),
                "count": a.get("count", 0),
            }
            for a in affinities
        ],
        adaptive_weights={
            "name_pattern": round(name_weight, 4),
            "domain_match": round(domain_weight, 4),
            "user_preference": round(preference_weight, 4),
            "feedback_count": feedback_count,
        },
    )
```

## 23.4.6 — Wiring

### Modify `knowledge_extraction/api/routers/__init__.py`

```python
from .personalization import router as personalization_router

# Add to __all__:
"personalization_router",
```

### Modify `knowledge_extraction/api/main.py`

```python
from .routers import (
    # ... existing imports ...
    personalization_router,
)

# Add router registration:
app.include_router(personalization_router, prefix=API_V1_PREFIX)

# Add to root endpoint endpoints dict:
"personalization": f"{API_V1_PREFIX}/personalization",
```

## 23.4.7 — File Inventory

| Action | File Path |
|--------|-----------|
| **Create** | `knowledge_extraction/api/routers/personalization.py` |
| **Modify** | `knowledge_extraction/personalization/models.py` — add `math` import, add `feedback_count`, `concept_affinities`, `learned_role` to `UserProfile`, rewrite `calculate_total` on `RoleRelevanceScore` |
| **Modify** | `knowledge_extraction/personalization/role_scorer.py` — add `_fetch_user_feedback_count`, pass `feedback_count` to `RoleRelevanceScore` |
| **Modify** | `knowledge_extraction/learning/reasoning_processor.py` — add concept affinity edge creation |
| **Modify** | `knowledge_extraction/api/routers/__init__.py` — add `personalization_router` |
| **Modify** | `knowledge_extraction/api/main.py` — register personalization router |
| **Create** | `tests/unit/test_adaptive_weighting.py` |
| **Create** | `tests/unit/test_personalization_api.py` |

---

# PHASE 23.5: Agent Instrumentation (NL2SQL)

Wire NL2SQL service to emit reasoning events via fire-and-forget HTTP.

## 23.5.1 — Extend GraphAPIClient

### Modify `nl2sql_service/api/dependencies.py`

Add the `emit_reasoning_events` method to `GraphAPIClient`:

```python
class GraphAPIClient:
    """
    Client for calling the Knowledge Graph API.

    Wraps HTTP calls to the existing graph exploration API.
    """

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client = None
        self._reasoning_enabled = True  # Can be disabled via env var

    async def initialize(self):
        """Initialize async HTTP client."""
        import httpx
        import os
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout
        )
        # Check if reasoning event emission is disabled
        self._reasoning_enabled = os.environ.get(
            "REASONING_EVENTS_ENABLED", "true"
        ).lower() != "false"

    # ... existing methods unchanged ...

    async def emit_reasoning_events(
        self, events: list[dict]
    ) -> None:
        """
        Fire-and-forget: emit reasoning events to the Graph API.

        Uses a short timeout (2s) and catches all exceptions.
        The NL2SQL service must never fail or slow down because
        of reasoning event emission.

        Args:
            events: List of reasoning event dicts
        """
        if not self._reasoning_enabled or not events:
            return

        import httpx
        import logging
        logger = logging.getLogger(__name__)

        try:
            # Use a dedicated short-timeout client for fire-and-forget
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=2.0
            ) as client:
                response = await client.post(
                    "/api/v1/reasoning/events",
                    json={"events": events},
                )
                if response.status_code not in (200, 201):
                    logger.debug(
                        f"Reasoning event emission returned {response.status_code}"
                    )
        except httpx.TimeoutException:
            logger.debug("Reasoning event emission timed out (non-blocking)")
        except Exception as e:
            logger.debug(f"Reasoning event emission failed (non-blocking): {e}")
```

## 23.5.2 — Reasoning Event Emission Helper

### New file: `nl2sql_service/api/reasoning_emitter.py`

```python
"""
Reasoning Event Emission Helper.

Provides a simple interface for NL2SQL pipeline stages to emit
reasoning events. All emissions are fire-and-forget.

Phase 23.5: Agent Instrumentation.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def build_reasoning_event(
    event_type: str,
    chosen_entity_ids: List[str] = None,
    rejected_entity_ids: List[str] = None,
    relationship_ids_used: List[str] = None,
    confidence: float = 0.5,
    rationale: str = None,
    context_snapshot: Dict[str, Any] = None,
    session_id: str = None,
    user_id: str = None,
    user_role: str = None,
    user_accepted: bool = None,
    user_correction: str = None,
) -> Dict[str, Any]:
    """
    Build a reasoning event dict ready for emission.

    Args:
        event_type: One of the 9 valid event types
        chosen_entity_ids: Entity IDs selected
        rejected_entity_ids: Entity IDs not selected
        relationship_ids_used: Relationship IDs traversed
        confidence: Agent's self-assessed confidence
        rationale: Human-readable reasoning
        context_snapshot: Agent-specific context
        session_id: Session grouping ID
        user_id: User identifier
        user_role: User role string
        user_accepted: Outcome acceptance flag
        user_correction: User's correction text

    Returns:
        Dict ready to POST to /api/v1/reasoning/events
    """
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "agent_id": "nl2sql_v1",
        "timestamp": datetime.utcnow().isoformat(),
        "session_id": session_id,
        "user_id": user_id,
        "user_role": user_role,
        "chosen_entity_ids": chosen_entity_ids or [],
        "rejected_entity_ids": rejected_entity_ids or [],
        "relationship_ids_used": relationship_ids_used or [],
        "rationale": rationale,
        "confidence": confidence,
        "context_snapshot": context_snapshot or {},
        "user_accepted": user_accepted,
        "user_correction": user_correction,
    }


async def emit_events(
    graph_client,
    events: List[Dict[str, Any]],
) -> None:
    """
    Fire-and-forget emit reasoning events via GraphAPIClient.

    Args:
        graph_client: GraphAPIClient instance
        events: List of reasoning event dicts
    """
    if not events:
        return
    try:
        await graph_client.emit_reasoning_events(events)
    except Exception as e:
        # Never propagate — fire and forget
        logger.debug(f"Failed to emit reasoning events: {e}")
```

## 23.5.3 — Instrument NL2SQL Pipeline

### Modify `nl2sql_service/api/routers/pipeline.py`

Add event emission after each stage. The key change is to collect events during pipeline execution and emit them as a batch at the end.

Add after imports:

```python
from ..reasoning_emitter import build_reasoning_event, emit_events
from ..dependencies import get_graph_api_client
```

Modify the `run_pipeline` function body. After Stage 2 (Traverse), add:

```python
    # Emit reasoning events (fire-and-forget)
    reasoning_events = []

    # Stage 2 event: table_selection
    if traverse_result.tables_found:
        reasoning_events.append(build_reasoning_event(
            event_type="table_selection",
            chosen_entity_ids=[t.id for t in traverse_result.tables_found],
            confidence=max(
                (t.relevance_score for t in traverse_result.tables_found),
                default=0.5,
            ),
            rationale=f"Selected {len(traverse_result.tables_found)} tables for '{request.question}'",
            context_snapshot={
                "question": request.question,
                "concepts": [c.text for c in parse_result.concepts] if parse_result.concepts else [],
            },
            session_id=request.session_id,
            user_id=request.user_id,
        ))

    # Stage 2 event: join_path (if joins found)
    if traverse_result.join_paths:
        reasoning_events.append(build_reasoning_event(
            event_type="join_path",
            chosen_entity_ids=[
                table_id
                for jp in traverse_result.join_paths
                for table_id in jp.tables
            ],
            confidence=max(
                (jp.confidence for jp in traverse_result.join_paths),
                default=0.5,
            ),
            rationale=f"Found {len(traverse_result.join_paths)} join paths",
            context_snapshot={"question": request.question},
            session_id=request.session_id,
            user_id=request.user_id,
        ))
```

After Stage 5 (Validate), before the final return, add:

```python
    # Stage 5 event: outcome
    if validate_result is not None:
        reasoning_events.append(build_reasoning_event(
            event_type="outcome",
            chosen_entity_ids=[t.id for t in traverse_result.tables_found] if traverse_result.tables_found else [],
            confidence=generate_result.confidence or 0.5,
            user_accepted=validate_result.is_valid if hasattr(validate_result, 'is_valid') else True,
            context_snapshot={"question": request.question},
            session_id=request.session_id,
            user_id=request.user_id,
        ))

    # Fire-and-forget emit all collected events
    try:
        graph_client = get_graph_api_client()
        await emit_events(graph_client, reasoning_events)
    except Exception:
        pass  # Never block the pipeline response
```

## 23.5.4 — Implement NL2SQL Feedback Endpoint

### Modify `nl2sql_service/api/routers/feedback.py`

Replace the stubbed `submit_feedback` function body to emit real reasoning events:

```python
@router.post("", response_model=FeedbackResponse)
async def submit_feedback(
    request: FeedbackRequest,
) -> FeedbackResponse:
    """Submit feedback on a generated SQL query."""
    import uuid
    from ..reasoning_emitter import build_reasoning_event, emit_events
    from ..dependencies import get_graph_api_client

    feedback_id = f"fb_{uuid.uuid4().hex[:12]}"
    received_at = datetime.utcnow().isoformat()

    # Determine impact
    if request.corrected_sql:
        impact = "SQL correction recorded - will improve future generation for similar queries"
    elif request.score == 1:
        impact = "Positive feedback recorded - this pattern will be reinforced"
    elif request.score == -1:
        impact = "Negative feedback recorded - will investigate and improve"
    else:
        impact = "Neutral feedback recorded"

    # Emit reasoning events to Graph API
    events = []

    if request.corrected_sql:
        events.append(build_reasoning_event(
            event_type="query_correction",
            user_correction=request.corrected_sql,
            confidence=0.0,
            rationale=request.comment or "User corrected SQL",
            context_snapshot={
                "request_id": request.request_id,
                "original_score": request.score,
            },
        ))

    if request.score != 0:
        events.append(build_reasoning_event(
            event_type="outcome",
            user_accepted=request.score > 0,
            confidence=abs(request.score),
            rationale=request.comment,
            context_snapshot={"request_id": request.request_id},
        ))

    # Fire-and-forget
    try:
        graph_client = get_graph_api_client()
        await emit_events(graph_client, events)
    except Exception:
        pass

    return FeedbackResponse(
        feedback_id=feedback_id,
        request_id=request.request_id,
        received_at=received_at,
        impact=impact,
    )
```

## 23.5.5 — Environment Variable Configuration

The reasoning event emission is controlled by the environment variable `REASONING_EVENTS_ENABLED`. Set to `"false"` to disable.

```bash
# In .env or environment:
REASONING_EVENTS_ENABLED=true    # default, emit events
REASONING_EVENTS_ENABLED=false   # disable event emission
```

## 23.5.6 — File Inventory

| Action | File Path |
|--------|-----------|
| **Create** | `nl2sql_service/api/reasoning_emitter.py` |
| **Modify** | `nl2sql_service/api/dependencies.py` — add `emit_reasoning_events` to `GraphAPIClient`, add `_reasoning_enabled` flag |
| **Modify** | `nl2sql_service/api/routers/pipeline.py` — add event collection and emission |
| **Modify** | `nl2sql_service/api/routers/feedback.py` — implement real feedback with reasoning event emission |
| **Create** | `tests/unit/test_reasoning_emitter.py` |
| **Create** | `tests/unit/test_nl2sql_instrumentation.py` |

---

# Complete File Inventory (All Sub-Phases)

## New Files

| File Path | Sub-Phase | Purpose |
|-----------|-----------|---------|
| `knowledge_extraction/api/models/reasoning.py` | 23.1 | Pydantic request/response models for reasoning API |
| `knowledge_extraction/api/services/reasoning_service.py` | 23.1 | Service layer for reasoning event CRUD |
| `knowledge_extraction/api/routers/reasoning.py` | 23.1 | FastAPI router for reasoning endpoints |
| `knowledge_extraction/learning/reasoning_processor.py` | 23.2 | Event processing pipeline (UserChoice, AgentReasoning, Outcome) |
| `knowledge_extraction/learning/session_analyzer.py` | 23.3 | Session pattern detection (FOLLOWED_BY, TOPICALLY_RELATED) |
| `knowledge_extraction/api/routers/personalization.py` | 23.4 | Personalization profile API |
| `nl2sql_service/api/reasoning_emitter.py` | 23.5 | Fire-and-forget event emission helper |
| `tests/unit/test_reasoning_models.py` | 23.1 | Unit tests for reasoning data models |
| `tests/unit/test_reasoning_service.py` | 23.1 | Unit tests for reasoning service |
| `tests/e2e/test_reasoning_api.py` | 23.1 | E2E tests for reasoning API endpoints |
| `tests/unit/test_reasoning_processor.py` | 23.2 | Unit tests for event processor |
| `tests/unit/test_user_choice_processor.py` | 23.2 | Unit tests for user choice processing |
| `tests/unit/test_agent_reasoning_processor.py` | 23.2 | Unit tests for agent reasoning processing |
| `tests/unit/test_session_analyzer.py` | 23.3 | Unit tests for session analyzer |
| `tests/unit/test_adaptive_weighting.py` | 23.4 | Unit tests for adaptive weighting formula |
| `tests/unit/test_personalization_api.py` | 23.4 | Unit tests for personalization endpoints |
| `tests/unit/test_reasoning_emitter.py` | 23.5 | Unit tests for NL2SQL emission helper |
| `tests/unit/test_nl2sql_instrumentation.py` | 23.5 | Unit tests for pipeline instrumentation |

## Modified Files

| File Path | Sub-Phase | What Changes |
|-----------|-----------|-------------|
| `knowledge_extraction/learning/models.py` | 23.1 | Add `ReasoningEventType`, `ProcessingStatus`, `ReasoningEvent`, `ReasoningEventBatchResult`, `ReasoningConfig` |
| `knowledge_extraction/learning/__init__.py` | 23.1 | Export new models |
| `knowledge_extraction/api/dependencies.py` | 23.1 | Add `get_reasoning_service` function |
| `knowledge_extraction/api/routers/__init__.py` | 23.1, 23.4 | Import and export `reasoning_router`, `personalization_router` |
| `knowledge_extraction/api/main.py` | 23.1, 23.4 | Register `reasoning_router` and `personalization_router`, add to endpoints dict |
| `knowledge_extraction/discovery/models.py` | 23.3 | Add `TOPICALLY_RELATED` to `DiscoveredRelationshipType` enum |
| `knowledge_extraction/personalization/models.py` | 23.4 | Add `math` import, add `feedback_count`/`concept_affinities`/`learned_role` to `UserProfile`, rewrite `RoleRelevanceScore.calculate_total` |
| `knowledge_extraction/personalization/role_scorer.py` | 23.4 | Add `_fetch_user_feedback_count`, pass `feedback_count` to scores |
| `nl2sql_service/api/dependencies.py` | 23.5 | Add `emit_reasoning_events` and `_reasoning_enabled` to `GraphAPIClient` |
| `nl2sql_service/api/routers/pipeline.py` | 23.5 | Add event collection and batch emission after pipeline stages |
| `nl2sql_service/api/routers/feedback.py` | 23.5 | Implement real feedback with reasoning event emission |

---

# Verification Steps

## Phase 23.1

1. Start Neo4j and API
2. POST a batch of events to `/api/v1/reasoning/events`
3. Verify 201 response with correct accepted/skipped counts
4. POST the same batch again — verify all are `duplicates_skipped`
5. GET `/api/v1/reasoning/stats` — verify counts match
6. GET `/api/v1/reasoning/events` — verify events appear in list
7. Verify `:ReasoningEvent` nodes exist in Neo4j with `:ABOUT` edges

## Phase 23.2

1. POST correction events with chosen/rejected entity IDs that exist in the graph
2. POST `/api/v1/reasoning/process` to trigger processing
3. Verify `PREFERRED_OVER` edges created between chosen and rejected entities
4. POST 5+ agent `table_selection` events with the same chosen/rejected pair
5. Trigger processing — verify `PREFERRED_OVER` with `agent_consensus` evidence
6. POST outcome events — verify confidence adjustments on related relationships

## Phase 23.3

1. POST events with the same `session_id` referencing different entities
2. POST events across multiple sessions with overlapping entities
3. Trigger processing with `include_session_analysis=true`
4. Verify `FOLLOWED_BY` edges for sequential patterns meeting thresholds
5. Verify `TOPICALLY_RELATED` edges for session co-occurrence patterns

## Phase 23.4

1. GET `/api/v1/personalization/profile/{user_id}` for a user with 0 events
2. Verify adaptive_weights show 0.4/0.3/0.3 (original weights)
3. POST 30+ reasoning events for the user
4. Re-check profile — verify preference weight has increased
5. Verify `CONCEPT_AFFINITY` edges exist from user to entities

## Phase 23.5

1. Run NL2SQL pipeline with `REASONING_EVENTS_ENABLED=true`
2. Verify reasoning events appear in `/api/v1/reasoning/events`
3. Submit feedback via NL2SQL `/feedback` endpoint
4. Verify `query_correction` and `outcome` events appear
5. Set `REASONING_EVENTS_ENABLED=false` and re-run — verify no events emitted
6. With Graph API stopped, verify NL2SQL still functions normally

---

# Common Pitfalls

1. **Neo4j RelationshipType gotcha**: `PREFERRED_OVER`, `USED_WITH`, `FOLLOWED_BY`, and `TOPICALLY_RELATED` are created directly via Cypher MERGE (not through the RelationshipType enum). This avoids the backtick-escaping issue. When querying these edges, use `MATCH ()-[r:PREFERRED_OVER]->()` directly since they were created with literal type names.

2. **`storage.query()` is synchronous**: The `Neo4jAdapter.query()` method is synchronous. The async methods in services/processors call it directly (not via `await`). The `FeedbackService` and `ReasoningService` both follow this pattern.

3. **User node ID format**: User nodes use `id: "user:{user_id}"` (with `user:` prefix). The `UserPreferenceStore` and `RoleScorer` both use this convention. The `CONCEPT_AFFINITY` query must match this.

4. **Pydantic `model_config = {"extra": "forbid"}`**: All new API models must include this. Missing it will allow unexpected fields through validation.

5. **Fire-and-forget timeout**: The NL2SQL `emit_reasoning_events` uses a 2-second timeout with a separate `httpx.AsyncClient` instance. Do not reuse the main client (which has a 30s timeout).

6. **Background task references**: `BackgroundTasks.add_task` receives a callable and its arguments. The callable must not be a coroutine that has already been awaited. Pass the async function and its arguments separately.

7. **Adaptive weighting with 0 feedback**: `math.log2(0 + 1) = 0.0`, so `preference_weight = min(0.7, 0.3 + 0.0) = 0.3`. This gives exactly 0.4/0.3/0.3 — identical to current behavior. Verified.

8. **TOPICALLY_RELATED is undirected**: Use `MERGE (a)-[r:TOPICALLY_RELATED]-(b)` (no arrow direction) so that the edge is bidirectional.

9. **context_snapshot is stored as JSON string**: In Neo4j, `context_snapshot` is a JSON string. When reading it back, parse it with `json.loads()`. The `ReasoningEvent.from_dict` classmethod handles this.

10. **Circular import prevention**: `reasoning_processor.py` imports from `learning.models` and `personalization.preferences` but NOT from `api/`. The `api/routers/reasoning.py` imports the processor lazily inside function bodies (using local import) to avoid circular dependencies between `api/` and `learning/`.

---

*Created: 2026-02-08*
*Phase: 23 Implementation TDD*
*For: Phase 23 Coding Agent*
