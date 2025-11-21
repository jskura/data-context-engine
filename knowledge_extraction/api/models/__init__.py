"""
API data models for the Graph Exploration REST API.

This package contains Pydantic models for request validation and response
serialization, organized into:
- common: Enums and shared models
- requests: Request body and query parameter models
- responses: Response models with examples
"""

from .common import (
    EntityTypeFilter,
    RelationshipTypeFilter,
    SortOrder,
    LineageDirection,
)
from .requests import (
    PaginationParams,
    EntityFilterParams,
    SearchRequest,
    LineageRequest,
    AdvancedSearchRequest,
)
from .responses import (
    EntityResponse,
    RelationshipResponse,
    EntityWithRelationshipsResponse,
    PaginatedEntitiesResponse,
    LineageNode,
    LineageResponse,
    SearchResultItem,
    SearchResponse,
    GraphStatistics,
    HealthStatus,
    ErrorResponse,
)

__all__ = [
    # Enums
    "EntityTypeFilter",
    "RelationshipTypeFilter",
    "SortOrder",
    "LineageDirection",
    # Request models
    "PaginationParams",
    "EntityFilterParams",
    "SearchRequest",
    "LineageRequest",
    "AdvancedSearchRequest",
    # Response models
    "EntityResponse",
    "RelationshipResponse",
    "EntityWithRelationshipsResponse",
    "PaginatedEntitiesResponse",
    "LineageNode",
    "LineageResponse",
    "SearchResultItem",
    "SearchResponse",
    "GraphStatistics",
    "HealthStatus",
    "ErrorResponse",
]
