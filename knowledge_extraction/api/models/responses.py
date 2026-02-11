"""
Response models for the Graph Exploration API.

This module defines Pydantic models for API responses, including examples
for auto-generated OpenAPI documentation.
"""

from pydantic import BaseModel, Field, ConfigDict, model_validator, field_validator
from typing import List, Dict, Any, Optional
from datetime import datetime


def _strip_relationship_prefix(rel_type: str) -> str:
    """Strip the enum class prefix from Neo4j relationship type strings.

    Neo4j stores ``RelationshipType.SOURCES_FROM`` (the ``str(Enum)`` form).
    API consumers expect just ``SOURCES_FROM``.
    """
    if "." in rel_type:
        return rel_type.rsplit(".", 1)[-1]
    return rel_type


_EMBEDDING_KEYS = frozenset({
    "semantic_embedding", "structural_embedding",
    "semantic_embedding_model", "structural_embedding_model",
    "embedding_text", "embedding_updated",
})


def _sanitize_properties(props: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Neo4j-specific types and strip internal embedding vectors."""
    sanitized = {}
    for k, v in props.items():
        if k in _EMBEDDING_KEYS:
            continue
        if hasattr(v, 'to_native'):
            sanitized[k] = v.to_native().isoformat()
        elif isinstance(v, datetime):
            sanitized[k] = v.isoformat()
        else:
            sanitized[k] = v
    return sanitized


class EntityResponse(BaseModel):
    """
    Entity response model.

    Represents a single entity from the knowledge graph with its core attributes
    and custom properties.
    """
    canonical_id: str = Field(
        description="Unique identifier for the entity (e.g., 'bigquery:project.dataset.table')"
    )
    entity_type: str = Field(
        description="Type of entity (table, column, model, etc.)"
    )
    name: str = Field(
        description="Human-readable name of the entity"
    )
    source_system: str = Field(
        description="Source system that provided this entity (bigquery, dbt, dataform, etc.)"
    )
    extracted_at: str = Field(
        description="ISO 8601 timestamp when entity was extracted"
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Custom properties specific to this entity type"
    )

    @model_validator(mode="after")
    def sanitize_props(self) -> "EntityResponse":
        self.properties = _sanitize_properties(self.properties)
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "name": "users",
                "source_system": "bigquery",
                "extracted_at": "2025-01-21T10:00:00Z",
                "properties": {
                    "dataset": "analytics",
                    "project": "my-project",
                    "row_count": 1000000,
                    "size_bytes": 500000000,
                    "description": "User dimension table"
                }
            }
        }
    )


class RelationshipResponse(BaseModel):
    """
    Relationship response model.

    Represents a directed relationship between two entities in the graph.
    """
    source_id: str = Field(
        description="Canonical ID of the source entity"
    )
    target_id: str = Field(
        description="Canonical ID of the target entity"
    )
    relationship_type: str = Field(
        description="Type of relationship (HAS_COLUMN, DERIVED_FROM, etc.)"
    )

    @field_validator("relationship_type", mode="before")
    @classmethod
    def _clean_relationship_type(cls, v: str) -> str:
        return _strip_relationship_prefix(v) if isinstance(v, str) else v

    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for this relationship (0.0 = lowest, 1.0 = highest)"
    )
    last_verified: Optional[str] = Field(
        default=None,
        description="ISO 8601 timestamp of when this relationship was last verified"
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Custom properties for this relationship"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "source_id": "bigquery:project.dataset.table",
                "target_id": "bigquery:project.dataset.table.column",
                "relationship_type": "HAS_COLUMN",
                "confidence": 0.95,
                "last_verified": "2025-01-21T10:00:00Z",
                "properties": {
                    "position": 0,
                    "created_at": "2025-01-21T10:00:00Z"
                }
            }
        }
    )


class EntityWithRelationshipsResponse(BaseModel):
    """
    Entity with its relationships.

    Combines an entity with all its outgoing/incoming relationships,
    useful for exploring entity connections.
    """
    entity: EntityResponse
    relationships: List[RelationshipResponse]
    neighbors: List[EntityResponse] = Field(
        default_factory=list,
        description="Full entity data for neighbor nodes referenced by relationships"
    )
    total_relationships: int = Field(
        description="Total number of relationships (may be paginated)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity": {
                    "canonical_id": "bigquery:project.dataset.users",
                    "entity_type": "table",
                    "name": "users",
                    "source_system": "bigquery",
                    "extracted_at": "2025-01-21T10:00:00Z",
                    "properties": {}
                },
                "relationships": [
                    {
                        "source_id": "bigquery:project.dataset.users",
                        "target_id": "bigquery:project.dataset.users.user_id",
                        "relationship_type": "HAS_COLUMN",
                        "properties": {"position": 0}
                    }
                ],
                "total_relationships": 15
            }
        }
    )


class PaginatedEntitiesResponse(BaseModel):
    """
    Paginated list of entities.

    Standard pagination response with metadata about total count and whether
    more results are available.
    """
    entities: List[EntityResponse]
    total: int = Field(
        description="Total number of entities matching the filter"
    )
    offset: int = Field(
        description="Current offset (number of items skipped)"
    )
    limit: int = Field(
        description="Number of items per page"
    )
    has_more: bool = Field(
        description="Whether more results are available (total > offset + limit)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entities": [
                    {
                        "canonical_id": "bigquery:project.dataset.users",
                        "entity_type": "table",
                        "name": "users",
                        "source_system": "bigquery",
                        "extracted_at": "2025-01-21T10:00:00Z",
                        "properties": {}
                    }
                ],
                "total": 247,
                "offset": 0,
                "limit": 50,
                "has_more": True
            }
        }
    )


class LineageNode(BaseModel):
    """
    Node in a lineage graph.

    Represents an entity in a lineage traversal with metadata about its
    position in the graph (depth from root, path of relationship types).
    """
    entity: EntityResponse
    depth: int = Field(
        ge=0,
        description="Distance from root entity (0 = root, 1 = direct dependency, etc.)"
    )
    path: List[str] = Field(
        description="Sequence of relationship types from root to this node"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity": {
                    "canonical_id": "bigquery:project.raw.source_users",
                    "entity_type": "table",
                    "name": "source_users",
                    "source_system": "bigquery",
                    "extracted_at": "2025-01-21T10:00:00Z",
                    "properties": {}
                },
                "depth": 1,
                "path": ["DERIVED_FROM"]
            }
        }
    )


class LineageResponse(BaseModel):
    """
    Lineage traversal response.

    Contains the complete lineage graph with nodes and relationships,
    including metadata about the traversal (direction, depth, truncation).
    """
    root_entity_id: str = Field(
        description="Canonical ID of the root entity for this lineage"
    )
    direction: str = Field(
        description="Traversal direction (upstream, downstream, both)"
    )
    max_depth: int = Field(
        description="Maximum depth traversed"
    )
    nodes: List[LineageNode] = Field(
        description="All nodes in the lineage graph"
    )
    relationships: List[RelationshipResponse] = Field(
        description="All relationships in the lineage graph"
    )
    total_nodes: int = Field(
        description="Total number of nodes found"
    )
    truncated: bool = Field(
        default=False,
        description="Whether results were truncated due to max_nodes limit"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "root_entity_id": "bigquery:project.analytics.users",
                "direction": "upstream",
                "max_depth": 3,
                "nodes": [
                    {
                        "entity": {
                            "canonical_id": "bigquery:project.raw.source_users",
                            "entity_type": "table",
                            "name": "source_users",
                            "source_system": "bigquery",
                            "extracted_at": "2025-01-21T10:00:00Z",
                            "properties": {}
                        },
                        "depth": 1,
                        "path": ["DERIVED_FROM"]
                    }
                ],
                "relationships": [
                    {
                        "source_id": "bigquery:project.analytics.users",
                        "target_id": "bigquery:project.raw.source_users",
                        "relationship_type": "DERIVED_FROM",
                        "properties": {}
                    }
                ],
                "total_nodes": 5,
                "truncated": False
            }
        }
    )


class SearchResultItem(BaseModel):
    """
    Single search result with relevance scoring.

    Combines entity data with search metadata (relevance score, matched fields).
    """
    entity: EntityResponse
    score: float = Field(
        ge=0.0,
        le=1.0,
        description="Relevance score (0.0 = lowest, 1.0 = highest/exact match)"
    )
    matched_fields: List[str] = Field(
        description="Fields that matched the search query (name, description, properties)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "entity": {
                    "canonical_id": "bigquery:project.analytics.users",
                    "entity_type": "table",
                    "name": "users",
                    "source_system": "bigquery",
                    "extracted_at": "2025-01-21T10:00:00Z",
                    "properties": {}
                },
                "score": 0.95,
                "matched_fields": ["name", "description"]
            }
        }
    )


class SearchResponse(BaseModel):
    """
    Search results response.

    Contains search results sorted by relevance with query metadata.
    """
    query: str = Field(
        description="Original search query"
    )
    results: List[SearchResultItem] = Field(
        description="Search results ordered by relevance score (descending)"
    )
    total: int = Field(
        description="Total number of results found"
    )
    took_ms: int = Field(
        description="Query execution time in milliseconds"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "query": "user table",
                "results": [
                    {
                        "entity": {
                            "canonical_id": "bigquery:project.analytics.users",
                            "entity_type": "table",
                            "name": "users",
                            "source_system": "bigquery",
                            "extracted_at": "2025-01-21T10:00:00Z",
                            "properties": {}
                        },
                        "score": 0.95,
                        "matched_fields": ["name"]
                    }
                ],
                "total": 12,
                "took_ms": 45
            }
        }
    )


class GraphStatistics(BaseModel):
    """
    Overall graph statistics.

    Provides counts and distributions for entities, relationships, and source systems.
    """
    total_entities: int = Field(
        description="Total number of entities in the graph"
    )
    total_relationships: int = Field(
        description="Total number of relationships in the graph"
    )
    entity_counts: Dict[str, int] = Field(
        description="Count of entities by type"
    )
    relationship_counts: Dict[str, int] = Field(
        description="Count of relationships by type"
    )
    source_system_counts: Dict[str, int] = Field(
        description="Count of entities by source system"
    )
    last_extraction: Optional[str] = Field(
        default=None,
        description="ISO 8601 timestamp of most recent extraction"
    )
    avg_edges_per_node: Optional[float] = Field(
        default=None,
        description="Average number of edges per node (graph density)"
    )
    cross_system_links: Optional[int] = Field(
        default=None,
        description="Number of SAME_AS relationships across source systems"
    )
    isolated_nodes: Optional[int] = Field(
        default=None,
        description="Number of nodes with zero relationships"
    )
    relationship_confidence: Optional[Dict[str, float]] = Field(
        default=None,
        description="Average confidence per relationship type"
    )
    usage_edges: Optional[int] = Field(
        default=None,
        description="Total QUERIED_TOGETHER edges from usage analysis"
    )
    avg_usage_frequency: Optional[float] = Field(
        default=None,
        description="Average co-occurrence frequency across usage edges"
    )
    density_target_progress: Optional[float] = Field(
        default=None,
        description="Progress toward 5+ edges/node target (avg_edges_per_node / 5.0)"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_entities": 12547,
                "total_relationships": 45892,
                "entity_counts": {
                    "table": 1250,
                    "column": 8500,
                    "dbt_model": 450,
                    "dataform_table": 200
                },
                "relationship_counts": {
                    "HAS_COLUMN": 8500,
                    "DERIVED_FROM": 2500,
                    "DEPENDS_ON": 650
                },
                "source_system_counts": {
                    "bigquery": 9750,
                    "dbt": 450,
                    "dataform": 200
                },
                "last_extraction": "2025-01-21T14:30:00Z",
                "avg_edges_per_node": 3.66,
                "cross_system_links": 42,
                "isolated_nodes": 150,
                "relationship_confidence": {
                    "HAS_COLUMN": 1.0,
                    "DERIVED_FROM": 0.85,
                    "DEPENDS_ON": 0.72
                }
            }
        }
    )


class HealthStatus(BaseModel):
    """
    Health check response.

    Provides overall health status and individual check results for debugging.
    """
    status: str = Field(
        description="Overall health status (healthy, degraded, unhealthy)"
    )
    storage_connected: bool = Field(
        description="Whether storage (Neo4j) is connected"
    )
    storage_type: str = Field(
        description="Type of storage backend"
    )
    neo4j_version: Optional[str] = Field(
        default=None,
        description="Neo4j database version"
    )
    checks: Dict[str, bool] = Field(
        description="Individual health checks (connection, query, write)"
    )
    timestamp: str = Field(
        description="ISO 8601 timestamp when health check was performed"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "storage_connected": True,
                "storage_type": "neo4j",
                "neo4j_version": "5.15.0",
                "checks": {
                    "api_responsive": True,
                    "neo4j_connection": True,
                    "neo4j_query": True,
                    "neo4j_write": True
                },
                "timestamp": "2025-01-21T15:00:00Z"
            }
        }
    )


# ============================================================================
# Feedback Response Models (Phase 21.6)
# ============================================================================

class FeedbackResponse(BaseModel):
    """Response after submitting feedback."""
    feedback_id: str = Field(description="Unique ID of the feedback event")
    status: str = Field(description="Status of the feedback submission")
    timestamp: str = Field(description="ISO 8601 timestamp")


class FeedbackStatsResponse(BaseModel):
    """Aggregated feedback statistics."""
    total_feedback: int = Field(description="Total feedback events in period")
    by_type: Dict[str, int] = Field(description="Feedback count by type")
    by_signal: Dict[str, int] = Field(description="Feedback count by signal")
    by_source: Dict[str, int] = Field(description="Feedback count by source service")
    unique_users: int = Field(description="Distinct users who provided feedback")
    unprocessed_count: int = Field(default=0, description="Unprocessed feedback events")
    relationships_adjusted: int = Field(default=0, description="Relationships with adjusted confidence")
    patterns_created: int = Field(default=0, description="Patterns discovered from feedback")
    period_days: int = Field(description="Period in days for these stats")


# ============================================================================
# Pattern Template Response Models (Phase 21.8)
# ============================================================================

class PatternParameter(BaseModel):
    """Parameter definition for a pattern template."""
    name: str = Field(description="Parameter name")
    type: str = Field(description="Parameter type (string, integer, float)")
    description: str = Field(description="Parameter description")
    required: bool = Field(default=False, description="Whether parameter is required")
    default: Optional[Any] = Field(default=None, description="Default value")
    suggestions_key: Optional[str] = Field(default=None, description="Key into /patterns/suggestions for lookahead values")


class PatternTemplate(BaseModel):
    """Definition of a reusable pattern template."""
    id: str = Field(description="Template ID")
    name: str = Field(description="Human-readable name")
    description: str = Field(description="Description of what this pattern finds")
    category: str = Field(description="Category (governance, quality, discovery)")
    parameters: List[PatternParameter] = Field(description="Template parameters")


class PatternTemplateListResponse(BaseModel):
    """List of available pattern templates."""
    templates: List[PatternTemplate] = Field(description="Available templates")
    total: int = Field(description="Total number of templates")


class PatternMatch(BaseModel):
    """A single match from pattern execution."""
    entity_id: Optional[str] = Field(default=None, description="Entity ID")
    entity_type: Optional[str] = Field(default=None, description="Entity type")
    name: Optional[str] = Field(default=None, description="Entity name")
    properties: Dict[str, Any] = Field(default_factory=dict, description="Match properties")


class PatternExecutionResponse(BaseModel):
    """Result of executing a pattern template."""
    template_id: str = Field(description="Template that was executed")
    matches: List[PatternMatch] = Field(description="Pattern matches")
    total: int = Field(description="Total number of matches")
    took_ms: int = Field(description="Execution time in milliseconds")


class PatternSuggestionsResponse(BaseModel):
    """Available suggestion values for pattern parameters."""
    entity_type: List[str] = Field(default_factory=list, description="Available entity types")
    source_system: List[str] = Field(default_factory=list, description="Available source systems")
    tag_category: List[str] = Field(default_factory=list, description="Available tag categories")


# ============================================================================
# Impact Analysis Response Models (Phase 21.8)
# ============================================================================

class ImpactedEntity(BaseModel):
    """An entity affected by changes to a root entity."""
    entity_id: str = Field(description="Affected entity ID")
    entity_type: Optional[str] = Field(default=None, description="Entity type")
    name: Optional[str] = Field(default=None, description="Entity name")
    depth: int = Field(description="Distance from root entity")
    path_confidence: float = Field(description="Cumulative path confidence")
    tags: List[str] = Field(default_factory=list, description="Tag categories on this entity")


class ImpactAnalysisResponse(BaseModel):
    """Result of impact analysis for an entity."""
    root_entity_id: str = Field(description="Entity changes originate from")
    affected_entities: List[ImpactedEntity] = Field(description="Downstream affected entities")
    total_affected: int = Field(description="Total affected entities")
    max_depth: int = Field(description="Maximum depth searched")
    took_ms: int = Field(description="Execution time in milliseconds")


class ErrorResponse(BaseModel):
    """
    Standard error response.

    Provides structured error information for debugging and user feedback.
    """
    error: str = Field(
        description="Human-readable error message"
    )
    detail: Optional[str] = Field(
        default=None,
        description="Additional error details (stack trace, context)"
    )
    error_code: Optional[str] = Field(
        default=None,
        description="Machine-readable error code"
    )
    timestamp: str = Field(
        description="ISO 8601 timestamp when error occurred"
    )
    request_id: Optional[str] = Field(
        default=None,
        description="Request ID for tracing across logs"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error": "Entity not found",
                "detail": "No entity with ID 'bigquery:project.dataset.unknown_table'",
                "error_code": "ENTITY_NOT_FOUND",
                "timestamp": "2025-01-21T15:00:00Z",
                "request_id": "550e8400-e29b-41d4-a716-446655440000"
            }
        }
    )
