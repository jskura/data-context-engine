"""
Data Models for the Adaptive Learning System.

This module defines the data structures for pattern tracking,
user feedback, and A/B experiments.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, Field


# =============================================================================
# Pattern Tracking Models
# =============================================================================

@dataclass
class TraversalRecord:
    """Record of a single graph traversal."""

    traversal_id: str
    timestamp: datetime
    user_id: Optional[str]

    # Path information
    source_id: str
    target_id: Optional[str]
    path: List[str]  # Entity IDs in traversal order
    relationship_types: List[str]

    # Outcome
    success: bool
    latency_ms: int
    nodes_explored: int

    # Context
    query_text: Optional[str] = None
    user_role: Optional[str] = None
    session_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "traversal_id": self.traversal_id,
            "timestamp": self.timestamp.isoformat(),
            "user_id": self.user_id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "path": self.path,
            "relationship_types": self.relationship_types,
            "success": self.success,
            "latency_ms": self.latency_ms,
            "nodes_explored": self.nodes_explored,
            "query_text": self.query_text,
            "user_role": self.user_role,
            "session_id": self.session_id,
        }


@dataclass
class PathPattern:
    """A frequently used path pattern."""

    pattern_id: str
    path_signature: str  # Hash of entity types + relationship types

    # Path structure
    entity_types: List[str]  # e.g., ["GlossaryTerm", "Metric", "Table"]
    relationship_types: List[str]  # e.g., ["IMPLEMENTS", "MATERIALIZES"]

    # Usage statistics
    usage_count: int = 0
    success_count: int = 0
    avg_latency_ms: float = 0.0

    # Example instances
    example_paths: List[List[str]] = field(default_factory=list)

    # Timing
    first_seen: datetime = field(default_factory=datetime.utcnow)
    last_seen: datetime = field(default_factory=datetime.utcnow)

    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        return self.success_count / self.usage_count if self.usage_count > 0 else 0.0


@dataclass
class QueryPattern:
    """A pattern extracted from user queries."""

    pattern_id: str

    # Pattern components
    keywords: List[str]  # Key terms from query
    entity_types_requested: List[str]  # Types of entities involved
    typical_tables: List[str]  # Tables commonly used
    typical_joins: List[Tuple[str, str]]  # (table_a, table_b) pairs

    # Statistics
    query_count: int = 0
    user_count: int = 0  # Distinct users
    avg_latency_ms: float = 0.0
    success_rate: float = 0.0

    # User distribution
    roles_distribution: Dict[str, int] = field(default_factory=dict)

    # Timing
    first_seen: datetime = field(default_factory=datetime.utcnow)
    last_seen: datetime = field(default_factory=datetime.utcnow)


@dataclass
class HotPathStats:
    """Statistics for hot (frequently used) paths."""

    total_traversals: int
    unique_patterns: int
    hot_path_count: int  # Patterns exceeding threshold
    hot_path_coverage: float  # % of traversals covered by hot paths

    top_patterns: List[PathPattern]
    avg_hot_path_latency_ms: float
    avg_cold_path_latency_ms: float

    optimization_recommendations: List[str] = field(default_factory=list)


# =============================================================================
# Feedback Models
# =============================================================================

class FeedbackType(str, Enum):
    """Type of user feedback."""

    DISAMBIGUATION_CHOICE = "disambiguation_choice"
    QUERY_CORRECTION = "query_correction"
    PATH_PREFERENCE = "path_preference"
    RESULT_RATING = "result_rating"
    EXPLICIT_FEEDBACK = "explicit_feedback"


@dataclass
class FeedbackRecord:
    """Base record for all feedback types."""

    feedback_id: str
    feedback_type: FeedbackType
    timestamp: datetime
    user_id: Optional[str]
    session_id: Optional[str]

    # What was being done when feedback given
    context: Dict[str, Any] = field(default_factory=dict)

    # Feedback value
    value: Any = None
    notes: Optional[str] = None


@dataclass
class DisambiguationChoice:
    """Record of a user's disambiguation choice."""

    feedback_id: str
    timestamp: datetime
    user_id: Optional[str]

    # The term that needed disambiguation
    term: str

    # Options presented
    options: List[str]  # Entity IDs of options

    # User's choice
    chosen_entity_id: str
    rejected_entity_ids: List[str]

    # Context
    user_role: Optional[str] = None
    query_text: Optional[str] = None

    def to_feedback_record(self) -> FeedbackRecord:
        """Convert to FeedbackRecord."""
        return FeedbackRecord(
            feedback_id=self.feedback_id,
            feedback_type=FeedbackType.DISAMBIGUATION_CHOICE,
            timestamp=self.timestamp,
            user_id=self.user_id,
            session_id=None,
            context={
                "term": self.term,
                "options": self.options,
                "user_role": self.user_role,
                "query_text": self.query_text,
            },
            value={
                "chosen": self.chosen_entity_id,
                "rejected": self.rejected_entity_ids,
            },
        )


@dataclass
class QueryCorrection:
    """Record of a user correcting a generated query."""

    feedback_id: str
    timestamp: datetime
    user_id: Optional[str]

    # Original generated output
    original_query: str
    original_tables: List[str]
    original_joins: List[Tuple[str, str]]

    # User's corrected version
    corrected_query: str
    corrected_tables: List[str]
    corrected_joins: List[Tuple[str, str]]

    # What changed
    tables_added: List[str] = field(default_factory=list)
    tables_removed: List[str] = field(default_factory=list)
    joins_added: List[Tuple[str, str]] = field(default_factory=list)
    joins_removed: List[Tuple[str, str]] = field(default_factory=list)

    # Context
    question: Optional[str] = None

    def compute_corrections(self) -> None:
        """Compute what was added/removed."""
        orig_tables = set(self.original_tables)
        corr_tables = set(self.corrected_tables)
        self.tables_added = list(corr_tables - orig_tables)
        self.tables_removed = list(orig_tables - corr_tables)

        orig_joins = set(self.original_joins)
        corr_joins = set(self.corrected_joins)
        self.joins_added = list(corr_joins - orig_joins)
        self.joins_removed = list(orig_joins - corr_joins)


@dataclass
class FeedbackSummary:
    """Summary of feedback for an entity or path."""

    entity_id: Optional[str]
    path_signature: Optional[str]

    # Counts
    total_feedback: int
    positive_count: int
    negative_count: int
    neutral_count: int

    # By type
    disambiguation_choices: int
    query_corrections: int
    explicit_ratings: int

    # Computed
    preference_score: float  # -1.0 to 1.0
    confidence: float  # Based on sample size

    # Breakdown by role
    role_preferences: Dict[str, float] = field(default_factory=dict)


# =============================================================================
# Experiment Models
# =============================================================================

class ExperimentStatus(str, Enum):
    """Status of an A/B experiment."""

    DRAFT = "draft"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


@dataclass
class ExperimentVariant:
    """A variant in an A/B experiment."""

    variant_id: str
    name: str
    description: str

    # Configuration for this variant
    config: Dict[str, Any]

    # Traffic allocation (0.0 to 1.0)
    traffic_percentage: float

    # Results
    sample_count: int = 0
    success_count: int = 0
    avg_latency_ms: float = 0.0
    total_latency_ms: float = 0.0

    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        return self.success_count / self.sample_count if self.sample_count > 0 else 0.0


@dataclass
class Experiment:
    """An A/B experiment for path selection."""

    experiment_id: str
    name: str
    description: str
    status: ExperimentStatus

    # What we're testing
    hypothesis: str
    metric_name: str  # Primary metric to evaluate

    # Variants
    control: ExperimentVariant
    treatment: ExperimentVariant

    # Configuration
    min_sample_size: int = 100
    max_duration_days: int = 14
    significance_level: float = 0.05

    # Timing
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Results
    winner: Optional[str] = None  # variant_id of winner
    p_value: Optional[float] = None
    effect_size: Optional[float] = None

    def is_active(self) -> bool:
        """Check if experiment is currently running."""
        return self.status == ExperimentStatus.RUNNING

    def has_sufficient_samples(self) -> bool:
        """Check if we have enough samples to conclude."""
        return (
            self.control.sample_count >= self.min_sample_size and
            self.treatment.sample_count >= self.min_sample_size
        )


@dataclass
class ExperimentResult:
    """Result of an experiment evaluation."""

    experiment_id: str
    evaluated_at: datetime

    # Sample sizes
    control_samples: int
    treatment_samples: int

    # Success rates
    control_success_rate: float
    treatment_success_rate: float

    # Latency
    control_avg_latency: float
    treatment_avg_latency: float

    # Statistical significance
    p_value: float
    is_significant: bool
    confidence_interval: Tuple[float, float]

    # Effect
    relative_improvement: float  # % improvement
    winner: Optional[str]  # "control", "treatment", or None

    # Recommendation
    recommendation: str


# =============================================================================
# Configuration Models
# =============================================================================

class PatternTrackerConfig(BaseModel):
    """Configuration for query pattern tracking."""

    # Hot path threshold
    hot_path_threshold: int = Field(
        default=100,
        ge=10,
        description="Usage count to consider a path 'hot'"
    )

    # Retention
    retention_days: int = Field(
        default=90,
        ge=7, le=365,
        description="Days to retain pattern data"
    )

    # Aggregation
    aggregation_interval_minutes: int = Field(
        default=5,
        ge=1, le=60,
        description="Interval for aggregating patterns"
    )

    # Limits
    max_patterns_to_track: int = Field(
        default=10000,
        ge=100, le=100000
    )
    max_examples_per_pattern: int = Field(
        default=10,
        ge=1, le=50
    )

    model_config = {"extra": "forbid"}


class FeedbackConfig(BaseModel):
    """Configuration for feedback processing."""

    # Weighting
    recent_feedback_weight: float = Field(
        default=0.7, ge=0.0, le=1.0,
        description="Weight for feedback from last 30 days"
    )
    old_feedback_weight: float = Field(
        default=0.3, ge=0.0, le=1.0,
        description="Weight for older feedback"
    )

    # Confidence thresholds
    min_feedback_for_confidence: int = Field(
        default=10,
        description="Minimum feedback count for high confidence"
    )

    # Processing
    batch_size: int = Field(default=100, ge=10, le=1000)

    # Retention
    retention_days: int = Field(default=365, ge=30, le=1000)

    model_config = {"extra": "forbid"}


class ExperimentConfig(BaseModel):
    """Configuration for A/B experiments."""

    # Traffic
    exploration_rate: float = Field(
        default=0.1, ge=0.0, le=0.5,
        description="Percentage of traffic for exploration"
    )

    # Defaults for new experiments
    default_min_samples: int = Field(default=100, ge=50, le=10000)
    default_max_duration_days: int = Field(default=14, ge=1, le=90)
    default_significance_level: float = Field(default=0.05, ge=0.01, le=0.1)

    # Limits
    max_concurrent_experiments: int = Field(default=5, ge=1, le=20)

    model_config = {"extra": "forbid"}


class LearningConfig(BaseModel):
    """Combined configuration for learning system."""

    enabled: bool = Field(default=True)

    pattern_tracker: PatternTrackerConfig = Field(
        default_factory=PatternTrackerConfig
    )
    feedback: FeedbackConfig = Field(
        default_factory=FeedbackConfig
    )
    experiments: ExperimentConfig = Field(
        default_factory=ExperimentConfig
    )

    model_config = {"extra": "forbid"}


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

    This is the universal contract -- every agent (NL2SQL, Chat, Google CA)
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
