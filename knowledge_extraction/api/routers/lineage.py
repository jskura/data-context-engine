"""
Lineage API endpoints.

This module defines FastAPI routes for lineage traversal operations including
upstream and downstream lineage queries.
"""

from typing import List, Optional
from urllib.parse import unquote
from fastapi import APIRouter, Depends, Query, Path

from ..models.requests import LineageRequest
from ..models.responses import LineageResponse
from ..models.common import LineageDirection, RelationshipTypeFilter
from ..services.lineage_service import LineageService
from ..dependencies import get_lineage_service


router = APIRouter(
    prefix="/lineage",
    tags=["lineage"],
    responses={
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"}
    }
)


@router.get(
    "/{entity_id}/upstream",
    response_model=LineageResponse,
    summary="Get upstream lineage",
    description="""
    Get upstream lineage for an entity (entities this entity depends on).

    Traverses incoming relationships to find all ancestors up to max_depth.

    **IMPORTANT**: Results are limited to max_nodes for safety. If the limit
    is hit, the response will include "truncated": true.

    Example: For a dbt model, upstream lineage shows source tables and intermediate models.
    """,
    response_description="Upstream lineage graph with nodes and relationships"
)
async def get_upstream_lineage(
    entity_id: str = Path(
        ...,
        description="Root entity canonical ID (URL-encoded)"
    ),
    max_depth: int = Query(
        default=5,
        ge=1,
        le=10,
        description="Maximum traversal depth"
    ),
    max_nodes: int = Query(
        default=1000,
        ge=1,
        le=5000,
        description="Maximum nodes to return (safety limit)"
    ),
    relationship_types: Optional[List[RelationshipTypeFilter]] = Query(
        default=None,
        description="Only traverse these relationship types"
    ),
    min_confidence: float = Query(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold for traversal edges"
    ),
    include_properties: bool = Query(
        default=True,
        description="Include full entity properties in response"
    ),
    lineage_service: LineageService = Depends(get_lineage_service)
) -> LineageResponse:
    """Get upstream lineage (dependencies)."""

    # URL decode the entity ID
    decoded_id = unquote(entity_id)

    # Build lineage request
    request = LineageRequest(
        max_depth=max_depth,
        max_nodes=max_nodes,
        relationship_types=relationship_types,
        include_properties=include_properties
    )

    return await lineage_service.get_lineage(
        entity_id=decoded_id,
        direction=LineageDirection.UPSTREAM,
        request=request,
        min_confidence=min_confidence
    )


@router.get(
    "/{entity_id}/downstream",
    response_model=LineageResponse,
    summary="Get downstream lineage",
    description="""
    Get downstream lineage for an entity (entities that depend on this entity).

    Traverses outgoing relationships to find all descendants up to max_depth.

    **IMPORTANT**: Results are limited to max_nodes for safety. If the limit
    is hit, the response will include "truncated": true.

    Example: For a source table, downstream lineage shows all models and tables derived from it.
    """,
    response_description="Downstream lineage graph with nodes and relationships"
)
async def get_downstream_lineage(
    entity_id: str = Path(
        ...,
        description="Root entity canonical ID (URL-encoded)"
    ),
    max_depth: int = Query(
        default=5,
        ge=1,
        le=10,
        description="Maximum traversal depth"
    ),
    max_nodes: int = Query(
        default=1000,
        ge=1,
        le=5000,
        description="Maximum nodes to return (safety limit)"
    ),
    relationship_types: Optional[List[RelationshipTypeFilter]] = Query(
        default=None,
        description="Only traverse these relationship types"
    ),
    min_confidence: float = Query(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold for traversal edges"
    ),
    include_properties: bool = Query(
        default=True,
        description="Include full entity properties in response"
    ),
    lineage_service: LineageService = Depends(get_lineage_service)
) -> LineageResponse:
    """Get downstream lineage (dependents)."""

    # URL decode the entity ID
    decoded_id = unquote(entity_id)

    # Build lineage request
    request = LineageRequest(
        max_depth=max_depth,
        max_nodes=max_nodes,
        relationship_types=relationship_types,
        include_properties=include_properties
    )

    return await lineage_service.get_lineage(
        entity_id=decoded_id,
        direction=LineageDirection.DOWNSTREAM,
        request=request,
        min_confidence=min_confidence
    )
