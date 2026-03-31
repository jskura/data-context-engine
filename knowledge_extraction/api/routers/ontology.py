"""
Ontology Editor API endpoints.

This module defines FastAPI routes for ontology CRUD operations and
export functionality, including glossaries, categories, terms, and
their relationships.

Endpoints:
    Glossaries:
        POST   /ontology/glossaries              Create glossary
        GET    /ontology/glossaries              List glossaries
        GET    /ontology/glossaries/{id}         Get glossary
        PUT    /ontology/glossaries/{id}         Update glossary
        DELETE /ontology/glossaries/{id}         Delete glossary

    Categories:
        POST   /ontology/glossaries/{id}/categories    Create category
        GET    /ontology/glossaries/{id}/categories    List categories
        GET    /ontology/categories/{id}               Get category
        PUT    /ontology/categories/{id}               Update category
        DELETE /ontology/categories/{id}               Delete category
        PUT    /ontology/categories/{id}/move          Move category

    Terms:
        POST   /ontology/glossaries/{id}/terms         Create term
        GET    /ontology/glossaries/{id}/terms         List terms
        GET    /ontology/terms/{id}                    Get term
        PUT    /ontology/terms/{id}                    Update term
        DELETE /ontology/terms/{id}                    Delete term

    Relationships:
        POST   /ontology/terms/{id}/synonyms           Add synonym
        DELETE /ontology/terms/{id}/synonyms/{tid}     Remove synonym
        POST   /ontology/terms/{id}/related            Add related term
        DELETE /ontology/terms/{id}/related/{tid}      Remove related
        POST   /ontology/terms/{id}/definitions        Add definition link
        DELETE /ontology/terms/{id}/definitions/{aid}  Remove definition

    Export:
        POST   /ontology/glossaries/{id}/export        Export glossary
        GET    /ontology/exporters                     List exporters
"""

from typing import Optional
from urllib.parse import unquote
from datetime import datetime
import uuid

from fastapi import APIRouter, Depends, Query, Path, HTTPException, Response
from fastapi.responses import StreamingResponse
import io

from ..models.ontology_requests import (
    CreateGlossaryRequest,
    UpdateGlossaryRequest,
    CreateCategoryRequest,
    UpdateCategoryRequest,
    MoveCategoryRequest,
    CreateTermRequest,
    UpdateTermRequest,
    AddSynonymRequest,
    AddRelatedTermRequest,
    AddDefinitionLinkRequest,
    ExportRequest,
)
from ..models.ontology_responses import (
    GlossaryResponse,
    CategoryResponse,
    TermResponse,
    PaginatedGlossariesResponse,
    PaginatedCategoriesResponse,
    PaginatedTermsResponse,
    ExportersListResponse,
    ExporterInfo,
    ExportResultResponse,
    ValidationErrorResponse,
    ErrorResponse,
)
from ...ontology.service import OntologyEditorService
from ...ontology.repository import OntologyRepository
from ...ontology.exceptions import (
    OntologyNotFoundError,
    OntologyValidationError,
    OntologyDuplicateError,
    OntologyConcurrencyError,
    OntologyExportError,
)
from ...ontology.exporters import get_exporter_registry
from ..dependencies import get_neo4j_adapter


router = APIRouter(
    prefix="/ontology",
    tags=["ontology"],
    responses={
        400: {"model": ValidationErrorResponse, "description": "Validation error"},
        404: {"model": ErrorResponse, "description": "Entity not found"},
        409: {"model": ErrorResponse, "description": "Conflict (duplicate or concurrency)"},
        500: {"model": ErrorResponse, "description": "Internal server error"},
    }
)


def get_ontology_service() -> OntologyEditorService:
    """Get ontology service instance."""
    adapter = get_neo4j_adapter()
    repository = OntologyRepository(adapter)
    return OntologyEditorService(repository)


# =============================================================================
# Glossary Endpoints
# =============================================================================

@router.post(
    "/glossaries/import",
    response_model=dict,
    status_code=201,
    summary="Import a Dataplex glossary as an editable shadow",
)
def import_glossary(
    request: dict,
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Import a graph glossary (Dataplex-extracted) into the ontology editor."""
    graph_id = request.get("graph_glossary_id")
    if not graph_id:
        raise HTTPException(status_code=400, detail="graph_glossary_id is required")
    try:
        glossary, cat_count, term_count = service.import_from_graph(graph_id)
        return {
            "glossary": _glossary_to_response(glossary).model_dump(),
            "categories_imported": cat_count,
            "terms_imported": term_count,
        }
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyDuplicateError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post(
    "/glossaries",
    response_model=GlossaryResponse,
    status_code=201,
    summary="Create a new glossary",
    description="Create a new business glossary container.",
)
def create_glossary(
    request: CreateGlossaryRequest,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> GlossaryResponse:
    """Create a new glossary."""
    try:
        glossary = service.create_glossary(
            id=request.id,
            display_name=request.display_name,
            description=request.description,
            overview=request.overview,
        )
        return GlossaryResponse(
            id=glossary.id,
            display_name=glossary.display_name,
            description=glossary.description,
            overview=glossary.overview,
            created_at=glossary.created_at,
            updated_at=glossary.updated_at,
            version=glossary.version,
            source_type=glossary.source_type.value if hasattr(glossary.source_type, 'value') else str(glossary.source_type),
        )
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyDuplicateError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get(
    "/glossaries",
    response_model=PaginatedGlossariesResponse,
    summary="List glossaries",
    description="List all business glossaries with optional filtering.",
)
def list_glossaries(
    name_contains: Optional[str] = Query(None, description="Filter by name"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    limit: int = Query(100, ge=1, le=500, description="Max items"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> PaginatedGlossariesResponse:
    """List all glossaries."""
    glossaries, total = service.list_glossaries(
        offset=offset,
        limit=limit,
        name_contains=name_contains,
    )
    return PaginatedGlossariesResponse(
        items=[_glossary_to_response(g) for g in glossaries],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/glossaries/{glossary_id}",
    response_model=GlossaryResponse,
    summary="Get glossary by ID",
)
def get_glossary(
    glossary_id: str = Path(..., description="Glossary ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> GlossaryResponse:
    """Get a glossary by ID."""
    try:
        glossary = service.get_glossary(unquote(glossary_id))
        return _glossary_to_response(glossary)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put(
    "/glossaries/{glossary_id}",
    response_model=GlossaryResponse,
    summary="Update a glossary",
)
def update_glossary(
    glossary_id: str = Path(..., description="Glossary ID"),
    request: UpdateGlossaryRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> GlossaryResponse:
    """Update a glossary."""
    try:
        glossary = service.update_glossary(
            glossary_id=unquote(glossary_id),
            display_name=request.display_name,
            description=request.description,
            overview=request.overview,
            expected_version=request.expected_version,
        )
        return _glossary_to_response(glossary)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyConcurrencyError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete(
    "/glossaries/{glossary_id}",
    status_code=204,
    summary="Delete a glossary",
)
def delete_glossary(
    glossary_id: str = Path(..., description="Glossary ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Delete a glossary and all its contents."""
    try:
        service.delete_glossary(unquote(glossary_id))
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# =============================================================================
# Category Endpoints
# =============================================================================

@router.post(
    "/glossaries/{glossary_id}/categories",
    response_model=CategoryResponse,
    status_code=201,
    summary="Create a new category",
)
def create_category(
    glossary_id: str = Path(..., description="Glossary ID"),
    request: CreateCategoryRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> CategoryResponse:
    """Create a new category in a glossary."""
    try:
        category = service.create_category(
            glossary_id=unquote(glossary_id),
            id=request.id,
            display_name=request.display_name,
            description=request.description,
            overview=request.overview,
            parent_category_id=request.parent_category_id,
            contacts=request.contacts,
        )
        return _category_to_response(category)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyDuplicateError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get(
    "/glossaries/{glossary_id}/categories",
    response_model=PaginatedCategoriesResponse,
    summary="List categories in glossary",
)
def list_glossary_categories(
    glossary_id: str = Path(..., description="Glossary ID"),
    parent_id: Optional[str] = Query(None, description="Filter by parent (null = top-level)"),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> PaginatedCategoriesResponse:
    """List categories in a glossary."""
    categories, total = service.list_categories(
        glossary_id=unquote(glossary_id),
        parent_category_id=unquote(parent_id) if parent_id else None,
        offset=offset,
        limit=limit,
    )
    return PaginatedCategoriesResponse(
        items=[_category_to_response(c) for c in categories],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/categories/{category_id}",
    response_model=CategoryResponse,
    summary="Get category by ID",
)
def get_category(
    category_id: str = Path(..., description="Category ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> CategoryResponse:
    """Get a category by ID."""
    try:
        category = service.get_category(unquote(category_id))
        return _category_to_response(category)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put(
    "/categories/{category_id}",
    response_model=CategoryResponse,
    summary="Update a category",
)
def update_category(
    category_id: str = Path(..., description="Category ID"),
    request: UpdateCategoryRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> CategoryResponse:
    """Update a category."""
    try:
        category = service.update_category(
            category_id=unquote(category_id),
            display_name=request.display_name,
            description=request.description,
            overview=request.overview,
            contacts=request.contacts,
            expected_version=request.expected_version,
        )
        return _category_to_response(category)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyConcurrencyError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete(
    "/categories/{category_id}",
    status_code=204,
    summary="Delete a category",
)
def delete_category(
    category_id: str = Path(..., description="Category ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Delete a category and all its contents."""
    try:
        service.delete_category(unquote(category_id))
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put(
    "/categories/{category_id}/move",
    response_model=CategoryResponse,
    summary="Move category to new parent",
)
def move_category(
    category_id: str = Path(..., description="Category ID"),
    request: MoveCategoryRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> CategoryResponse:
    """Move a category to a new parent."""
    try:
        category = service.move_category(
            category_id=unquote(category_id),
            new_parent_id=request.new_parent_id,
        )
        return _category_to_response(category)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# =============================================================================
# Term Endpoints
# =============================================================================

@router.post(
    "/glossaries/{glossary_id}/terms",
    response_model=TermResponse,
    status_code=201,
    summary="Create a new term",
)
def create_term(
    glossary_id: str = Path(..., description="Glossary ID"),
    request: CreateTermRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> TermResponse:
    """Create a new term in a glossary."""
    try:
        term = service.create_term(
            glossary_id=unquote(glossary_id),
            id=request.id,
            display_name=request.display_name,
            description=request.description,
            abbreviation=request.abbreviation,
            overview=request.overview,
            category_id=request.category_id,
            contacts=request.contacts,
        )
        return _term_to_response(term)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyDuplicateError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get(
    "/glossaries/{glossary_id}/terms",
    response_model=PaginatedTermsResponse,
    summary="List terms in glossary",
)
def list_glossary_terms(
    glossary_id: str = Path(..., description="Glossary ID"),
    category_id: Optional[str] = Query(None, description="Filter by category"),
    name_contains: Optional[str] = Query(None, description="Filter by name"),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> PaginatedTermsResponse:
    """List terms in a glossary."""
    terms, total = service.list_terms(
        glossary_id=unquote(glossary_id),
        category_id=unquote(category_id) if category_id else None,
        name_contains=name_contains,
        offset=offset,
        limit=limit,
    )
    return PaginatedTermsResponse(
        items=[_term_to_response(t) for t in terms],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/terms/{term_id}",
    response_model=TermResponse,
    summary="Get term by ID",
)
def get_term(
    term_id: str = Path(..., description="Term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> TermResponse:
    """Get a term by ID."""
    try:
        term = service.get_term(unquote(term_id))
        return _term_to_response(term)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put(
    "/terms/{term_id}",
    response_model=TermResponse,
    summary="Update a term",
)
def update_term(
    term_id: str = Path(..., description="Term ID"),
    request: UpdateTermRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
) -> TermResponse:
    """Update a term."""
    try:
        term = service.update_term(
            term_id=unquote(term_id),
            display_name=request.display_name,
            description=request.description,
            abbreviation=request.abbreviation,
            overview=request.overview,
            contacts=request.contacts,
            expected_version=request.expected_version,
        )
        return _term_to_response(term)
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})
    except OntologyConcurrencyError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete(
    "/terms/{term_id}",
    status_code=204,
    summary="Delete a term",
)
def delete_term(
    term_id: str = Path(..., description="Term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Delete a term."""
    try:
        service.delete_term(unquote(term_id))
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


# =============================================================================
# Relationship Endpoints
# =============================================================================

@router.post(
    "/terms/{term_id}/synonyms",
    status_code=201,
    summary="Add synonym relationship",
)
def add_synonym(
    term_id: str = Path(..., description="Term ID"),
    request: AddSynonymRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Add a synonym relationship between terms."""
    try:
        service.add_synonym(unquote(term_id), request.target_term_id)
        return {"status": "created"}
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})


@router.delete(
    "/terms/{term_id}/synonyms/{target_id}",
    status_code=204,
    summary="Remove synonym relationship",
)
def remove_synonym(
    term_id: str = Path(..., description="Term ID"),
    target_id: str = Path(..., description="Target term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Remove a synonym relationship."""
    service.remove_synonym(unquote(term_id), unquote(target_id))


@router.get(
    "/terms/{term_id}/synonyms",
    response_model=PaginatedTermsResponse,
    summary="Get term synonyms",
)
def get_synonyms(
    term_id: str = Path(..., description="Term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> PaginatedTermsResponse:
    """Get all synonyms for a term."""
    try:
        synonyms = service.get_synonyms(unquote(term_id))
        return PaginatedTermsResponse(
            items=[_term_to_response(t) for t in synonyms],
            total=len(synonyms),
            offset=0,
            limit=len(synonyms),
        )
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post(
    "/terms/{term_id}/related",
    status_code=201,
    summary="Add related term relationship",
)
def add_related_term(
    term_id: str = Path(..., description="Term ID"),
    request: AddRelatedTermRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Add a related term relationship."""
    try:
        service.add_related_term(unquote(term_id), request.target_term_id)
        return {"status": "created"}
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})


@router.delete(
    "/terms/{term_id}/related/{target_id}",
    status_code=204,
    summary="Remove related term relationship",
)
def remove_related_term(
    term_id: str = Path(..., description="Term ID"),
    target_id: str = Path(..., description="Target term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Remove a related term relationship."""
    service.remove_related_term(unquote(term_id), unquote(target_id))


@router.get(
    "/terms/{term_id}/related",
    response_model=PaginatedTermsResponse,
    summary="Get related terms",
)
def get_related_terms(
    term_id: str = Path(..., description="Term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
) -> PaginatedTermsResponse:
    """Get all related terms for a term."""
    try:
        related = service.get_related_terms(unquote(term_id))
        return PaginatedTermsResponse(
            items=[_term_to_response(t) for t in related],
            total=len(related),
            offset=0,
            limit=len(related),
        )
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get(
    "/terms/{term_id}/definitions",
    summary="List definition links",
)
def list_definition_links(
    term_id: str = Path(..., description="Term ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Get all assets that this term defines."""
    return service.get_definition_links(unquote(term_id))


@router.post(
    "/terms/{term_id}/definitions",
    status_code=201,
    summary="Add definition link",
)
def add_definition_link(
    term_id: str = Path(..., description="Term ID"),
    request: AddDefinitionLinkRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Link a term to a data asset."""
    try:
        service.add_definition_link(unquote(term_id), request.asset_id)
        return {"status": "created"}
    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyValidationError as e:
        raise HTTPException(status_code=400, detail={"message": str(e), "errors": e.errors})


@router.delete(
    "/terms/{term_id}/definitions/{asset_id:path}",
    status_code=204,
    summary="Remove definition link",
)
def remove_definition_link(
    term_id: str = Path(..., description="Term ID"),
    asset_id: str = Path(..., description="Asset canonical ID"),
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Remove a definition link."""
    service.remove_definition_link(unquote(term_id), unquote(asset_id))


# =============================================================================
# Export Endpoints
# =============================================================================

@router.get(
    "/exporters",
    response_model=ExportersListResponse,
    summary="List available exporters",
)
def list_exporters() -> ExportersListResponse:
    """List all available export formats."""
    registry = get_exporter_registry()
    metadata_list = registry.get_all_metadata()

    return ExportersListResponse(
        exporters=[
            ExporterInfo(
                name=m.name,
                version=m.version,
                format=m.format.value,
                description=m.description,
                supported_options=m.supported_options,
            )
            for m in metadata_list
        ]
    )


@router.post(
    "/glossaries/{glossary_id}/export",
    summary="Export glossary",
    description="Export a glossary to the specified format. Returns the exported file.",
)
def export_glossary(
    glossary_id: str = Path(..., description="Glossary ID"),
    request: ExportRequest = ...,
    service: OntologyEditorService = Depends(get_ontology_service),
):
    """Export a glossary to the specified format."""
    try:
        # Get full glossary data
        glossary, categories, terms, relationships = service.get_full_glossary(
            unquote(glossary_id)
        )

        # Get exporter
        registry = get_exporter_registry()
        exporter = registry.get_exporter(request.format)

        if not exporter:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown export format: {request.format}"
            )

        # Validate config
        config_errors = exporter.validate_config(request.options)
        if config_errors:
            raise HTTPException(
                status_code=400,
                detail={"message": "Invalid export configuration", "errors": config_errors}
            )

        # Export
        result = exporter.export_glossary(
            glossary=glossary,
            categories=categories,
            terms=terms,
            relationships=relationships,
            config=request.options,
        )

        if not result.success:
            raise HTTPException(
                status_code=500,
                detail={"message": "Export failed", "errors": result.errors}
            )

        # Return file as streaming response
        return StreamingResponse(
            io.BytesIO(result.content),
            media_type=result.content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{result.filename}"',
                "X-Export-Stats": str(result.stats),
            }
        )

    except OntologyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OntologyExportError as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================================
# Helper Functions
# =============================================================================

def _glossary_to_response(glossary) -> GlossaryResponse:
    """Convert glossary model to response."""
    return GlossaryResponse(
        id=glossary.id,
        display_name=glossary.display_name,
        description=glossary.description,
        overview=glossary.overview,
        created_at=glossary.created_at,
        updated_at=glossary.updated_at,
        created_by=glossary.created_by,
        version=glossary.version,
        source_type=glossary.source_type.value if hasattr(glossary.source_type, 'value') else str(glossary.source_type),
    )


def _category_to_response(category) -> CategoryResponse:
    """Convert category model to response."""
    return CategoryResponse(
        id=category.id,
        glossary_id=category.glossary_id,
        display_name=category.display_name,
        description=category.description,
        overview=category.overview,
        parent_category_id=category.parent_category_id,
        nesting_level=category.nesting_level,
        created_at=category.created_at,
        updated_at=category.updated_at,
        version=category.version,
        contacts=category.contacts,
    )


def _term_to_response(term) -> TermResponse:
    """Convert term model to response."""
    return TermResponse(
        id=term.id,
        glossary_id=term.glossary_id,
        display_name=term.display_name,
        description=term.description,
        abbreviation=term.abbreviation,
        overview=term.overview,
        category_id=term.category_id,
        created_at=term.created_at,
        updated_at=term.updated_at,
        version=term.version,
        source_type=term.source_type.value if hasattr(term.source_type, 'value') else str(term.source_type),
        contacts=term.contacts,
    )


# =========================================================================
# Sync Endpoints
# =========================================================================

def _get_sync_config():
    """Load sync config from plugins.yaml. Returns None if not configured."""
    from pathlib import Path
    from ...manager.config_loader import ConfigLoader

    config_path = Path(__file__).parent.parent.parent.parent / "config" / "plugins.yaml"
    if not config_path.exists():
        return None
    try:
        config = ConfigLoader.load_from_file(config_path)
        return ConfigLoader.parse_sync_config(config)
    except Exception:
        return None


def _require_sync_config():
    """Get sync config or raise 503."""
    sync_config = _get_sync_config()
    if sync_config is None:
        raise HTTPException(
            status_code=503,
            detail="Sync not configured — add sync.dataplex section to config/plugins.yaml",
        )
    return sync_config


@router.get("/sync/health")
def sync_health():
    """Check Dataplex API connectivity and glossary existence."""
    sync_config = _require_sync_config()

    from ...ontology.sync.client import DataplexGlossaryClient

    client = DataplexGlossaryClient(sync_config)
    return client.check_connectivity()


@router.get("/sync/config")
def sync_config_read():
    """Read-only view of sync configuration (no secrets)."""
    sync_config = _require_sync_config()
    return {
        "project_id": sync_config.project_id,
        "location": sync_config.location,
        "auth_method": sync_config.auth_method,
        "glossary_mapping": sync_config.glossary_mapping,
        "max_backoff_seconds": sync_config.max_backoff_seconds,
        "max_sync_runs": sync_config.max_sync_runs,
    }


@router.post("/sync/push/{glossary_id}")
def sync_push(
    glossary_id: str = Path(..., description="Editor glossary ID to sync"),
    force: bool = Query(False, description="Sync all entities regardless of status"),
    include_relationships: bool = Query(True, description="Also sync EntryLinks"),
):
    """Push approved/modified entities to Dataplex."""
    sync_config = _require_sync_config()

    from ...ontology.sync.client import DataplexGlossaryClient
    from ...ontology.sync.engine import SyncEngine
    from ...ontology.sync.mapper import DataplexMapper

    adapter = get_neo4j_adapter()
    repository = OntologyRepository(adapter)

    dataplex_glossary_id = sync_config.get_target_glossary_id(glossary_id)
    if not dataplex_glossary_id:
        raise HTTPException(
            status_code=400,
            detail=f"Glossary '{glossary_id}' not in glossary_mapping",
        )

    client = DataplexGlossaryClient(sync_config)
    mapper = DataplexMapper(sync_config, dataplex_glossary_id)
    engine = SyncEngine(client, mapper, repository, sync_config)

    report = engine.push(
        glossary_id,
        force=force,
        include_relationships=include_relationships,
    )
    return report.to_dict()


@router.get("/sync/runs/{glossary_id}")
def sync_runs(
    glossary_id: str = Path(..., description="Editor glossary ID"),
    limit: int = Query(10, ge=1, le=50),
):
    """Get recent sync run history for a glossary."""
    _require_sync_config()

    adapter = get_neo4j_adapter()
    repository = OntologyRepository(adapter)
    return repository.get_sync_runs(glossary_id, limit=limit)


@router.get("/glossaries/{glossary_id}/sync-status-counts")
def sync_status_counts(glossary_id: str = Path(..., description="Editor glossary ID")):
    """Count terms by sync status for a glossary."""
    adapter = get_neo4j_adapter()
    repository = OntologyRepository(adapter)
    statuses = ["synced", "modified", "approved", "pending", "failed"]
    counts = {
        status: len(repository.get_terms_by_sync_status(glossary_id, status))
        for status in statuses
    }
    return counts


