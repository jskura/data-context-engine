"""
API router for NL2SQL Context Generation.

Provides REST endpoints for:
- Context generation from natural language questions
- Business term lookup
- SQL validation
- Example query retrieval

All endpoints support the four-layer traversal architecture
and multiple output formats (standard, google_ca, openai, anthropic).
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..dependencies import get_context_generator
from ...context import (
    ContextGenerator,
    ContextGenerateRequest,
    ContextGenerateResponse,
    TermLookupRequest,
    TermLookupResponse,
    SQLValidateRequest,
    SQLValidateResponse,
    ExampleQueryResponse,
)


router = APIRouter(prefix="/context", tags=["context"])


@router.post(
    "/generate",
    response_model=ContextGenerateResponse,
    summary="Generate context for a natural language question",
    description="""
    Generates comprehensive context for NL2SQL query generation.

    The endpoint performs a 7-step traversal:
    1. Extract business concepts from the question
    2. Match to glossary terms (Business Layer)
    3. Find semantic definitions (Semantic Layer)
    4. Resolve to logical models (Logical Layer)
    5. Map to physical columns (Physical Layer)
    6. Discover join paths
    7. Package for LLM consumption

    Supports multiple output formats:
    - standard: Default format with all context
    - google_ca: Google Conversational Analytics format
    - openai: OpenAI function calling format
    - anthropic: Anthropic Claude XML format
    """,
)
async def generate_context(
    request: ContextGenerateRequest,
    generator: ContextGenerator = Depends(get_context_generator),
) -> ContextGenerateResponse:
    """
    Generate context for a natural language question.

    Args:
        request: Context generation request with question and options
        generator: Injected context generator

    Returns:
        ContextGenerateResponse with generated context
    """
    return await generator.generate_from_request(request)


@router.get(
    "/generate",
    response_model=ContextGenerateResponse,
    summary="Generate context (GET)",
    description="Simple GET endpoint for context generation with query parameters.",
)
async def generate_context_get(
    question: str = Query(..., min_length=3, description="Natural language question"),
    max_tables: int = Query(10, ge=1, le=50, description="Maximum tables to recommend"),
    max_examples: int = Query(5, ge=0, le=20, description="Maximum example queries"),
    output_format: str = Query("standard", description="Output format"),
    generator: ContextGenerator = Depends(get_context_generator),
) -> ContextGenerateResponse:
    """
    Generate context using GET with query parameters.

    Simpler interface for basic context generation.
    """
    request = ContextGenerateRequest(
        question=question,
        max_tables=max_tables,
        max_examples=max_examples,
        output_format=output_format,
    )
    return await generator.generate_from_request(request)


@router.post(
    "/terms/lookup",
    response_model=TermLookupResponse,
    summary="Look up a business term",
    description="""
    Looks up a business term in the glossary and returns:
    - Term definition and metadata
    - Related terms
    - Column mappings (if requested)
    """,
)
async def lookup_term(
    request: TermLookupRequest,
    generator: ContextGenerator = Depends(get_context_generator),
) -> TermLookupResponse:
    """
    Look up a business term in the glossary.

    Args:
        request: Term lookup request
        generator: Injected context generator

    Returns:
        TermLookupResponse with matches and related information
    """
    result = await generator.lookup_term(
        term=request.term,
        include_related=request.include_related,
        include_mappings=request.include_mappings,
    )

    return TermLookupResponse(
        term=request.term,
        found=result["found"],
        matches=result.get("matches", []),
        related_terms=result.get("related_terms", []),
        column_mappings=result.get("column_mappings", []),
    )


@router.get(
    "/terms/{term}",
    response_model=TermLookupResponse,
    summary="Look up a business term (GET)",
    description="Simple GET endpoint for term lookup.",
)
async def lookup_term_get(
    term: str,
    include_related: bool = Query(True, description="Include related terms"),
    include_mappings: bool = Query(True, description="Include column mappings"),
    generator: ContextGenerator = Depends(get_context_generator),
) -> TermLookupResponse:
    """
    Look up a business term using GET.
    """
    result = await generator.lookup_term(
        term=term,
        include_related=include_related,
        include_mappings=include_mappings,
    )

    return TermLookupResponse(
        term=term,
        found=result["found"],
        matches=result.get("matches", []),
        related_terms=result.get("related_terms", []),
        column_mappings=result.get("column_mappings", []),
    )


@router.post(
    "/sql/validate",
    response_model=SQLValidateResponse,
    summary="Validate generated SQL",
    description="""
    Validates SQL against the knowledge graph.

    Checks:
    - Syntax validity (basic check)
    - Table existence
    - Expected tables usage
    - Semantic confidence (if question provided)
    """,
)
async def validate_sql(
    request: SQLValidateRequest,
    generator: ContextGenerator = Depends(get_context_generator),
) -> SQLValidateResponse:
    """
    Validate generated SQL against the knowledge graph.

    Args:
        request: SQL validation request
        generator: Injected context generator

    Returns:
        SQLValidateResponse with validation results
    """
    result = await generator.validate_sql(
        sql=request.sql,
        expected_tables=request.expected_tables,
        question=request.question,
    )

    return SQLValidateResponse(
        valid=result["valid"],
        syntax_valid=result["syntax_valid"],
        tables_found=result.get("tables_found", []),
        tables_missing=result.get("tables_missing", []),
        semantic_confidence=result.get("semantic_confidence", 0.0),
        issues=result.get("issues", []),
        suggestions=result.get("suggestions", []),
    )


@router.get(
    "/examples",
    response_model=ExampleQueryResponse,
    summary="Get example queries",
    description="""
    Retrieves example queries from the knowledge graph.

    Can be filtered by category and limited by count.
    Returns queries grouped by category.
    """,
)
async def get_examples(
    category: Optional[str] = Query(None, description="Filter by category"),
    limit: int = Query(20, ge=1, le=100, description="Maximum examples to return"),
    generator: ContextGenerator = Depends(get_context_generator),
) -> ExampleQueryResponse:
    """
    Get example queries from the knowledge graph.

    Args:
        category: Optional category filter
        limit: Maximum number of examples
        generator: Injected context generator

    Returns:
        ExampleQueryResponse with examples
    """
    result = generator.get_example_queries(category=category, limit=limit)

    return ExampleQueryResponse(
        examples=result.get("examples", []),
        total=result.get("total", 0),
        categories=result.get("categories", {}),
    )


@router.delete(
    "/cache",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear context cache",
    description="Clears the context generation cache.",
)
async def clear_cache(
    generator: ContextGenerator = Depends(get_context_generator),
) -> None:
    """
    Clear the context generation cache.
    """
    generator.clear_cache()


@router.get(
    "/health",
    summary="Context API health check",
    description="Returns health status of the context generation service.",
)
async def health_check(
    generator: ContextGenerator = Depends(get_context_generator),
) -> dict:
    """
    Check health of the context generation service.
    """
    return {
        "status": "healthy",
        "service": "context-generator",
        "cache_enabled": generator._config.enable_caching,
    }
