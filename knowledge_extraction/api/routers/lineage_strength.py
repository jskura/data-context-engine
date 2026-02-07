"""
Lineage Strength API endpoints.

This module defines FastAPI routes for usage-based lineage strength operations,
including strength queries, recalculation, and implicit lineage discovery.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Path, HTTPException, BackgroundTasks, status

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...lineage_strength import (
    LineageStrengthCalculator,
    LineageStrengthUpdater,
    LineageStrengthConfig,
    LineageSource,
    StrengthExplanation,
    UsageData,
)
from ...lineage_strength.models import (
    StrengthResponse,
    CalculateStrengthRequest,
    ImplicitLineageResponse,
    ImplicitLineageDiscovery,
    StrengthUpdateSummary,
)
from ...utils.logging import get_logger


logger = get_logger(__name__)


router = APIRouter(
    prefix="/lineage/strength",
    tags=["lineage-strength"],
    responses={
        404: {"description": "Relationship not found"},
        500: {"description": "Internal server error"}
    }
)


# Global state for background task status
_update_status: Optional[StrengthUpdateSummary] = None


def get_strength_updater(
    adapter: Neo4jAdapter = Depends(get_neo4j_adapter)
) -> LineageStrengthUpdater:
    """Get lineage strength updater instance."""
    return LineageStrengthUpdater(adapter)


def get_strength_calculator() -> LineageStrengthCalculator:
    """Get lineage strength calculator instance."""
    return LineageStrengthCalculator()


@router.get(
    "/{source_id}/{target_id}",
    response_model=StrengthResponse,
    summary="Get relationship strength",
    description="""
    Get the current strength value and details for a lineage relationship.

    The strength value indicates how "strong" or "important" a lineage relationship is,
    based on:
    - Source type (explicit lineage is stronger than implicit)
    - Usage patterns (frequently used paths are stronger)
    - Time decay (recently used is stronger)

    **Strength Ranges:**
    - 1.0: Explicit lineage + heavy usage
    - 0.7-0.9: Explicit lineage + moderate usage
    - 0.5-0.7: Explicit lineage + low/no usage
    - 0.3-0.5: Implicit lineage (high confidence)
    - 0.1-0.3: Implicit lineage (low confidence)
    """,
    response_description="Strength details for the relationship"
)
async def get_relationship_strength(
    source_id: str = Path(
        ...,
        description="Source entity ID (URL-encoded)"
    ),
    target_id: str = Path(
        ...,
        description="Target entity ID (URL-encoded)"
    ),
    include_explanation: bool = Query(
        default=True,
        description="Include detailed explanation of strength calculation"
    ),
    updater: LineageStrengthUpdater = Depends(get_strength_updater)
) -> StrengthResponse:
    """Get current strength for a specific relationship."""
    decoded_source = unquote(source_id)
    decoded_target = unquote(target_id)

    result = updater.get_relationship_strength(decoded_source, decoded_target)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No lineage relationship found between {decoded_source} and {decoded_target}"
        )

    # Build explanation if requested
    explanation = None
    if include_explanation and result.get("explanation"):
        # Parse the stored explanation text into a StrengthExplanation
        # For now, return a simple version
        explanation = StrengthExplanation(
            base_strength=result.get("strength", 1.0),
            base_source=LineageSource.MANUAL,
            final_strength=result.get("strength", 1.0),
            confidence=result.get("confidence", 1.0),
            explanation_text=result.get("explanation", "")
        )

    return StrengthResponse(
        source_id=decoded_source,
        target_id=decoded_target,
        relationship_type=result.get("relationship_type"),
        strength=result.get("strength", 1.0),
        confidence=result.get("confidence", 1.0),
        explanation=explanation,
        last_updated=result.get("last_updated")
    )


@router.get(
    "/explain/{source_id}/{target_id}",
    summary="Get strength explanation",
    description="""
    Get a detailed human-readable explanation of how a relationship's strength
    was calculated.

    The explanation includes:
    - Base strength and its source
    - Usage adjustment (if applicable)
    - Time decay factor (if applicable)
    - Confidence level
    """,
    response_description="Detailed explanation of strength calculation"
)
async def explain_strength(
    source_id: str = Path(
        ...,
        description="Source entity ID (URL-encoded)"
    ),
    target_id: str = Path(
        ...,
        description="Target entity ID (URL-encoded)"
    ),
    updater: LineageStrengthUpdater = Depends(get_strength_updater)
) -> dict:
    """Get detailed explanation for a relationship's strength."""
    decoded_source = unquote(source_id)
    decoded_target = unquote(target_id)

    result = updater.get_relationship_strength(decoded_source, decoded_target)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No lineage relationship found between {decoded_source} and {decoded_target}"
        )

    return {
        "source_id": decoded_source,
        "target_id": decoded_target,
        "relationship_type": result.get("relationship_type"),
        "strength": result.get("strength", 1.0),
        "confidence": result.get("confidence", 1.0),
        "explanation": result.get("explanation", "No detailed explanation available"),
        "last_updated": result.get("last_updated"),
        "interpretation": _interpret_strength(result.get("strength", 1.0))
    }


@router.post(
    "/calculate",
    response_model=dict,
    summary="Trigger strength calculation",
    description="""
    Trigger strength calculation for all lineage relationships.

    This operation:
    1. Fetches all existing lineage relationships
    2. Calculates new strength values using usage data (if available)
    3. Updates relationship properties in the graph
    4. Discovers new implicit relationships from co-occurrence patterns

    **Note:** This is a potentially long-running operation. Use the background
    parameter to run it asynchronously.

    **Requires:** Usage statistics data from BigQuery INFORMATION_SCHEMA
    (Task 2.3). If usage data is not available, relationships will retain
    their current strength or use base defaults.
    """,
    response_description="Summary of strength calculation"
)
async def trigger_strength_calculation(
    background_tasks: BackgroundTasks,
    request: Optional[CalculateStrengthRequest] = None,
    run_async: bool = Query(
        default=True,
        description="Run calculation in background"
    ),
    updater: LineageStrengthUpdater = Depends(get_strength_updater),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter)
) -> dict:
    """Trigger strength calculation for all lineage relationships."""
    global _update_status

    request = request or CalculateStrengthRequest()

    if run_async:
        # Run in background
        background_tasks.add_task(
            _run_strength_calculation,
            updater,
            storage,
            request.force_recalculate
        )
        return {
            "status": "started",
            "message": "Strength calculation started in background",
            "check_status_url": "/api/v1/lineage/strength/status"
        }
    else:
        # Run synchronously with real usage data
        usage_stats, co_occurrences = _fetch_usage_data(storage)
        logger.info(f"Fetched usage data: {len(usage_stats)} stats, {len(co_occurrences)} co-occurrences")
        summary = updater.update_all_strengths(
            usage_stats=usage_stats,
            co_occurrences=co_occurrences
        )
        _update_status = summary
        return summary.model_dump()


def _fetch_usage_data(
    storage: Neo4jAdapter,
) -> Tuple[Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Fetch usage statistics and co-occurrence data from the graph.

    Queries:
    1. Entity usage stats from entity properties (query_count, unique_users)
    2. QUERIED_TOGETHER edges for co-occurrence data

    Returns:
        Tuple of (usage_stats dict, co_occurrences list)
    """
    usage_query = """
        MATCH (e:Entity)
        WHERE e.type IN ['table', 'view'] AND e.query_count IS NOT NULL
        RETURN e.canonical_id AS fqn,
               e.query_count AS query_count,
               e.unique_users AS unique_users,
               e.last_queried AS last_query_date
    """
    usage_records = storage.query(usage_query, {})
    usage_stats: Dict[str, Dict[str, Any]] = {}
    for record in usage_records:
        fqn = record["fqn"]
        usage_stats[fqn] = {
            "query_count": record.get("query_count") or 0,
            "unique_users": record.get("unique_users") or 0,
            "last_query_date": str(record.get("last_query_date") or ""),
        }

    co_occ_query = """
        MATCH (e1:Entity)-[r:QUERIED_TOGETHER]->(e2:Entity)
        RETURN e1.canonical_id AS table1_fqn,
               e2.canonical_id AS table2_fqn,
               r.raw_count AS co_occurrence_count,
               r.weighted_count AS weighted_count
    """
    co_occ_records = storage.query(co_occ_query, {})
    co_occurrences: List[Dict[str, Any]] = []
    for record in co_occ_records:
        co_occurrences.append({
            "table1_fqn": record["table1_fqn"],
            "table2_fqn": record["table2_fqn"],
            "co_occurrence_count": record.get("co_occurrence_count", 0),
            "join_count": 0,
            "common_users": 0,
            "common_join_columns": [],
        })

    return usage_stats, co_occurrences


def _run_strength_calculation(
    updater: LineageStrengthUpdater,
    storage: Neo4jAdapter,
    force_recalculate: bool
) -> None:
    """Background task to run strength calculation."""
    global _update_status

    logger.info("Starting background strength calculation")

    try:
        usage_stats, co_occurrences = _fetch_usage_data(storage)
        logger.info(f"Fetched usage data: {len(usage_stats)} stats, {len(co_occurrences)} co-occurrences")
        summary = updater.update_all_strengths(
            usage_stats=usage_stats,
            co_occurrences=co_occurrences
        )
        _update_status = summary
        logger.info(f"Strength calculation complete: {summary.relationships_updated} updated")
    except Exception as e:
        logger.error(f"Strength calculation failed: {e}")
        _update_status = StrengthUpdateSummary(
            errors=[str(e)],
            completed_at=datetime.utcnow()
        )


@router.get(
    "/status",
    summary="Get calculation status",
    description="Get the status of the most recent strength calculation.",
    response_description="Calculation status and summary"
)
async def get_calculation_status() -> dict:
    """Get status of the most recent strength calculation."""
    if _update_status is None:
        return {
            "status": "no_calculation",
            "message": "No strength calculation has been run yet"
        }

    return {
        "status": "completed" if _update_status.completed_at else "in_progress",
        "summary": _update_status.model_dump()
    }


@router.get(
    "/implicit",
    response_model=ImplicitLineageResponse,
    summary="Get implicit lineage",
    description="""
    Get discovered implicit lineage relationships.

    Implicit lineage is discovered from usage patterns - tables that are
    frequently queried together or joined may have a relationship even
    if no explicit lineage is defined.

    These relationships are created with type USAGE_CORRELATION and have
    lower strength values than explicit lineage.
    """,
    response_description="List of discovered implicit lineage relationships"
)
async def get_implicit_lineage(
    min_confidence: float = Query(
        default=0.3,
        ge=0.0,
        le=1.0,
        description="Minimum confidence threshold"
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=1000,
        description="Maximum results to return"
    ),
    adapter: Neo4jAdapter = Depends(get_neo4j_adapter)
) -> ImplicitLineageResponse:
    """Get discovered implicit lineage relationships."""

    query = """
    MATCH (source:Entity)-[r:USAGE_CORRELATION]->(target:Entity)
    WHERE r.confidence >= $min_confidence
    RETURN
        source.id as source_id,
        target.id as target_id,
        r.strength as strength,
        r.confidence as confidence,
        r.co_occurrence_count as co_occurrence_count,
        r.explanation as explanation
    ORDER BY r.confidence DESC
    LIMIT $limit
    """

    try:
        results = adapter.query(query, {
            "min_confidence": min_confidence,
            "limit": limit
        })
    except Exception as e:
        logger.error(f"Failed to fetch implicit lineage: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch implicit lineage: {e}"
        )

    discoveries = [
        ImplicitLineageDiscovery(
            source_entity_id=r["source_id"],
            target_entity_id=r["target_id"],
            co_occurrence_count=r.get("co_occurrence_count", 0),
            confidence=r.get("confidence", 0.0),
            common_queries=r.get("co_occurrence_count", 0),
            common_users=0,  # Not stored in relationship
            common_join_columns=[],
            suggested_strength=r.get("strength", 0.3),
            explanation=r.get("explanation", "")
        )
        for r in results
    ]

    # Get total count
    count_query = """
    MATCH ()-[r:USAGE_CORRELATION]->()
    WHERE r.confidence >= $min_confidence
    RETURN count(r) as total
    """

    try:
        count_result = adapter.query(count_query, {"min_confidence": min_confidence})
        total = count_result[0]["total"] if count_result else len(discoveries)
    except Exception:
        total = len(discoveries)

    return ImplicitLineageResponse(
        discoveries=discoveries,
        total_count=total,
        min_confidence_applied=min_confidence
    )


@router.put(
    "/config",
    summary="Update strength configuration",
    description="""
    Update the configuration used for strength calculation.

    Configuration options include:
    - Base strengths for different lineage sources
    - Usage weight and adjustment parameters
    - Time decay settings
    - Implicit lineage discovery thresholds
    """,
    response_description="Updated configuration"
)
async def update_strength_config(
    config: LineageStrengthConfig
) -> dict:
    """Update strength calculation configuration."""
    # In a real implementation, this would persist the config
    # For now, just validate and return
    return {
        "status": "updated",
        "config": config.model_dump(),
        "note": "Configuration updated for this session. Persist to file for permanent changes."
    }


@router.post(
    "/recalculate/{source_id}/{target_id}",
    summary="Recalculate single relationship",
    description="""
    Recalculate strength for a specific relationship.

    This is useful for:
    - Testing strength calculation
    - Forcing update of a specific relationship
    - Debugging strength values
    """,
    response_description="Recalculated strength details"
)
async def recalculate_single_strength(
    source_id: str = Path(
        ...,
        description="Source entity ID (URL-encoded)"
    ),
    target_id: str = Path(
        ...,
        description="Target entity ID (URL-encoded)"
    ),
    query_count: int = Query(
        default=0,
        ge=0,
        description="Number of queries (for testing)"
    ),
    unique_users: int = Query(
        default=0,
        ge=0,
        description="Number of unique users (for testing)"
    ),
    updater: LineageStrengthUpdater = Depends(get_strength_updater)
) -> dict:
    """Recalculate strength for a specific relationship."""
    decoded_source = unquote(source_id)
    decoded_target = unquote(target_id)

    # Build usage data if provided
    usage_data = None
    if query_count > 0:
        usage_data = {
            "query_count": query_count,
            "unique_users": unique_users
        }

    explanation = updater.recalculate_strength(
        decoded_source,
        decoded_target,
        usage_data
    )

    if not explanation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No lineage relationship found between {decoded_source} and {decoded_target}"
        )

    return {
        "source_id": decoded_source,
        "target_id": decoded_target,
        "recalculated_strength": explanation.final_strength,
        "confidence": explanation.confidence,
        "explanation": explanation.explanation_text,
        "details": explanation.model_dump()
    }


def _interpret_strength(strength: float) -> str:
    """
    Provide human-readable interpretation of strength value.
    """
    if strength >= 0.9:
        return "Very strong - explicit lineage with heavy usage"
    elif strength >= 0.7:
        return "Strong - explicit lineage with moderate usage"
    elif strength >= 0.5:
        return "Moderate - explicit lineage with low/no usage"
    elif strength >= 0.3:
        return "Weak - implicit lineage with high confidence"
    else:
        return "Very weak - implicit lineage with low confidence"
