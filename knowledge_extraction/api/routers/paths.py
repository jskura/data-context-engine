"""
Path Discovery API endpoints.

This module defines FastAPI routes for path finding operations including
shortest paths, all paths, reachability analysis, and multi-table recommendations.
"""

import time
from typing import List, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Path, HTTPException, Body

from ...pathfinder import (
    PathDiscoveryEngine,
    PathfinderConfig,
    OptimizationGoal,
    DirectionType,
    PathWeights,
    FindPathResponse,
    ReachableResponse,
    RecommendPathsResponse,
    ComparePathsResponse,
    RecommendPathsRequest,
    ComparePathsRequest,
)
from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter


router = APIRouter(
    prefix="/paths",
    tags=["paths"],
    responses={
        404: {"description": "Entity not found"},
        400: {"description": "Invalid request parameters"},
        500: {"description": "Internal server error"},
    },
)


# Dependency to get path discovery engine
def get_path_engine(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> PathDiscoveryEngine:
    """Get path discovery engine instance."""
    return PathDiscoveryEngine(storage, PathfinderConfig())


@router.get(
    "",
    response_model=FindPathResponse,
    summary="Find paths between entities",
    description="""
    Find paths between two entities in the knowledge graph.

    **Algorithms:**
    - `shortest`: Returns the single shortest path (BFS)
    - `all`: Returns all paths up to max_hops, sorted by length
    - `optimal`: Returns the best path based on quality scoring

    **Scoring Factors (for optimal algorithm):**
    - Hop Count (30%): Fewer hops = better
    - Data Quality (25%): Quality scores of path entities
    - Freshness (20%): How recently entities were updated
    - Usage Frequency (15%): How often this path is used
    - Test Coverage (10%): Test coverage of path entities

    **Example:**
    ```
    GET /api/v1/paths?from=bigquery:project.dataset.orders&to=bigquery:project.dataset.customers
    ```
    """,
    response_description="Found paths with scoring information",
)
async def find_paths(
    from_id: str = Query(
        ...,
        alias="from",
        description="Source entity canonical ID (URL-encoded)",
    ),
    to_id: str = Query(
        ...,
        alias="to",
        description="Target entity canonical ID (URL-encoded)",
    ),
    max_hops: int = Query(
        default=5,
        ge=1,
        le=10,
        description="Maximum path length (1-10)",
    ),
    algorithm: str = Query(
        default="shortest",
        description="Algorithm: 'shortest', 'all', or 'optimal'",
    ),
    max_paths: int = Query(
        default=10,
        ge=1,
        le=50,
        description="Maximum paths to return (for 'all' algorithm)",
    ),
    relationship_types: Optional[List[str]] = Query(
        default=None,
        description="Filter to specific relationship types",
    ),
    entity_types: Optional[List[str]] = Query(
        default=None,
        description="Filter path through specific entity types",
    ),
    engine: PathDiscoveryEngine = Depends(get_path_engine),
) -> FindPathResponse:
    """Find paths between two entities."""
    start_time = time.time()

    # URL decode the entity IDs
    source_id = unquote(from_id)
    target_id = unquote(to_id)

    # Validate algorithm
    if algorithm not in ("shortest", "all", "optimal"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid algorithm '{algorithm}'. Must be 'shortest', 'all', or 'optimal'.",
        )

    paths = []
    truncated = False

    if algorithm == "shortest":
        path = await engine.find_shortest_path(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            relationship_types=relationship_types,
            entity_types=entity_types,
        )
        if path:
            paths = [path]
    elif algorithm == "all":
        paths = await engine.find_all_paths(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            max_paths=max_paths + 1,  # Fetch extra to detect truncation
            relationship_types=relationship_types,
            entity_types=entity_types,
        )
        truncated = len(paths) > max_paths
        paths = paths[:max_paths]
    else:  # optimal
        path = await engine.find_optimal_path(
            source_id=source_id,
            target_id=target_id,
            optimization_goal=OptimizationGoal.QUALITY,
            max_hops=max_hops,
        )
        if path:
            paths = [path]

    took_ms = int((time.time() - start_time) * 1000)

    return FindPathResponse(
        source_id=source_id,
        target_id=target_id,
        algorithm=algorithm,
        max_hops=max_hops,
        paths=paths,
        total_paths_found=len(paths),
        truncated=truncated,
        took_ms=took_ms,
    )


@router.get(
    "/{entity_id}/reachable",
    response_model=ReachableResponse,
    summary="Get reachable entities",
    description="""
    Find all entities reachable from a source entity within N hops.

    **Direction:**
    - `outgoing`: Only follow outgoing relationships
    - `incoming`: Only follow incoming relationships
    - `both`: Follow both directions (default)

    **Example:**
    ```
    GET /api/v1/paths/bigquery:project.dataset.orders/reachable?hops=2
    ```
    """,
    response_description="Reachable entities with distance information",
)
async def get_reachable_entities(
    entity_id: str = Path(
        ...,
        description="Source entity canonical ID (URL-encoded)",
    ),
    hops: int = Query(
        default=3,
        ge=1,
        le=10,
        description="Maximum distance (1-10)",
    ),
    direction: DirectionType = Query(
        default=DirectionType.BOTH,
        description="Traversal direction",
    ),
    entity_types: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types",
    ),
    relationship_types: Optional[List[str]] = Query(
        default=None,
        description="Filter by relationship types",
    ),
    include_paths: bool = Query(
        default=False,
        description="Include path information",
    ),
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
        description="Maximum entities to return",
    ),
    engine: PathDiscoveryEngine = Depends(get_path_engine),
) -> ReachableResponse:
    """Get all entities reachable from source within N hops."""
    start_time = time.time()

    # URL decode the entity ID
    decoded_id = unquote(entity_id)

    reachable_entities, truncated = await engine.find_reachable(
        source_id=decoded_id,
        max_hops=hops,
        direction=direction.value,
        entity_types=entity_types,
        relationship_types=relationship_types,
        include_paths=include_paths,
        limit=limit,
    )

    took_ms = int((time.time() - start_time) * 1000)

    return ReachableResponse(
        source_id=decoded_id,
        hops=hops,
        direction=direction.value,
        reachable_entities=reachable_entities,
        total_found=len(reachable_entities),
        truncated=truncated,
        took_ms=took_ms,
    )


@router.post(
    "/recommend",
    response_model=RecommendPathsResponse,
    summary="Recommend paths for multiple tables",
    description="""
    Given a set of tables, recommend optimal paths to connect them all.

    Uses a minimum spanning tree approach to find the best join order.

    **Optimization Goals:**
    - `shortest`: Minimize total hops
    - `quality`: Maximize data quality
    - `performance`: Balanced optimization

    **Example:**
    ```json
    {
      "tables": [
        "bigquery:project.analytics.orders",
        "bigquery:project.analytics.customers",
        "bigquery:project.analytics.products"
      ],
      "optimization_goal": "quality"
    }
    ```
    """,
    response_description="Path recommendations with join sequences",
)
async def recommend_paths(
    request: RecommendPathsRequest = Body(...),
    engine: PathDiscoveryEngine = Depends(get_path_engine),
) -> RecommendPathsResponse:
    """Recommend optimal paths for joining multiple tables."""
    start_time = time.time()

    # Validate table count
    if len(request.tables) < 2:
        raise HTTPException(
            status_code=400,
            detail="At least 2 tables required for path recommendation",
        )
    if len(request.tables) > 10:
        raise HTTPException(
            status_code=400,
            detail="Maximum 10 tables supported for path recommendation",
        )

    warnings = []

    try:
        recommendations = await engine.recommend_paths(
            tables=request.tables,
            optimization_goal=request.optimization_goal,
            weights=request.weights,
            max_hops_per_pair=request.max_hops_per_pair,
            max_recommendations=request.max_recommendations,
            relationship_types=request.relationship_types,
            entity_types=request.entity_types,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Check for unreachable tables
    if not recommendations:
        warnings.append("No paths found connecting all specified tables")

    took_ms = int((time.time() - start_time) * 1000)

    return RecommendPathsResponse(
        tables=request.tables,
        optimization_goal=request.optimization_goal.value,
        recommendations=recommendations,
        warnings=warnings,
        took_ms=took_ms,
    )


@router.post(
    "/compare",
    response_model=ComparePathsResponse,
    summary="Compare multiple paths",
    description="""
    Compare multiple paths between the same source and target with detailed scoring.

    Returns paths sorted by composite score with detailed breakdown.
    """,
    response_description="Compared paths with detailed scores",
)
async def compare_paths(
    request: ComparePathsRequest = Body(...),
    engine: PathDiscoveryEngine = Depends(get_path_engine),
) -> ComparePathsResponse:
    """Compare multiple paths with detailed scoring."""
    start_time = time.time()

    # URL decode IDs
    source_id = unquote(request.source_id)
    target_id = unquote(request.target_id)

    # Find all paths to compare
    all_paths = await engine.find_all_paths(
        source_id=source_id,
        target_id=target_id,
        max_hops=10,
        max_paths=50,
    )

    # Filter to requested path IDs if provided
    if request.path_ids:
        path_id_set = set(request.path_ids)
        all_paths = [p for p in all_paths if p.path_id in path_id_set]

    # Compare and rank
    compared = await engine.compare_paths(all_paths)

    # Get winner
    winner = compared[0][0].path_id if compared else None

    # Extract just paths (scores already attached)
    paths = [path for path, scores in compared]

    took_ms = int((time.time() - start_time) * 1000)

    return ComparePathsResponse(
        source_id=source_id,
        target_id=target_id,
        paths=paths,
        winner=winner,
        took_ms=took_ms,
    )


@router.get(
    "/exists",
    summary="Check if path exists",
    description="""
    Quickly check if any path exists between two entities.

    More efficient than full path finding for simple existence checks.
    """,
    response_description="Boolean indicating path existence",
)
async def path_exists(
    from_id: str = Query(
        ...,
        alias="from",
        description="Source entity canonical ID (URL-encoded)",
    ),
    to_id: str = Query(
        ...,
        alias="to",
        description="Target entity canonical ID (URL-encoded)",
    ),
    max_hops: int = Query(
        default=10,
        ge=1,
        le=15,
        description="Maximum path length to check",
    ),
    engine: PathDiscoveryEngine = Depends(get_path_engine),
) -> dict:
    """Check if any path exists between two entities."""
    start_time = time.time()

    source_id = unquote(from_id)
    target_id = unquote(to_id)

    exists = await engine.path_exists(source_id, target_id, max_hops)

    took_ms = int((time.time() - start_time) * 1000)

    return {
        "source_id": source_id,
        "target_id": target_id,
        "max_hops": max_hops,
        "path_exists": exists,
        "took_ms": took_ms,
    }
