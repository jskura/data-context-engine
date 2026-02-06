"""
Search API endpoints.

This module defines FastAPI routes for full-text search and advanced search
operations across entities in the knowledge graph.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Body

from ..models.requests import SearchRequest, AdvancedSearchRequest
from ..models.responses import SearchResponse
from ..models.common import EntityTypeFilter
from ..services.search_service import SearchService
from ..dependencies import get_search_service


router = APIRouter(
    prefix="/search",
    tags=["search"],
    responses={
        400: {"description": "Invalid search query"},
        500: {"description": "Internal server error"}
    }
)


@router.get(
    "/",
    response_model=SearchResponse,
    summary="Full-text search",
    description="""
    Perform full-text search across entities.

    Searches entity names, descriptions, and optionally properties for the query string.

    **Security**: Query is automatically sanitized to prevent injection attacks.

    Results are ordered by relevance score (0.0 = low relevance, 1.0 = exact match).

    Example: `?q=user table&entity_types=table,view&limit=20`
    """,
    response_description="Search results with relevance scores"
)
async def search_entities(
    q: str = Query(
        ...,
        min_length=1,
        max_length=500,
        description="Search query string",
        examples=["user table", "customer data", "revenue metric"]
    ),
    entity_types: Optional[List[EntityTypeFilter]] = Query(
        default=None,
        description="Limit search to specific entity types"
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=500,
        description="Maximum results to return"
    ),
    include_properties: bool = Query(
        default=True,
        description="Search in entity properties (not just name/description)"
    ),
    fuzzy: bool = Query(
        default=False,
        description="Enable fuzzy matching (slower, more lenient)"
    ),
    user_role: Optional[str] = Query(
        default=None,
        description="User role for personalization (sales, marketing, finance, engineering)"
    ),
    search_service: SearchService = Depends(get_search_service)
) -> SearchResponse:
    """Perform full-text search."""

    # Build search request
    request = SearchRequest(
        query=q,
        entity_types=entity_types,
        limit=limit,
        include_properties=include_properties,
        fuzzy=fuzzy
    )

    return await search_service.full_text_search(request)


@router.post(
    "/advanced",
    response_model=SearchResponse,
    summary="Advanced search",
    description="""
    Perform advanced search with multiple filter criteria.

    Combines multiple search criteria with AND logic. More precise than
    simple full-text search but requires more specific parameters.

    All filters are optional, but at least one should be provided for meaningful results.

    Example request body:
    ```json
    {
      "name": "user",
      "entity_types": ["table", "view"],
      "properties": {"dataset": "analytics"},
      "has_relationship": "HAS_COLUMN",
      "limit": 100
    }
    ```
    """,
    response_description="Search results matching all criteria"
)
async def advanced_search(
    request: AdvancedSearchRequest = Body(
        ...,
        description="Advanced search request with multiple filter criteria"
    ),
    search_service: SearchService = Depends(get_search_service)
) -> SearchResponse:
    """Perform advanced search with multiple filters."""

    return await search_service.advanced_search(request)
