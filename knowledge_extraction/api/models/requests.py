"""
Request models for the Graph Exploration API.

This module defines Pydantic models for validating and parsing API request
parameters, including query params, path params, and request bodies.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

from .common import EntityTypeFilter, RelationshipTypeFilter, SortOrder


class PaginationParams(BaseModel):
    """
    Pagination parameters for list endpoints.

    Used across multiple endpoints to provide consistent pagination behavior.
    """
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of items to skip (for pagination)"
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=1000,
        description="Maximum number of items to return per page"
    )


class EntityFilterParams(BaseModel):
    """
    Filtering parameters for entity queries.

    Supports filtering by type, source system, name patterns, tags, and timestamps.
    All filters are optional and can be combined (AND logic).
    """
    entity_type: Optional[List[EntityTypeFilter]] = Field(
        default=None,
        description="Filter by one or more entity types (OR logic within this filter)"
    )
    source_system: Optional[List[str]] = Field(
        default=None,
        description="Filter by source system (e.g., 'bigquery', 'dbt', 'dataform')"
    )
    name_contains: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Case-insensitive substring match on entity name"
    )
    has_tag: Optional[str] = Field(
        default=None,
        description="Filter entities that have this tag"
    )
    created_after: Optional[str] = Field(
        default=None,
        description="ISO 8601 timestamp - return entities created after this time"
    )
    sort_by: str = Field(
        default="name",
        description="Field to sort by (name, created_at, entity_type)"
    )
    sort_order: SortOrder = Field(
        default=SortOrder.ASC,
        description="Sort order (asc or desc)"
    )


class SearchRequest(BaseModel):
    """
    Full-text search request.

    Searches entity names, descriptions, and optionally properties for the query string.
    """
    query: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Search query string"
    )
    entity_types: Optional[List[EntityTypeFilter]] = Field(
        default=None,
        description="Limit search to specific entity types"
    )
    limit: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Maximum number of results to return"
    )
    include_properties: bool = Field(
        default=True,
        description="Search in entity properties, not just name and description"
    )
    fuzzy: bool = Field(
        default=False,
        description="Enable fuzzy matching (slower, more lenient)"
    )


class LineageRequest(BaseModel):
    """
    Lineage traversal request.

    CRITICAL: max_nodes parameter added per security analysis to prevent
    memory exhaustion on large graph traversals.

    Example:
        For a table with high fanout (100 dependencies per level), depth=10
        could return 100^10 nodes. The max_nodes limit provides a safety valve.
    """
    max_depth: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum traversal depth from root entity"
    )
    max_nodes: int = Field(
        default=1000,
        ge=1,
        le=5000,
        description=(
            "Maximum number of nodes to return (safety limit). "
            "If limit is hit, response will include 'truncated: true'"
        )
    )
    relationship_types: Optional[List[RelationshipTypeFilter]] = Field(
        default=None,
        description="Only traverse these relationship types (filters edges)"
    )
    include_properties: bool = Field(
        default=True,
        description="Include full entity properties in response (vs just IDs)"
    )


class AdvancedSearchRequest(BaseModel):
    """
    Advanced search with multiple filter criteria.

    Combines multiple search criteria with AND logic. More powerful than
    simple full-text search but requires more specific parameters.
    """
    name: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Entity name pattern (case-insensitive substring match)"
    )
    description: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Description pattern (case-insensitive substring match)"
    )
    entity_types: Optional[List[EntityTypeFilter]] = Field(
        default=None,
        description="Filter by entity types"
    )
    properties: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Key-value pairs to match in entity properties (exact match)"
    )
    has_relationship: Optional[RelationshipTypeFilter] = Field(
        default=None,
        description="Filter entities that have at least one relationship of this type"
    )
    limit: int = Field(
        default=100,
        ge=1,
        le=1000,
        description="Maximum number of results to return"
    )
