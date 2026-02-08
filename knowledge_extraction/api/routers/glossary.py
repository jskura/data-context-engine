"""
Glossary API endpoints.

This module defines FastAPI routes for business glossary operations including
listing glossaries, categories, terms, and their relationships (synonyms,
related terms, definitions).

These endpoints are specific to Dataplex Business Glossary entities extracted
by the DataplexGlossaryExtractor (Phase 8).

Note on URL encoding: Entity IDs (glossary_id, term_id, category_id) contain
forward slashes which conflict with URL path routing. Routes that accept IDs
with sub-resource paths use {id:path} converters and strip known suffixes.
"""

from typing import List, Optional
from urllib.parse import unquote
from fastapi import APIRouter, Depends, Query, Path, HTTPException

from ..models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    RelationshipResponse,
)
from ..services.glossary_service import GlossaryService
from ..dependencies import get_glossary_service


router = APIRouter(
    prefix="/glossary",
    tags=["glossary"],
    responses={
        404: {"description": "Glossary entity not found"},
        500: {"description": "Internal server error"}
    }
)


# =============================================================================
# Glossary Endpoints
# =============================================================================

@router.get(
    "/glossaries",
    response_model=PaginatedEntitiesResponse,
    summary="List glossaries",
    description="""
    List all business glossaries in the knowledge graph.

    Glossaries are top-level containers that organize business terms
    and categories. Each glossary typically represents a domain or
    organizational unit.
    """,
    response_description="Paginated list of glossary entities"
)
async def list_glossaries(
    name_contains: Optional[str] = Query(
        default=None,
        description="Filter by name (case-insensitive substring match)"
    ),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
    limit: int = Query(default=100, ge=1, le=500, description="Max items to return"),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """List all glossaries."""
    return await glossary_service.list_glossaries(
        name_contains=name_contains,
        offset=offset,
        limit=limit
    )


@router.get(
    "/glossaries/{glossary_id:path}/categories",
    response_model=PaginatedEntitiesResponse,
    summary="List categories in glossary",
    description="""
    List all categories within a specific glossary.

    Categories are hierarchical containers for organizing terms.
    Results include the category hierarchy (nesting level, parent category).
    """,
    response_description="Paginated list of category entities"
)
async def list_glossary_categories(
    glossary_id: str = Path(..., description="Glossary canonical ID"),
    include_nested: bool = Query(
        default=True,
        description="Include nested subcategories (up to 3 levels)"
    ),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """List categories in a glossary."""
    decoded_id = unquote(glossary_id)
    return await glossary_service.list_glossary_categories(
        glossary_id=decoded_id,
        include_nested=include_nested,
        offset=offset,
        limit=limit
    )


@router.get(
    "/glossaries/{glossary_id:path}/terms",
    response_model=PaginatedEntitiesResponse,
    summary="List terms in glossary",
    description="""
    List all terms within a specific glossary.

    Optionally filter by category. Terms include properties like
    abbreviation, synonym count, and related term count.
    """,
    response_description="Paginated list of term entities"
)
async def list_glossary_terms(
    glossary_id: str = Path(..., description="Glossary canonical ID"),
    category_id: Optional[str] = Query(
        default=None,
        description="Filter by category ID"
    ),
    name_contains: Optional[str] = Query(
        default=None,
        description="Filter by term name (case-insensitive)"
    ),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """List terms in a glossary."""
    decoded_id = unquote(glossary_id)
    decoded_category = unquote(category_id) if category_id else None
    return await glossary_service.list_glossary_terms(
        glossary_id=decoded_id,
        category_id=decoded_category,
        name_contains=name_contains,
        offset=offset,
        limit=limit
    )


@router.get(
    "/glossaries/{glossary_id:path}",
    response_model=EntityResponse,
    summary="Get glossary by ID",
    description="""
    Retrieve a single glossary by its canonical ID.

    Returns the glossary entity with its properties including
    category count and term count statistics.
    """,
    responses={
        200: {"description": "Glossary found", "model": EntityResponse},
        404: {"description": "Glossary not found"}
    }
)
async def get_glossary(
    glossary_id: str = Path(
        ...,
        description="Glossary canonical ID (URL-encoded if contains special characters)"
    ),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> EntityResponse:
    """Get glossary by ID."""
    decoded_id = unquote(glossary_id)
    return await glossary_service.get_glossary(decoded_id)


# =============================================================================
# Term Endpoints
# =============================================================================

@router.get(
    "/terms/{term_id:path}/synonyms",
    response_model=PaginatedEntitiesResponse,
    summary="Get term synonyms",
    description="""
    Get all synonym terms for a given term.

    Synonyms are bidirectional equivalence relationships (SYNONYM_OF)
    between terms. For example, "Customer" and "Client" might be synonyms.
    """,
    response_description="List of synonym term entities"
)
async def get_term_synonyms(
    term_id: str = Path(..., description="Term canonical ID"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """Get synonyms for a term."""
    decoded_id = unquote(term_id)
    return await glossary_service.get_term_synonyms(
        term_id=decoded_id,
        offset=offset,
        limit=limit
    )


@router.get(
    "/terms/{term_id:path}/related",
    response_model=PaginatedEntitiesResponse,
    summary="Get related terms",
    description="""
    Get all terms related to a given term.

    Related terms are conceptual associations (RELATED_TO) that aren't
    synonyms. For example, "Revenue" might be related to "Sales".
    """,
    response_description="List of related term entities"
)
async def get_related_terms(
    term_id: str = Path(..., description="Term canonical ID"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """Get related terms."""
    decoded_id = unquote(term_id)
    return await glossary_service.get_related_terms(
        term_id=decoded_id,
        offset=offset,
        limit=limit
    )


@router.get(
    "/terms/{term_id:path}/definitions",
    response_model=List[RelationshipResponse],
    summary="Get term definitions",
    description="""
    Get all data assets that this term defines.

    Definitions are links (DEFINES relationship) from business terms
    to physical data assets (tables, columns). This enables understanding
    what a business term means in terms of actual data.

    Example: "Customer Lifetime Value" DEFINES analytics.customers.clv
    """,
    response_description="List of definition relationships to data assets"
)
async def get_term_definitions(
    term_id: str = Path(..., description="Term canonical ID"),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> List[RelationshipResponse]:
    """Get assets that this term defines."""
    decoded_id = unquote(term_id)
    return await glossary_service.get_term_definitions(decoded_id)


@router.get(
    "/terms/{term_id:path}",
    response_model=EntityResponse,
    summary="Get term by ID",
    description="""
    Retrieve a single business term by its canonical ID.

    Returns the term entity with its properties including
    description, abbreviation, and relationship counts.
    """,
    responses={
        200: {"description": "Term found", "model": EntityResponse},
        404: {"description": "Term not found"}
    }
)
async def get_term(
    term_id: str = Path(
        ...,
        description="Term canonical ID (URL-encoded if contains special characters)"
    ),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> EntityResponse:
    """Get term by ID."""
    decoded_id = unquote(term_id)
    return await glossary_service.get_term(decoded_id)


# =============================================================================
# Category Endpoints
# =============================================================================

@router.get(
    "/categories/{category_id:path}/terms",
    response_model=PaginatedEntitiesResponse,
    summary="List terms in category",
    description="""
    List all terms that belong to a specific category.

    Terms are linked to categories via CATEGORIZED_IN relationships.
    """,
    response_description="Paginated list of term entities"
)
async def list_category_terms(
    category_id: str = Path(..., description="Category canonical ID"),
    include_subcategories: bool = Query(
        default=False,
        description="Include terms from subcategories"
    ),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """List terms in a category."""
    decoded_id = unquote(category_id)
    return await glossary_service.list_category_terms(
        category_id=decoded_id,
        include_subcategories=include_subcategories,
        offset=offset,
        limit=limit
    )


@router.get(
    "/categories/{category_id:path}",
    response_model=EntityResponse,
    summary="Get category by ID",
    description="""
    Retrieve a single glossary category by its canonical ID.

    Returns the category entity with its properties including
    nesting level and parent category information.
    """,
    responses={
        200: {"description": "Category found", "model": EntityResponse},
        404: {"description": "Category not found"}
    }
)
async def get_category(
    category_id: str = Path(
        ...,
        description="Category canonical ID (URL-encoded if contains special characters)"
    ),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> EntityResponse:
    """Get category by ID."""
    decoded_id = unquote(category_id)
    return await glossary_service.get_category(decoded_id)


# =============================================================================
# Search Endpoints
# =============================================================================

@router.get(
    "/search",
    response_model=PaginatedEntitiesResponse,
    summary="Search glossary entities",
    description="""
    Search across all glossary entities (glossaries, categories, terms).

    Searches in name, display_name, description, and abbreviation fields.
    Results are ranked by relevance.
    """,
    response_description="Search results"
)
async def search_glossary(
    q: str = Query(
        ...,
        min_length=1,
        max_length=500,
        description="Search query"
    ),
    entity_type: Optional[str] = Query(
        default=None,
        pattern="^(glossary|glossary_category|glossary_term)$",
        description="Filter by entity type"
    ),
    limit: int = Query(default=50, ge=1, le=200),
    glossary_service: GlossaryService = Depends(get_glossary_service)
) -> PaginatedEntitiesResponse:
    """Search glossary entities."""
    return await glossary_service.search_glossary(
        query=q,
        entity_type=entity_type,
        limit=limit
    )
