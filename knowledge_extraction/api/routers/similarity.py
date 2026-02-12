"""
Similarity API router.

Provides endpoints for finding similar entities, comparing entity pairs,
and detecting potential duplicates in the knowledge graph.
"""

import time
import logging
from typing import List, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Path, HTTPException, status

from ..models.similarity_models import (
    SimilarEntitiesResponse,
    SimilarEntityResult,
    CompareRequest,
    CompareResponse,
    ColumnComparison,
    DuplicatesResponse,
    DuplicatePair,
    BatchCompareRequest,
    BatchCompareResponse,
    BatchCompareResult,
    TextSearchRequest,
    TextSearchResponse,
    TextSearchMatch,
)
from ..models.responses import EntityResponse
from ..dependencies import get_similarity_engine, get_storage
from ...similarity import (
    SimilarityEngine,
    SimilarityWeights,
    EntityNotFoundError,
    SimilarityCalculationError,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/similarity",
    tags=["similarity"],
    responses={
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"}
    }
)


def _generate_recommendation(score: float, matching_columns: int, total_columns: int) -> str:
    """Generate human-readable recommendation based on similarity."""
    if score >= 0.95:
        return f"VERY_HIGH_SIMILARITY: These entities are nearly identical ({matching_columns} matching columns). Consider if they are duplicates."
    elif score >= 0.85:
        return f"HIGH_SIMILARITY: These entities share significant overlap ({matching_columns} common columns). Consider consolidation."
    elif score >= 0.7:
        return f"MODERATE_SIMILARITY: These entities have moderate overlap. May represent related data."
    elif score >= 0.5:
        return f"LOW_SIMILARITY: These entities have some common structure but are likely distinct."
    else:
        return "MINIMAL_SIMILARITY: These entities have little structural similarity."


async def _get_entity_response(engine: SimilarityEngine, entity_id: str) -> EntityResponse:
    """Get EntityResponse from entity data."""
    data = await engine.get_entity_data(entity_id)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity not found: {entity_id}"
        )

    return EntityResponse(
        canonical_id=data.entity_id,
        entity_type=data.entity_type,
        name=data.name,
        source_system=data.source_system,
        extracted_at=data.properties.get("extracted_at", ""),
        properties=data.properties
    )


@router.get(
    "/entities/{entity_id}/similar",
    response_model=SimilarEntitiesResponse,
    summary="Find similar entities",
    description="""
    Find entities that are structurally similar to the given entity.

    Similarity is calculated using multiple algorithms:
    - **Column overlap** (Jaccard similarity on column names)
    - **Name similarity** (fuzzy string matching)
    - **Schema structure** (type distributions, nullable patterns)
    - **Statistical profile** (row counts, sizes)

    Results are ordered by similarity score descending.

    **Use Cases:**
    - Find potential duplicate tables before creating new models
    - Discover related data assets
    - Identify consolidation opportunities
    """
)
async def find_similar_entities(
    entity_id: str = Path(
        ...,
        description="Canonical entity ID (URL-encoded, e.g., bigquery%3Amy-project.dataset.table)"
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
        description="Maximum results to return"
    ),
    min_score: float = Query(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Minimum similarity score (0.0-1.0)"
    ),
    entity_type: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types (table, view, dbt_model, etc.)"
    ),
    source_system: Optional[List[str]] = Query(
        default=None,
        description="Filter by source systems (bigquery, dbt, etc.)"
    ),
    include_components: bool = Query(
        default=False,
        description="Include component score breakdown"
    ),
    algorithm: str = Query(
        default="composite",
        pattern="^(composite|column_overlap|name|structure|embedding)$",
        description="Similarity algorithm to use"
    ),
    embedding_mode: str = Query(
        default="hybrid",
        pattern="^(structural|semantic|hybrid)$",
        description="Embedding strategy when algorithm=embedding (structural, semantic, hybrid)"
    ),
    engine: SimilarityEngine = Depends(get_similarity_engine)
) -> SimilarEntitiesResponse:
    """Find entities similar to the given entity."""
    start_time = time.time()
    decoded_id = unquote(entity_id)

    try:
        if algorithm == "embedding":
            scores = await engine.find_similar_by_embedding(
                entity_id=decoded_id,
                min_score=min_score,
                limit=limit,
                mode=embedding_mode,
            )
        else:
            scores = await engine.find_similar(
                entity_id=decoded_id,
                min_score=min_score,
                limit=limit,
                entity_types=entity_type,
                source_systems=source_system,
            )

        # Build response
        similar_entities = []
        for score in scores:
            # Determine which ID is the similar entity
            similar_id = score.entity_b_id if score.entity_a_id == decoded_id else score.entity_a_id

            try:
                entity_data = await engine.get_entity_data(similar_id)
                if entity_data:
                    entity_response = EntityResponse(
                        canonical_id=entity_data.entity_id,
                        entity_type=entity_data.entity_type,
                        name=entity_data.name,
                        source_system=entity_data.source_system,
                        extracted_at=entity_data.properties.get("extracted_at", ""),
                        properties=entity_data.properties,
                    )

                    result = SimilarEntityResult(
                        entity=entity_response,
                        similarity_score=score.overall_score,
                        components=score.components if include_components else None,
                        matching_columns=score.matching_columns if include_components else None
                    )
                    similar_entities.append(result)
            except Exception as e:
                logger.warning(f"Error getting entity data for {similar_id}: {e}")
                continue

        elapsed_ms = int((time.time() - start_time) * 1000)

        return SimilarEntitiesResponse(
            source_entity_id=decoded_id,
            similar_entities=similar_entities,
            total_found=len(similar_entities),
            algorithm=algorithm,
            min_score_threshold=min_score,
            took_ms=elapsed_ms
        )

    except EntityNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error finding similar entities: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error finding similar entities: {str(e)}"
        )


@router.post(
    "/search",
    response_model=TextSearchResponse,
    summary="Search similar entities by text",
    description="""
    Find entities similar to a natural language description using semantic embeddings.

    Enables queries like "customer revenue tables" or "order processing models".

    **Requires:** Embedding engine must be available (gracefully errors if not).
    """
)
async def search_similar_by_text(
    request: TextSearchRequest,
    engine: SimilarityEngine = Depends(get_similarity_engine),
) -> TextSearchResponse:
    """Search for similar entities using text query."""
    start_time = time.time()

    try:
        results = await engine.find_similar_by_text(
            text_query=request.query,
            min_score=request.min_score,
            limit=request.limit,
            entity_types=request.entity_types,
        )

        elapsed_ms = int((time.time() - start_time) * 1000)

        return TextSearchResponse(
            results=[
                TextSearchMatch(
                    entity_id=r["entity_id"],
                    name=r["name"],
                    entity_type=r["entity_type"],
                    similarity_score=r["similarity_score"],
                    match_reason=r.get("match_reason", ""),
                )
                for r in results
            ],
            total_found=len(results),
            query=request.query,
            took_ms=elapsed_ms,
        )

    except SimilarityCalculationError as e:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Error in text similarity search: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in text similarity search: {str(e)}"
        )


@router.post(
    "/compare",
    response_model=CompareResponse,
    summary="Compare two entities",
    description="""
    Compare two specific entities and get detailed similarity breakdown.

    Returns overall similarity score, component scores, and optional
    detailed column-level comparison.

    **Use Cases:**
    - Understand how similar two specific tables are
    - Get detailed comparison for migration planning
    - Identify column mapping between sources
    """
)
async def compare_entities(
    request: CompareRequest,
    engine: SimilarityEngine = Depends(get_similarity_engine)
) -> CompareResponse:
    """Compare two entities."""
    try:
        # Get entity data for both
        entity_a = await _get_entity_response(engine, request.entity_a)
        entity_b = await _get_entity_response(engine, request.entity_b)

        # Calculate similarity using requested algorithm
        score = await engine.compare(
            request.entity_a,
            request.entity_b,
            include_details=request.include_details,
            algorithm=request.algorithm,
        )

        # Build column comparison if requested (skip for embedding - no column data)
        column_comparison = None
        if request.include_details and request.algorithm != "embedding":
            entity_a_data = await engine.get_entity_data(request.entity_a)
            entity_b_data = await engine.get_entity_data(request.entity_b)

            if entity_a_data and entity_b_data:
                cols_a = entity_a_data.column_names
                cols_b = entity_b_data.column_names

                common = sorted(cols_a & cols_b)
                only_a = sorted(cols_a - cols_b)
                only_b = sorted(cols_b - cols_a)

                # Check for type mismatches in common columns
                type_mismatches = []
                schema_a = {c.name: c.data_type for c in entity_a_data.schema}
                schema_b = {c.name: c.data_type for c in entity_b_data.schema}

                for col in common:
                    type_a = schema_a.get(col, "UNKNOWN")
                    type_b = schema_b.get(col, "UNKNOWN")
                    if type_a.upper() != type_b.upper():
                        type_mismatches.append({
                            "column": col,
                            "type_a": type_a,
                            "type_b": type_b
                        })

                column_comparison = ColumnComparison(
                    common_columns=common,
                    only_in_a=only_a,
                    only_in_b=only_b,
                    type_mismatches=type_mismatches
                )

        # Generate recommendation
        recommendation = _generate_recommendation(
            score.overall_score,
            len(score.matching_columns),
            0
        )

        return CompareResponse(
            entity_a=entity_a,
            entity_b=entity_b,
            similarity_score=score.overall_score,
            components=score.components,
            column_comparison=column_comparison,
            recommendation=recommendation,
            algorithm=request.algorithm,
        )

    except EntityNotFoundError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error comparing entities: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error comparing entities: {str(e)}"
        )


@router.get(
    "/duplicates",
    response_model=DuplicatesResponse,
    summary="Find potential duplicates",
    description="""
    Find entity pairs that are likely duplicates based on high similarity.

    Uses a configurable threshold (default 0.9) to identify potential
    duplicate tables/models that may warrant investigation.

    **Use Cases:**
    - Data governance: identify redundant data assets
    - Clean up: find tables that can be consolidated
    - Migration: identify source/target mappings
    """
)
async def find_duplicates(
    threshold: float = Query(
        default=0.9,
        ge=0.5,
        le=1.0,
        description="Minimum similarity to consider duplicate"
    ),
    entity_type: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types (table, view, etc.)"
    ),
    source_system: Optional[List[str]] = Query(
        default=None,
        description="Filter by source systems"
    ),
    dataset: Optional[str] = Query(
        default=None,
        description="Filter by dataset (project.dataset)"
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=200,
        description="Maximum duplicate pairs to return"
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Pagination offset"
    ),
    engine: SimilarityEngine = Depends(get_similarity_engine)
) -> DuplicatesResponse:
    """Find potential duplicate entities."""
    start_time = time.time()

    try:
        duplicate_pairs = []
        scanned = 0

        async for score in engine.find_duplicates(
            threshold=threshold,
            entity_types=entity_type,
            dataset_filter=dataset,
            limit=limit + offset  # Get enough to handle offset
        ):
            scanned += 1

            if len(duplicate_pairs) >= offset + limit:
                break

            if scanned <= offset:
                continue

            try:
                entity_a = await _get_entity_response(engine, score.entity_a_id)
                entity_b = await _get_entity_response(engine, score.entity_b_id)

                # Generate reason
                if score.column_overlap >= 0.95:
                    reason = "Identical schema structure with near-perfect column overlap."
                elif score.name_similarity >= 0.9:
                    reason = "Very similar names suggest these may be copies."
                elif score.overall_score >= 0.95:
                    reason = "Extremely high overall similarity across all dimensions."
                else:
                    reason = f"High similarity ({score.overall_score:.0%}) suggests potential duplication."

                duplicate_pairs.append(DuplicatePair(
                    entity_a=entity_a,
                    entity_b=entity_b,
                    similarity_score=score.overall_score,
                    components=score.components,
                    reason=reason
                ))
            except Exception as e:
                logger.warning(f"Error getting entity data: {e}")
                continue

        elapsed_ms = int((time.time() - start_time) * 1000)

        return DuplicatesResponse(
            duplicate_pairs=duplicate_pairs[:limit],
            total_pairs=len(duplicate_pairs),
            threshold=threshold,
            scanned_entities=scanned,
            took_ms=elapsed_ms
        )

    except Exception as e:
        logger.error(f"Error finding duplicates: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error finding duplicates: {str(e)}"
        )


@router.post(
    "/batch",
    response_model=BatchCompareResponse,
    summary="Batch compare entities",
    description="""
    Compare multiple entity pairs in a single request.

    Useful for comparing multiple candidates at once.
    Maximum 100 pairs per request.

    **Use Cases:**
    - Compare all tables in one dataset against another
    - Validate expected similarity relationships
    - Bulk migration mapping verification
    """
)
async def batch_compare(
    request: BatchCompareRequest,
    engine: SimilarityEngine = Depends(get_similarity_engine)
) -> BatchCompareResponse:
    """Batch compare multiple entity pairs."""
    start_time = time.time()

    results = []
    successful = 0
    failed = 0

    for pair in request.pairs:
        if len(pair) != 2:
            results.append(BatchCompareResult(
                entity_a_id=pair[0] if pair else "",
                entity_b_id=pair[1] if len(pair) > 1 else "",
                similarity_score=0.0,
                components={},
                matching_columns=[],
                error="Invalid pair format"
            ))
            failed += 1
            continue

        entity_a_id, entity_b_id = pair

        try:
            score = await engine.compare(
                entity_a_id,
                entity_b_id,
                include_details=request.include_details
            )

            results.append(BatchCompareResult(
                entity_a_id=entity_a_id,
                entity_b_id=entity_b_id,
                similarity_score=score.overall_score,
                components=score.components,
                matching_columns=score.matching_columns,
                error=None
            ))
            successful += 1

        except EntityNotFoundError as e:
            results.append(BatchCompareResult(
                entity_a_id=entity_a_id,
                entity_b_id=entity_b_id,
                similarity_score=0.0,
                components={},
                matching_columns=[],
                error=str(e)
            ))
            failed += 1

        except Exception as e:
            results.append(BatchCompareResult(
                entity_a_id=entity_a_id,
                entity_b_id=entity_b_id,
                similarity_score=0.0,
                components={},
                matching_columns=[],
                error=str(e)
            ))
            failed += 1

    elapsed_ms = int((time.time() - start_time) * 1000)

    return BatchCompareResponse(
        results=results,
        total_pairs=len(request.pairs),
        successful=successful,
        failed=failed,
        took_ms=elapsed_ms
    )
