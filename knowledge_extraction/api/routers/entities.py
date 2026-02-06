"""
Entity API endpoints.

This module defines FastAPI routes for entity operations including listing,
retrieving, and querying entity relationships.
"""

from typing import List, Optional
from urllib.parse import unquote
from fastapi import APIRouter, Depends, Query, Path

from ..models.requests import EntityFilterParams, PaginationParams
from ..models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse
)
from ..models.common import EntityTypeFilter
from ..services.entity_service import EntityService
from ..dependencies import get_entity_service


router = APIRouter(
    prefix="/entities",
    tags=["entities"],
    responses={
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"}
    }
)


@router.get(
    "/",
    response_model=PaginatedEntitiesResponse,
    summary="List entities",
    description="""
    List entities with optional filtering and pagination.

    Supports filtering by:
    - Entity type (table, column, model, etc.)
    - Source system (bigquery, dbt, dataform, etc.)
    - Name pattern (case-insensitive substring match)
    - Tag presence
    - Creation timestamp

    Results are paginated with configurable offset and limit.
    """,
    response_description="Paginated list of entities with metadata"
)
async def list_entities(
    entity_type: Optional[List[EntityTypeFilter]] = Query(
        default=None,
        description="Filter by entity types (can specify multiple)"
    ),
    source_system: Optional[List[str]] = Query(
        default=None,
        description="Filter by source systems"
    ),
    name_contains: Optional[str] = Query(
        default=None,
        min_length=1,
        max_length=500,
        description="Filter by name (case-insensitive substring match)"
    ),
    has_tag: Optional[str] = Query(
        default=None,
        description="Filter entities that have this tag"
    ),
    created_after: Optional[str] = Query(
        default=None,
        description="ISO 8601 timestamp - entities created after this time"
    ),
    sort_by: str = Query(
        default="name",
        description="Field to sort by (name, created_at, entity_type)"
    ),
    sort_order: str = Query(
        default="asc",
        regex="^(asc|desc)$",
        description="Sort order (asc or desc)"
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of items to skip"
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
        description="Max items to return per page"
    ),
    entity_service: EntityService = Depends(get_entity_service)
) -> PaginatedEntitiesResponse:
    """List entities with filtering and pagination."""

    # Build filter params
    from ..models.common import SortOrder
    filters = EntityFilterParams(
        entity_type=entity_type,
        source_system=source_system,
        name_contains=name_contains,
        has_tag=has_tag,
        created_after=created_after,
        sort_by=sort_by,
        sort_order=SortOrder(sort_order)
    )

    # Build pagination params
    pagination = PaginationParams(
        offset=offset,
        limit=limit
    )

    return await entity_service.list_entities(filters, pagination)


@router.get(
    "/{entity_id}",
    response_model=EntityResponse,
    summary="Get entity by ID",
    description="""
    Retrieve a single entity by its canonical ID.

    The entity ID should be URL-encoded if it contains special characters
    (e.g., colons in "bigquery:project.dataset.table").

    Returns 404 if entity not found.
    """,
    responses={
        200: {
            "description": "Entity found",
            "model": EntityResponse
        },
        404: {
            "description": "Entity not found"
        }
    }
)
async def get_entity(
    entity_id: str = Path(
        ...,
        description="Canonical entity ID (URL-encoded if contains special characters)",
        examples=["bigquery:my-project.analytics.users"]
    ),
    entity_service: EntityService = Depends(get_entity_service)
) -> EntityResponse:
    """Get entity by canonical ID."""

    # URL decode the entity ID
    decoded_id = unquote(entity_id)

    return await entity_service.get_entity(decoded_id)


@router.get(
    "/{entity_id}/relationships",
    response_model=EntityWithRelationshipsResponse,
    summary="Get entity relationships",
    description="""
    Get all relationships for an entity.

    Supports filtering by:
    - Direction (incoming, outgoing, or both)
    - Relationship type

    Results are paginated.
    """,
    response_description="Entity with its relationships"
)
async def get_entity_relationships(
    entity_id: str = Path(
        ...,
        description="Canonical entity ID (URL-encoded)"
    ),
    direction: str = Query(
        default="both",
        regex="^(incoming|outgoing|both)$",
        description="Relationship direction to include"
    ),
    relationship_type: Optional[List[str]] = Query(
        default=None,
        description="Filter by relationship types"
    ),
    min_confidence: float = Query(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold for returned relationships"
    ),
    sort_by: str = Query(
        default="relationship_type",
        description="Field to sort by (relationship_type, confidence)"
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of relationships to skip"
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
        description="Max relationships to return"
    ),
    entity_service: EntityService = Depends(get_entity_service)
) -> EntityWithRelationshipsResponse:
    """Get entity with its relationships."""

    # URL decode the entity ID
    decoded_id = unquote(entity_id)

    return await entity_service.get_entity_relationships(
        entity_id=decoded_id,
        direction=direction,
        relationship_types=relationship_type,
        min_confidence=min_confidence,
        sort_by=sort_by,
        offset=offset,
        limit=limit
    )
