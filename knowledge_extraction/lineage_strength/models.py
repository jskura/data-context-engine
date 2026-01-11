"""
Data models for lineage strength calculation.

This module defines Pydantic models for:
- Strength calculation configuration
- Usage data input
- Strength explanations
- Implicit lineage discovery results
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any

from pydantic import BaseModel, Field, field_validator


class LineageSource(str, Enum):
    """Source of lineage relationship."""
    DATAPLEX = "dataplex"           # Explicit from Dataplex Lineage API
    DBT = "dbt"                     # Explicit from dbt refs
    DATAFORM = "dataform"           # Explicit from Dataform dependencies
    VIEW_PARSING = "view"           # Explicit from view SQL parsing
    USAGE_CORRELATION = "usage"     # Implicit from usage patterns
    MANUAL = "manual"               # Manually specified


class UsageData(BaseModel):
    """
    Usage statistics for a lineage relationship.

    This data typically comes from BigQuery INFORMATION_SCHEMA.JOBS
    or similar query log analysis.
    """
    query_count: int = Field(
        default=0,
        ge=0,
        description="Number of queries involving this relationship"
    )
    unique_users: int = Field(
        default=0,
        ge=0,
        description="Number of unique users"
    )
    last_query_date: Optional[datetime] = Field(
        default=None,
        description="Most recent query timestamp"
    )
    window_days: int = Field(
        default=30,
        ge=1,
        description="Time window for usage analysis in days"
    )
    co_occurrence_count: int = Field(
        default=0,
        ge=0,
        description="Number of queries where source and target appear together"
    )
    join_count: int = Field(
        default=0,
        ge=0,
        description="Number of queries where tables are explicitly joined"
    )


class StrengthExplanation(BaseModel):
    """
    Detailed explanation of how a strength value was calculated.

    Provides full transparency into the strength calculation process
    for debugging and user understanding.
    """
    base_strength: float = Field(
        ge=0.0,
        le=1.0,
        description="Initial strength before adjustments"
    )
    base_source: LineageSource = Field(
        description="Source of the base strength"
    )

    usage_adjustment: float = Field(
        default=0.0,
        description="Adjustment from usage patterns"
    )
    usage_queries: int = Field(
        default=0,
        ge=0,
        description="Number of queries observed"
    )
    usage_users: int = Field(
        default=0,
        ge=0,
        description="Unique users observed"
    )
    usage_window_days: int = Field(
        default=30,
        ge=1,
        description="Time window analyzed"
    )

    time_decay_factor: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Decay factor applied for staleness"
    )

    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Statistical confidence in this strength"
    )

    final_strength: float = Field(
        ge=0.1,
        le=1.0,
        description="Final calculated strength value"
    )

    explanation_text: str = Field(
        default="",
        description="Human-readable explanation"
    )


class LineageStrengthConfig(BaseModel):
    """
    Configuration for lineage strength calculation.

    All values have sensible defaults but can be customized
    for different use cases.
    """
    # Base strengths by source type
    base_strength_explicit: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Base strength for explicit lineage (dataplex, dbt, views)"
    )
    base_strength_implicit: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Base strength for implicit/discovered lineage"
    )
    base_strength_unknown: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Base strength when source is unknown"
    )

    # Usage adjustment parameters
    usage_weight: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="How much usage affects final strength"
    )
    min_queries_for_adjustment: int = Field(
        default=10,
        ge=1,
        description="Minimum queries needed before adjusting"
    )
    max_adjustment: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Maximum change from base strength"
    )

    # Time decay parameters
    decay_enabled: bool = Field(
        default=True,
        description="Whether to apply time decay"
    )
    decay_half_life_days: int = Field(
        default=30,
        ge=1,
        description="Half-life for decay calculation"
    )

    # Implicit lineage discovery
    min_co_occurrence_for_implicit: int = Field(
        default=50,
        ge=1,
        description="Minimum co-occurrences to create implicit lineage"
    )
    min_confidence_for_implicit: float = Field(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Minimum confidence to create implicit lineage"
    )

    # Bounds
    min_strength: float = Field(
        default=0.1,
        ge=0.0,
        le=1.0,
        description="Never reduce strength below this"
    )
    max_strength: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Maximum strength value"
    )

    @field_validator('max_strength')
    @classmethod
    def max_must_be_greater_than_min(cls, v: float, info) -> float:
        """Ensure max_strength > min_strength."""
        min_strength = info.data.get('min_strength', 0.1)
        if v <= min_strength:
            raise ValueError('max_strength must be greater than min_strength')
        return v


class UsageStrengthUpdate(BaseModel):
    """
    Record of a strength update applied to a relationship.
    """
    source_entity_id: str = Field(
        description="Source entity ID"
    )
    target_entity_id: str = Field(
        description="Target entity ID"
    )
    relationship_type: str = Field(
        description="Type of relationship"
    )

    new_strength: float = Field(
        ge=0.1,
        le=1.0,
        description="New strength value"
    )
    previous_strength: Optional[float] = Field(
        default=None,
        description="Previous strength value (if known)"
    )

    explanation: StrengthExplanation = Field(
        description="Detailed explanation of calculation"
    )

    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the update was applied"
    )


class ImplicitLineageDiscovery(BaseModel):
    """
    A discovered implicit lineage relationship from usage patterns.

    Implicit lineage is discovered when tables are frequently queried
    together or joined, even if no explicit lineage is defined.
    """
    source_entity_id: str = Field(
        description="Source entity ID"
    )
    target_entity_id: str = Field(
        description="Target entity ID"
    )

    co_occurrence_count: int = Field(
        ge=0,
        description="Times these entities appeared in same query"
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence in this relationship"
    )

    # Evidence
    common_queries: int = Field(
        default=0,
        ge=0,
        description="Number of queries with both entities"
    )
    common_users: int = Field(
        default=0,
        ge=0,
        description="Number of users querying both"
    )
    common_join_columns: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Columns used to join these entities"
    )

    suggested_strength: float = Field(
        ge=0.1,
        le=1.0,
        description="Suggested strength for this relationship"
    )
    explanation: str = Field(
        default="",
        description="Human-readable explanation"
    )


class CoOccurrenceData(BaseModel):
    """
    Co-occurrence data between two tables.

    This is typically provided by the BigQuery Usage Stats Extractor.
    """
    table1_fqn: str = Field(
        description="Fully qualified name of first table"
    )
    table2_fqn: str = Field(
        description="Fully qualified name of second table"
    )
    co_occurrence_count: int = Field(
        ge=0,
        description="Number of queries with both tables"
    )
    join_count: int = Field(
        default=0,
        ge=0,
        description="Number of queries explicitly joining tables"
    )
    common_users: int = Field(
        default=0,
        ge=0,
        description="Users who queried both tables"
    )
    common_join_columns: List[Dict[str, str]] = Field(
        default_factory=list,
        description="Columns used in joins between tables"
    )


class StrengthUpdateSummary(BaseModel):
    """
    Summary of a strength update batch operation.
    """
    relationships_updated: int = Field(
        default=0,
        ge=0,
        description="Number of relationships updated"
    )
    implicit_relationships_created: int = Field(
        default=0,
        ge=0,
        description="Number of new implicit relationships"
    )
    skipped_insufficient_data: int = Field(
        default=0,
        ge=0,
        description="Relationships skipped due to insufficient data"
    )
    errors: List[str] = Field(
        default_factory=list,
        description="Errors encountered during update"
    )
    duration_seconds: float = Field(
        default=0.0,
        ge=0.0,
        description="Time taken for the update"
    )
    started_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When the update started"
    )
    completed_at: Optional[datetime] = Field(
        default=None,
        description="When the update completed"
    )


# API Request/Response models

class StrengthRequest(BaseModel):
    """Request to get or calculate strength for a relationship."""
    source_id: str = Field(
        description="Source entity ID"
    )
    target_id: str = Field(
        description="Target entity ID"
    )
    include_explanation: bool = Field(
        default=True,
        description="Whether to include detailed explanation"
    )


class StrengthResponse(BaseModel):
    """Response with strength information for a relationship."""
    source_id: str
    target_id: str
    relationship_type: Optional[str] = None
    strength: float
    confidence: float
    explanation: Optional[StrengthExplanation] = None
    last_updated: Optional[datetime] = None


class CalculateStrengthRequest(BaseModel):
    """Request to trigger strength calculation."""
    force_recalculate: bool = Field(
        default=False,
        description="Whether to recalculate all strengths"
    )
    config: Optional[LineageStrengthConfig] = Field(
        default=None,
        description="Custom configuration for this calculation"
    )


class ImplicitLineageResponse(BaseModel):
    """Response with discovered implicit lineage."""
    discoveries: List[ImplicitLineageDiscovery]
    total_count: int
    min_confidence_applied: float
