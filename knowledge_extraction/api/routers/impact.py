"""
Impact Analysis API Router.

Endpoint for analyzing downstream impact of changes to a graph entity.
Uses variable-length path patterns to discover all affected entities.

Part of Phase 21.8: API Enrichment.
"""

import time

from fastapi import APIRouter, Depends, Query, HTTPException, status

from ..dependencies import get_neo4j_adapter
from ..models.responses import ImpactedEntity, ImpactAnalysisResponse
from ...storage.neo4j_adapter import Neo4jAdapter


router = APIRouter(
    prefix="/impact",
    tags=["impact"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"},
    },
)


# Relationship types to follow for impact analysis
IMPACT_REL_TYPES = [
    "DERIVES_FROM",
    "DEPENDS_ON",
    "SOURCES_FROM",
]


def _build_impact_query(max_depth: int) -> str:
    """
    Build the impact analysis Cypher query.

    Neo4j doesn't support $-parameterized variable-length path bounds,
    so we interpolate the validated integer directly (safe since max_depth
    is validated to 1-10 before this function is called).
    """
    # Build UNION of queries for each depth level to work around
    # Neo4j's limitation with parameterized variable-length paths
    rel_pattern = "|".join(IMPACT_REL_TYPES)

    return f"""
    MATCH (root:Entity) WHERE root.id = $entity_id
    WITH root
    MATCH path = (root)<-[:{rel_pattern}*1..{max_depth}]-(affected:Entity)
    WITH affected, path, length(path) AS depth,
         reduce(conf = 1.0, r IN relationships(path) | conf * coalesce(r.confidence, 1.0)) AS path_confidence
    OPTIONAL MATCH (affected)-[:HAS_TAG]->(tag)
    RETURN DISTINCT affected.id AS entity_id,
           affected.entity_type AS entity_type,
           affected.name AS name,
           min(depth) AS depth,
           max(path_confidence) AS path_confidence,
           collect(DISTINCT tag.category) AS tags
    ORDER BY depth, path_confidence DESC
    LIMIT $max_nodes
    """


@router.get(
    "/{entity_id:path}",
    response_model=ImpactAnalysisResponse,
    summary="Analyze downstream impact",
    description=(
        "Analyze which entities would be affected by changes to the specified entity. "
        "Follows DERIVES_FROM, DEPENDS_ON, and SOURCES_FROM relationships downstream."
    ),
)
async def analyze_impact(
    entity_id: str,
    max_depth: int = Query(
        default=5,
        ge=1,
        le=10,
        description="Maximum traversal depth",
    ),
    max_nodes: int = Query(
        default=500,
        ge=1,
        le=2000,
        description="Maximum number of affected entities to return",
    ),
    include_tags: bool = Query(
        default=True,
        description="Include tag categories on affected entities",
    ),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Analyze downstream impact of changes to an entity."""
    start = time.time()

    # Verify entity exists
    check_query = "MATCH (e:Entity) WHERE e.id = $entity_id RETURN e.id AS id"
    check_results = storage.query(check_query, {"entity_id": entity_id})
    if not check_results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity not found: {entity_id}",
        )

    # Build and execute impact query
    cypher = _build_impact_query(max_depth)

    try:
        results = storage.query(cypher, {
            "entity_id": entity_id,
            "max_nodes": max_nodes,
        })
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Impact analysis failed: {e}",
        )

    took_ms = int((time.time() - start) * 1000)

    affected = []
    for row in results:
        tags = row.get("tags", [])
        # Filter out None values from tag list
        tags = [t for t in tags if t is not None] if include_tags else []

        affected.append(ImpactedEntity(
            entity_id=row.get("entity_id", ""),
            entity_type=row.get("entity_type"),
            name=row.get("name"),
            depth=row.get("depth", 0),
            path_confidence=row.get("path_confidence", 1.0),
            tags=tags,
        ))

    return ImpactAnalysisResponse(
        root_entity_id=entity_id,
        affected_entities=affected,
        total_affected=len(affected),
        max_depth=max_depth,
        took_ms=took_ms,
    )
