"""Pydantic models for learning API endpoints.

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# =============================================================================
# QueryRecord endpoints
# =============================================================================


class ConceptInput(BaseModel):
    """A concept from the pipeline."""

    text: str
    resolved_to: Optional[str] = None  # entity_id
    method: str = "pipeline"  # resolution method


class CreateQueryRecordRequest(BaseModel):
    """Request to create a QueryRecord."""

    nl_question: str = Field(..., min_length=1)
    sql: str = Field(..., min_length=1)
    sql_source: str = Field(default="pipeline")
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    session_id: Optional[str] = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    offered_tables: List[str] = Field(default_factory=list)
    concepts: List[ConceptInput] = Field(default_factory=list)
    processing_time_ms: Optional[int] = None


class CreateQueryRecordResponse(BaseModel):
    """Response after creating a QueryRecord."""

    query_record_id: str
    tables_used: List[str]
    tables_offered_not_used: List[str]
    concepts_resolved: int
    created_at: str


class UpdateOutcomeRequest(BaseModel):
    """Request to update QueryRecord outcome."""

    outcome: str = Field(
        ..., pattern="^(accepted|corrected|abandoned)$"
    )
    corrected_sql: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=-1, le=1)


class UpdateOutcomeResponse(BaseModel):
    """Response after updating outcome."""

    query_record_id: str
    outcome: str
    correction_record_id: Optional[str] = None
    resolutions_updated: int


class QueryRecordSummary(BaseModel):
    """Brief summary of a QueryRecord for listing."""

    query_record_id: str
    request_id: Optional[str] = None
    nl_question: str
    sql_source: str
    confidence: float
    outcome: Optional[str] = None
    created_at: str


# =============================================================================
# SQL Reconstruction endpoints
# =============================================================================


class ReconstructRequest(BaseModel):
    """Request to reconstruct intent from SQL."""

    sql: str = Field(..., min_length=10)
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    persist: bool = False


class StructuralParseResult(BaseModel):
    """Result of structural SQL parsing."""

    tables: List[Dict[str, Any]]
    columns: List[Dict[str, Any]] = Field(default_factory=list)
    aggregations: List[Dict[str, Any]] = Field(default_factory=list)
    group_by: List[str] = Field(default_factory=list)
    filters: List[Dict[str, Any]] = Field(default_factory=list)
    joins: List[Dict[str, Any]] = Field(default_factory=list)
    order_by: List[Dict[str, Any]] = Field(default_factory=list)
    limit: Optional[int] = None
    intent_signals: List[str] = Field(default_factory=list)


class ResolvedEntities(BaseModel):
    """Entities resolved from SQL."""

    tables: List[Dict[str, Any]] = Field(default_factory=list)
    columns: List[Dict[str, Any]] = Field(default_factory=list)
    concepts: List[str] = Field(default_factory=list)
    glossary_matches: List[Dict[str, Any]] = Field(default_factory=list)


class ReconstructResponse(BaseModel):
    """Response from SQL->Intent reconstruction."""

    reconstructed_question: str
    confidence: float = Field(ge=0.0, le=1.0)
    reconstruction_method: str  # "template" | "llm"
    intent_type: str
    resolved_entities: ResolvedEntities
    structural_parse: StructuralParseResult
    query_record_id: Optional[str] = None


# =============================================================================
# Resolution query endpoint
# =============================================================================


class ResolutionEntry(BaseModel):
    """A single concept->entity resolution."""

    entity_id: str
    entity_name: str
    entity_type: str
    confidence: float
    resolution_count: int
    success_count: int
    correction_count: int
    distinct_users: int
    last_resolved: str


class ResolutionsResponse(BaseModel):
    """Response for concept resolution query."""

    concept: str
    role: str
    resolutions: List[ResolutionEntry]
    total: int
