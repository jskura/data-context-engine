"""
Pathfinder Data Models.

This module defines the data models used by the path discovery engine.
All models use Pydantic for validation and serialization.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


def _sanitize_properties(props: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Neo4j-specific types (e.g. neo4j.time.DateTime) to Python equivalents."""
    sanitized = {}
    for k, v in props.items():
        if hasattr(v, 'to_native'):
            # neo4j.time.DateTime, neo4j.time.Date, etc.
            sanitized[k] = v.to_native().isoformat()
        elif isinstance(v, datetime):
            sanitized[k] = v.isoformat()
        else:
            sanitized[k] = v
    return sanitized


class OptimizationGoal(str, Enum):
    """Path optimization goals."""

    SHORTEST = "shortest"  # Minimize hop count
    QUALITY = "quality"  # Maximize data quality
    PERFORMANCE = "performance"  # Balance of all factors


class DirectionType(str, Enum):
    """Direction for graph traversal."""

    OUTGOING = "outgoing"
    INCOMING = "incoming"
    BOTH = "both"


class PathWeights(BaseModel):
    """
    Weight configuration for path scoring.

    All weights should sum to 1.0 for normalized scoring.
    Default weights follow the TDD specification:
    - hop_weight: 0.30 (30%)
    - quality_weight: 0.25 (25%)
    - freshness_weight: 0.20 (20%)
    - usage_weight: 0.15 (15%)
    - test_weight: 0.10 (10%)
    """

    hop_weight: float = Field(default=0.30, ge=0.0, le=1.0, description="Weight for hop count score")
    quality_weight: float = Field(default=0.25, ge=0.0, le=1.0, description="Weight for data quality score")
    freshness_weight: float = Field(default=0.20, ge=0.0, le=1.0, description="Weight for freshness score")
    usage_weight: float = Field(default=0.15, ge=0.0, le=1.0, description="Weight for usage frequency score")
    test_weight: float = Field(default=0.10, ge=0.0, le=1.0, description="Weight for test coverage score")

    # Scoring configuration
    max_acceptable_hops: int = Field(default=10, ge=1, le=20, description="Maximum hops for scoring normalization")
    freshness_decay_days: int = Field(default=30, ge=1, le=365, description="Days for freshness decay calculation")

    @field_validator("hop_weight", "quality_weight", "freshness_weight", "usage_weight", "test_weight")
    @classmethod
    def validate_weight(cls, v: float) -> float:
        """Ensure weight is in valid range."""
        if v < 0.0 or v > 1.0:
            raise ValueError("Weight must be between 0.0 and 1.0")
        return v

    def validate_total(self) -> bool:
        """Check if weights sum to approximately 1.0."""
        total = (
            self.hop_weight
            + self.quality_weight
            + self.freshness_weight
            + self.usage_weight
            + self.test_weight
        )
        return 0.99 <= total <= 1.01

    model_config = {"extra": "forbid"}


class PathNode(BaseModel):
    """
    Node in a path.

    Represents an entity along the path with minimal required information.
    """

    canonical_id: str = Field(..., description="Unique canonical identifier for the entity")
    entity_type: str = Field(..., description="Type of entity (e.g., table, column, model)")
    name: str = Field(..., description="Human-readable name of the entity")
    source_system: str = Field(..., description="Source system (e.g., bigquery, dbt)")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Additional entity properties")

    @model_validator(mode="after")
    def sanitize_props(self) -> "PathNode":
        self.properties = _sanitize_properties(self.properties)
        return self

    model_config = {"extra": "allow"}


class PathRelationship(BaseModel):
    """
    Relationship in a path.

    Represents an edge along the path with join information.
    """

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")
    relationship_type: str = Field(..., description="Type of relationship (e.g., REFERENCES, TRANSFORMS)")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Additional relationship properties")

    @model_validator(mode="after")
    def sanitize_props(self) -> "PathRelationship":
        self.properties = _sanitize_properties(self.properties)
        return self

    model_config = {"extra": "allow"}


class PathScores(BaseModel):
    """
    Detailed scoring breakdown for a path.

    All scores are normalized to [0, 1] range where 1 = best.
    """

    composite: float = Field(..., ge=0.0, le=1.0, description="Weighted composite score")
    hop_score: float = Field(..., ge=0.0, le=1.0, description="Score based on path length")
    quality_score: float = Field(..., ge=0.0, le=1.0, description="Score based on data quality")
    freshness_score: float = Field(..., ge=0.0, le=1.0, description="Score based on entity freshness")
    usage_score: float = Field(..., ge=0.0, le=1.0, description="Score based on usage frequency")
    test_score: float = Field(..., ge=0.0, le=1.0, description="Score based on test coverage")

    model_config = {"extra": "forbid"}


class Path(BaseModel):
    """
    A path between two entities in the knowledge graph.

    Contains the sequence of nodes and relationships that form the path,
    along with metadata and optional scoring.
    """

    path_id: str = Field(..., description="Unique identifier for this path")
    nodes: List[PathNode] = Field(..., min_length=1, description="Ordered list of nodes in the path")
    relationships: List[PathRelationship] = Field(
        default_factory=list, description="Ordered list of relationships connecting nodes"
    )
    hop_count: int = Field(..., ge=0, description="Number of hops (relationships) in the path")
    scores: Optional[PathScores] = Field(default=None, description="Path scoring breakdown")

    @property
    def source_id(self) -> str:
        """Source entity ID (first node)."""
        return self.nodes[0].canonical_id if self.nodes else ""

    @property
    def target_id(self) -> str:
        """Target entity ID (last node)."""
        return self.nodes[-1].canonical_id if self.nodes else ""

    @property
    def relationship_types(self) -> List[str]:
        """Sequence of relationship types in path."""
        return [r.relationship_type for r in self.relationships]

    model_config = {"extra": "allow"}


class ReachableEntity(BaseModel):
    """
    Entity reachable from a source within N hops.
    """

    entity: PathNode = Field(..., description="The reachable entity")
    distance: int = Field(..., ge=0, description="Number of hops from source")
    path: List[str] = Field(default_factory=list, description="Relationship types traversed")

    model_config = {"extra": "allow"}


class JoinStep(BaseModel):
    """
    Single join step in a multi-table recommendation.
    """

    from_table: str = Field(..., description="Source table canonical ID")
    to_table: str = Field(..., description="Target table canonical ID")
    via_path: List[str] = Field(..., description="Table names in path")
    nodes: List[PathNode] = Field(default_factory=list, description="Full nodes in the path")
    relationships: List[PathRelationship] = Field(default_factory=list, description="Relationships connecting the nodes")
    join_type: str = Field(default="INNER", description="Join type (INNER, LEFT, etc.)")
    score: float = Field(..., ge=0.0, le=1.0, description="Score for this join step")

    model_config = {"extra": "allow"}


class PathRecommendation(BaseModel):
    """
    Recommended path for joining multiple tables.
    """

    recommendation_id: str = Field(..., description="Unique identifier for this recommendation")
    join_sequence: List[JoinStep] = Field(..., description="Ordered join steps")
    total_hops: int = Field(..., ge=0, description="Total hops across all joins")
    composite_score: float = Field(..., ge=0.0, le=1.0, description="Overall recommendation score")
    notes: List[str] = Field(default_factory=list, description="Explanatory notes")

    model_config = {"extra": "allow"}


# API Request/Response Models


class FindPathRequest(BaseModel):
    """Request model for finding paths between entities."""

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")
    max_hops: int = Field(default=5, ge=1, le=10, description="Maximum path length")
    algorithm: str = Field(default="shortest", description="Algorithm: shortest, all, optimal")
    max_paths: int = Field(default=10, ge=1, le=50, description="Maximum paths to return")
    relationship_types: Optional[List[str]] = Field(default=None, description="Filter by relationship types")
    entity_types: Optional[List[str]] = Field(default=None, description="Filter by entity types")

    model_config = {"extra": "forbid"}


class FindPathResponse(BaseModel):
    """Response model for path finding operations."""

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")
    algorithm: str = Field(..., description="Algorithm used")
    max_hops: int = Field(..., description="Maximum hops searched")
    paths: List[Path] = Field(..., description="Found paths")
    total_paths_found: int = Field(..., description="Total number of paths found")
    truncated: bool = Field(default=False, description="Whether results were truncated")
    took_ms: int = Field(..., ge=0, description="Query execution time in milliseconds")

    model_config = {"extra": "allow"}


class ReachableRequest(BaseModel):
    """Request model for finding reachable entities."""

    source_id: str = Field(..., description="Source entity canonical ID")
    hops: int = Field(default=3, ge=1, le=10, description="Maximum distance")
    direction: DirectionType = Field(default=DirectionType.BOTH, description="Traversal direction")
    entity_types: Optional[List[str]] = Field(default=None, description="Filter by entity types")
    relationship_types: Optional[List[str]] = Field(default=None, description="Filter by relationship types")
    include_paths: bool = Field(default=False, description="Include path information")
    limit: int = Field(default=100, ge=1, le=500, description="Maximum entities to return")

    model_config = {"extra": "forbid"}


class ReachableResponse(BaseModel):
    """Response model for reachability operations."""

    source_id: str = Field(..., description="Source entity canonical ID")
    hops: int = Field(..., description="Maximum distance searched")
    direction: str = Field(..., description="Direction searched")
    reachable_entities: List[ReachableEntity] = Field(..., description="Reachable entities")
    total_found: int = Field(..., description="Total entities found")
    truncated: bool = Field(default=False, description="Whether results were truncated")
    took_ms: int = Field(..., ge=0, description="Query execution time in milliseconds")

    model_config = {"extra": "allow"}


class RecommendPathsRequest(BaseModel):
    """Request model for multi-table path recommendations."""

    tables: List[str] = Field(..., min_length=2, max_length=10, description="Tables to connect")
    optimization_goal: OptimizationGoal = Field(
        default=OptimizationGoal.SHORTEST, description="Optimization strategy"
    )
    weights: Optional[PathWeights] = Field(default=None, description="Custom weight configuration")
    max_hops_per_pair: int = Field(default=5, ge=1, le=10, description="Max hops between any pair")
    max_recommendations: int = Field(default=5, ge=1, le=20, description="Max recommendations to return")
    relationship_types: Optional[List[str]] = Field(default=None, description="Filter by relationship types")
    entity_types: Optional[List[str]] = Field(default=None, description="Filter path through entity types")

    model_config = {"extra": "forbid"}


class RecommendPathsResponse(BaseModel):
    """Response model for path recommendations."""

    tables: List[str] = Field(..., description="Input tables")
    optimization_goal: str = Field(..., description="Optimization goal used")
    recommendations: List[PathRecommendation] = Field(..., description="Path recommendations")
    warnings: List[str] = Field(default_factory=list, description="Any warnings")
    took_ms: int = Field(..., ge=0, description="Query execution time in milliseconds")

    model_config = {"extra": "allow"}


class ComparePathsRequest(BaseModel):
    """Request model for comparing paths."""

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")
    path_ids: List[str] = Field(..., min_length=2, description="Path IDs to compare")
    detailed_scores: bool = Field(default=True, description="Include detailed score breakdown")

    model_config = {"extra": "forbid"}


class ComparePathsResponse(BaseModel):
    """Response model for path comparison."""

    source_id: str = Field(..., description="Source entity canonical ID")
    target_id: str = Field(..., description="Target entity canonical ID")
    paths: List[Path] = Field(..., description="Compared paths with scores")
    winner: Optional[str] = Field(default=None, description="Path ID of best path")
    took_ms: int = Field(..., ge=0, description="Query execution time in milliseconds")

    model_config = {"extra": "allow"}
