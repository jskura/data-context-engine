"""
Data Models for Graph Traversal Strategy.

This module defines the data structures used by the traversal components,
including search results, path representations, and configuration.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, Field, field_validator


class SearchMode(str, Enum):
    """Search mode for entry point queries."""

    FAST = "fast"           # Optimized for <200ms, SQL Assistant use case
    DEEP = "deep"           # Comprehensive, 128K+ context, Talk-to-Data
    HYBRID = "hybrid"       # Adaptive based on query complexity


class PruningStrategy(str, Enum):
    """Strategy for pruning low-relevance branches."""

    CONFIDENCE_THRESHOLD = "confidence_threshold"  # Stop below confidence
    DEPTH_LIMITED = "depth_limited"                # Stop at max depth
    BUDGET_BASED = "budget_based"                  # Stop at result budget
    ADAPTIVE = "adaptive"                          # Adjust based on results


class DisambiguationAction(str, Enum):
    """Action to take when disambiguation is needed."""

    USE_TOP = "use_top"           # Automatically use highest confidence
    OFFER_CHOICES = "offer_choices"  # Present options to user
    REQUIRE_EXPLICIT = "require_explicit"  # Always require user choice


# =============================================================================
# Search Result Models
# =============================================================================

@dataclass
class SearchResult:
    """Base class for all search results."""

    entity_id: str
    entity_type: str
    name: str
    confidence: float
    source: str  # Which searcher produced this result
    properties: Dict[str, Any] = field(default_factory=dict)
    matched_on: Optional[str] = None  # What term/pattern matched

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "name": self.name,
            "confidence": self.confidence,
            "source": self.source,
            "properties": self.properties,
            "matched_on": self.matched_on,
        }


@dataclass
class GlossarySearchResult(SearchResult):
    """Search result from glossary term lookup."""

    term_definition: Optional[str] = None
    sql_expression: Optional[str] = None
    synonyms: List[str] = field(default_factory=list)
    related_terms: List[str] = field(default_factory=list)
    domain: Optional[str] = None  # Business domain (sales, finance, etc.)

    def __post_init__(self):
        self.source = "glossary"


@dataclass
class DirectMatchResult(SearchResult):
    """Search result from direct table/column name matching."""

    table_name: Optional[str] = None
    column_name: Optional[str] = None
    schema_name: Optional[str] = None
    dataset_name: Optional[str] = None
    match_type: str = "exact"  # exact, prefix, suffix, contains, fuzzy

    def __post_init__(self):
        self.source = "direct_match"


@dataclass
class HistorySearchResult(SearchResult):
    """Search result from user query history analysis."""

    query_count: int = 0  # How often user queried this
    last_queried: Optional[datetime] = None
    typical_filters: List[str] = field(default_factory=list)  # Common WHERE clauses
    typical_aggregations: List[str] = field(default_factory=list)
    co_queried_tables: List[str] = field(default_factory=list)  # Often used together
    user_preference_score: float = 0.0  # Higher = more preferred by user

    def __post_init__(self):
        self.source = "history"


@dataclass
class MergedSearchResult:
    """
    Merged result combining results from multiple searchers.

    Includes confidence scoring breakdown and alternative options.
    """

    entity_id: str
    entity_type: str
    name: str

    # Combined confidence with breakdown
    combined_confidence: float
    confidence_breakdown: Dict[str, float] = field(default_factory=dict)
    # e.g. {"role_preference": 0.95, "usage_frequency": 0.82, "glossary_match": 0.9}

    # Source results that contributed
    source_results: List[SearchResult] = field(default_factory=list)

    # Alternatives considered
    alternatives: List["MergedSearchResult"] = field(default_factory=list)

    # Disambiguation info
    needs_disambiguation: bool = False
    disambiguation_reason: Optional[str] = None

    # Metadata
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "name": self.name,
            "combined_confidence": self.combined_confidence,
            "confidence_breakdown": self.confidence_breakdown,
            "source_results": [r.to_dict() for r in self.source_results],
            "alternatives": [a.to_dict() for a in self.alternatives],
            "needs_disambiguation": self.needs_disambiguation,
            "disambiguation_reason": self.disambiguation_reason,
            "properties": self.properties,
        }


# =============================================================================
# Traversal & Path Models
# =============================================================================

@dataclass
class TraversalNode:
    """Node encountered during graph traversal."""

    entity_id: str
    entity_type: str
    name: str
    depth: int  # Distance from start
    accumulated_confidence: float  # Product of edge confidences
    path_from_start: List[str] = field(default_factory=list)  # Entity IDs
    properties: Dict[str, Any] = field(default_factory=dict)

    # For bidirectional search
    direction: str = "forward"  # forward, backward
    meet_point: bool = False  # True if this is where two searches met


@dataclass
class BidirectionalPath:
    """
    Path found using bidirectional search algorithm.

    Stores both the forward and backward halves of the path.
    """

    path_id: str

    # Full path from source to target
    nodes: List[TraversalNode] = field(default_factory=list)

    # The meeting point node
    meet_node_id: Optional[str] = None

    # Search statistics
    forward_hops: int = 0
    backward_hops: int = 0
    total_hops: int = 0

    # Confidence
    path_confidence: float = 0.0

    # Performance metrics
    nodes_explored_forward: int = 0
    nodes_explored_backward: int = 0
    search_time_ms: float = 0.0

    @property
    def source_id(self) -> str:
        """First node in path."""
        return self.nodes[0].entity_id if self.nodes else ""

    @property
    def target_id(self) -> str:
        """Last node in path."""
        return self.nodes[-1].entity_id if self.nodes else ""


@dataclass
class PrunedPath:
    """
    Path result after relevance-based pruning.

    Includes information about what was pruned and why.
    """

    path_id: str
    nodes: List[TraversalNode] = field(default_factory=list)

    # Pruning details
    pruned_branches: int = 0
    pruning_threshold_used: float = 0.0
    lowest_confidence_included: float = 0.0

    # What was cut
    cut_at_depth: Dict[int, int] = field(default_factory=dict)  # depth -> count cut
    cut_reasons: List[str] = field(default_factory=list)

    # Final metrics
    path_confidence: float = 0.0
    path_length: int = 0


# =============================================================================
# Configuration Models
# =============================================================================

class EntryPointConfig(BaseModel):
    """Configuration for hybrid entry point search."""

    # Glossary search settings
    enable_glossary_search: bool = Field(default=True)
    glossary_exact_weight: float = Field(default=1.0, ge=0.0, le=1.0)
    glossary_synonym_weight: float = Field(default=0.9, ge=0.0, le=1.0)
    glossary_fuzzy_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    fuzzy_match_threshold: float = Field(default=0.6, ge=0.0, le=1.0)

    # Direct match settings
    enable_direct_match: bool = Field(default=True)
    direct_exact_weight: float = Field(default=0.85, ge=0.0, le=1.0)
    direct_fuzzy_weight: float = Field(default=0.6, ge=0.0, le=1.0)

    # History search settings
    enable_history_search: bool = Field(default=True)
    history_recency_weight: float = Field(default=0.8, ge=0.0, le=1.0)
    history_frequency_weight: float = Field(default=0.7, ge=0.0, le=1.0)
    history_lookback_days: int = Field(default=90, ge=1, le=365)

    # Result merging
    max_results_per_source: int = Field(default=20, ge=1, le=100)
    max_merged_results: int = Field(default=10, ge=1, le=50)
    min_confidence_threshold: float = Field(default=0.3, ge=0.0, le=1.0)

    # Weighting for merger
    role_preference_weight: float = Field(default=0.30, ge=0.0, le=1.0)
    usage_frequency_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    confidence_score_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    recency_weight: float = Field(default=0.20, ge=0.0, le=1.0)

    model_config = {"extra": "forbid"}

    def validate_weights(self) -> bool:
        """Check if merger weights sum to 1.0."""
        total = (
            self.role_preference_weight
            + self.usage_frequency_weight
            + self.confidence_score_weight
            + self.recency_weight
        )
        return 0.99 <= total <= 1.01


class AlgorithmConfig(BaseModel):
    """Configuration for traversal algorithms."""

    # Bidirectional search
    enable_bidirectional: bool = Field(default=True)
    max_forward_depth: int = Field(default=5, ge=1, le=10)
    max_backward_depth: int = Field(default=5, ge=1, le=10)
    max_total_nodes: int = Field(default=10000, ge=100, le=100000)

    # Relevance pruning
    pruning_strategy: PruningStrategy = Field(default=PruningStrategy.CONFIDENCE_THRESHOLD)
    min_confidence_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    max_depth_limit: int = Field(default=6, ge=1, le=15)
    result_budget: int = Field(default=100, ge=10, le=1000)

    # Graph partitioning
    enable_partitioning: bool = Field(default=True)
    partition_by: str = Field(default="domain")  # domain, dataset, source_system
    cross_partition_penalty: float = Field(default=0.1, ge=0.0, le=0.5)

    # Index configuration
    index_refresh_interval_seconds: int = Field(default=300, ge=60, le=3600)

    # Performance
    timeout_ms: int = Field(default=5000, ge=100, le=60000)
    parallel_search_threads: int = Field(default=4, ge=1, le=16)

    model_config = {"extra": "forbid"}


class PathSelectionConfig(BaseModel):
    """Configuration for path selection and disambiguation."""

    # Scoring weights
    role_preference_weight: float = Field(default=0.30, ge=0.0, le=1.0)
    usage_frequency_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    confidence_score_weight: float = Field(default=0.25, ge=0.0, le=1.0)
    recency_weight: float = Field(default=0.20, ge=0.0, le=1.0)

    # Disambiguation thresholds
    auto_select_threshold: float = Field(
        default=0.85, ge=0.0, le=1.0,
        description="If top path confidence > this, auto-select"
    )
    disambiguation_gap_threshold: float = Field(
        default=0.15, ge=0.0, le=0.5,
        description="If top 2 paths within this gap, offer disambiguation"
    )

    # Disambiguation behavior
    default_action: DisambiguationAction = Field(default=DisambiguationAction.USE_TOP)
    max_alternatives_to_show: int = Field(default=3, ge=1, le=5)
    include_explanation: bool = Field(default=True)

    model_config = {"extra": "forbid"}

    @field_validator("role_preference_weight", "usage_frequency_weight",
                     "confidence_score_weight", "recency_weight")
    @classmethod
    def validate_weight(cls, v: float) -> float:
        """Ensure weight is in valid range."""
        if v < 0.0 or v > 1.0:
            raise ValueError("Weight must be between 0.0 and 1.0")
        return v


# =============================================================================
# API Request/Response Models
# =============================================================================

class HybridSearchRequest(BaseModel):
    """Request for hybrid entry point search."""

    query: str = Field(..., min_length=1, max_length=1000, description="Search query")
    mode: SearchMode = Field(default=SearchMode.FAST, description="Search mode")

    # User context for personalization
    user_id: Optional[str] = Field(default=None, description="User ID for history")
    user_role: Optional[str] = Field(default=None, description="User role for preferences")

    # Search constraints
    entity_types: Optional[List[str]] = Field(
        default=None,
        description="Filter by entity types"
    )
    domains: Optional[List[str]] = Field(
        default=None,
        description="Filter by business domains"
    )

    # Result limits
    max_results: int = Field(default=10, ge=1, le=50)
    include_alternatives: bool = Field(default=True)

    model_config = {"extra": "forbid"}


class HybridSearchResponse(BaseModel):
    """Response from hybrid entry point search."""

    query: str = Field(..., description="Original query")
    mode: str = Field(..., description="Search mode used")

    # Results
    results: List[Dict[str, Any]] = Field(..., description="Merged search results")
    total_found: int = Field(..., description="Total results found")

    # Sources used
    sources_searched: List[str] = Field(..., description="Which sources were searched")

    # Disambiguation
    needs_disambiguation: bool = Field(default=False)
    disambiguation_candidates: List[Dict[str, Any]] = Field(default_factory=list)

    # Performance
    took_ms: int = Field(..., ge=0, description="Execution time in milliseconds")

    model_config = {"extra": "allow"}


class PathSearchRequest(BaseModel):
    """Request for bidirectional path search."""

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")

    # Algorithm settings
    use_bidirectional: bool = Field(default=True)
    max_depth: int = Field(default=5, ge=1, le=10)
    max_paths: int = Field(default=5, ge=1, le=20)

    # Pruning
    pruning_strategy: PruningStrategy = Field(default=PruningStrategy.CONFIDENCE_THRESHOLD)
    min_confidence: float = Field(default=0.3, ge=0.0, le=1.0)

    # Filters
    relationship_types: Optional[List[str]] = Field(default=None)
    entity_types: Optional[List[str]] = Field(default=None)

    model_config = {"extra": "forbid"}


class PathSearchResponse(BaseModel):
    """Response from path search."""

    source_id: str = Field(..., description="Source entity ID")
    target_id: str = Field(..., description="Target entity ID")

    # Results
    paths: List[Dict[str, Any]] = Field(..., description="Found paths")
    total_paths: int = Field(..., description="Total paths found")

    # Algorithm info
    algorithm_used: str = Field(..., description="Algorithm used")
    nodes_explored: int = Field(..., description="Total nodes explored")
    branches_pruned: int = Field(..., description="Branches pruned")

    # Performance
    took_ms: int = Field(..., ge=0)

    model_config = {"extra": "allow"}
