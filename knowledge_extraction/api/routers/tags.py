"""
Tag Propagation API Router.

Endpoints for ingesting externally-detected tags, querying tag assignments,
and triggering tag propagation along lineage edges.
"""

import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...tags import PropagationEngine, TagAssignment, TagCategory
from ...tags.taxonomy import map_infotype_to_categories


router = APIRouter(
    prefix="/tags",
    tags=["tags"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"},
    },
)


# --- Request/Response schemas ---

class TagDetection(BaseModel):
    """A single tag detection from an external system."""
    entity_id: str = Field(description="Canonical entity ID")
    infotype: str = Field(description="SDP infotype identifier (e.g., 'EMAIL_ADDRESS')")
    confidence: float = Field(ge=0.0, le=1.0, description="Detection confidence")
    source: str = Field(default="sdp", description="Detection source (sdp, gemini, manual)")


class IngestRequest(BaseModel):
    """Batch tag ingestion request."""
    tags: List[TagDetection] = Field(description="Tag detections to ingest")
    auto_propagate: bool = Field(
        default=False,
        description="Trigger propagation after ingestion",
    )


class IngestResponse(BaseModel):
    """Batch tag ingestion response."""
    tags_ingested: int
    tags_skipped: int
    categories_assigned: Dict[str, int]
    errors: List[str]
    took_ms: float


class TagDetail(BaseModel):
    """A tag assigned to an entity."""
    id: str
    infotype: str
    category: str
    confidence: float
    source: str
    is_propagated: bool
    detected_at: Optional[str] = None


class EntityTagsResponse(BaseModel):
    """All tags for a specific entity."""
    entity_id: str
    tags: List[TagDetail]
    total_tags: int
    took_ms: float


class TagSearchResult(BaseModel):
    """An entity with matching tags."""
    entity_id: str
    entity_type: Optional[str] = None
    name: Optional[str] = None
    tags: List[TagDetail]


class TagSearchResponse(BaseModel):
    """Tag search results."""
    category: str
    results: List[TagSearchResult]
    total: int
    took_ms: float


class PropagateRequest(BaseModel):
    """Propagation trigger request."""
    entity_id: Optional[str] = Field(
        default=None,
        description="Entity to propagate from (null for full batch)",
    )
    dry_run: bool = Field(default=False, description="Preview without changes")


class PropagateResponse(BaseModel):
    """Propagation result."""
    tags_propagated: int
    tags_skipped: int
    entities_visited: int
    lineage_edges_traversed: int
    execution_time_ms: float
    errors: List[str]


# --- Endpoints ---
# NOTE: /search and /propagate must be defined BEFORE /{entity_id:path}
# because path parameters are catch-all in FastAPI.

@router.post(
    "/ingest",
    response_model=IngestResponse,
    summary="Ingest tag detections",
    description="Accept a batch of tag detections from external systems (SDP, Gemini).",
)
async def ingest_tags(
    request: IngestRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Ingest externally-detected tags and store in the graph."""
    start = time.time()
    engine = PropagationEngine(storage)

    # Build TagAssignment objects from detections
    assignments: List[TagAssignment] = []
    categories_assigned: Dict[str, int] = {}
    errors: List[str] = []

    for detection in request.tags:
        categories = map_infotype_to_categories(detection.infotype)
        for category in categories:
            tag_id = f"tag:{detection.entity_id}:{category.value}:{detection.infotype}"
            assignments.append(TagAssignment(
                id=tag_id,
                entity_id=detection.entity_id,
                infotype=detection.infotype,
                category=category,
                confidence=detection.confidence,
                source=detection.source,
                is_propagated=False,
                detected_at=datetime.utcnow(),
            ))
            categories_assigned[category.value] = (
                categories_assigned.get(category.value, 0) + 1
            )

    # Ingest
    result = engine.ingest_tags(assignments)

    # Auto-propagate if requested
    if request.auto_propagate:
        entity_ids = {d.entity_id for d in request.tags}
        for entity_id in entity_ids:
            prop_result = engine.propagate_from_entity(entity_id)
            errors.extend(prop_result.errors)

    errors.extend(result.errors)
    took_ms = (time.time() - start) * 1000

    return IngestResponse(
        tags_ingested=result.tags_ingested,
        tags_skipped=result.tags_skipped,
        categories_assigned=categories_assigned,
        errors=errors,
        took_ms=round(took_ms, 2),
    )


@router.get(
    "/search",
    response_model=TagSearchResponse,
    summary="Search entities by tag",
    description="Search for entities with a specific tag category.",
)
async def search_by_tag(
    category: str = Query(description="Tag category to search for"),
    min_confidence: float = Query(default=0.0, ge=0.0, le=1.0, description="Minimum confidence"),
    include_propagated: bool = Query(default=True, description="Include propagated tags"),
    limit: int = Query(default=50, ge=1, le=500, description="Max results"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Search for entities with specific tag categories."""
    start = time.time()

    propagated_filter = ""
    if not include_propagated:
        propagated_filter = "AND t.is_propagated = false"

    query = f"""
        MATCH (e:Entity)-[:HAS_TAG]->(t:TagAssignment)
        WHERE t.category = $category
          AND t.confidence >= $min_confidence
          {propagated_filter}
        RETURN e.id as entity_id, e.entity_type as entity_type, e.name as name,
               collect({{
                   id: t.id, infotype: t.infotype, category: t.category,
                   confidence: t.confidence, source: t.source,
                   is_propagated: t.is_propagated, detected_at: t.detected_at
               }}) as tags
        ORDER BY e.id
        LIMIT $limit
    """
    records = storage.execute_query(query, {
        "category": category,
        "min_confidence": min_confidence,
        "limit": limit,
    })

    results = []
    for r in records:
        tags = [
            TagDetail(
                id=t.get("id", ""),
                infotype=t.get("infotype", ""),
                category=t.get("category", ""),
                confidence=t.get("confidence", 0.0),
                source=t.get("source", ""),
                is_propagated=t.get("is_propagated", False),
                detected_at=t.get("detected_at"),
            )
            for t in r.get("tags", [])
        ]
        results.append(TagSearchResult(
            entity_id=r["entity_id"],
            entity_type=r.get("entity_type"),
            name=r.get("name"),
            tags=tags,
        ))

    took_ms = (time.time() - start) * 1000
    return TagSearchResponse(
        category=category,
        results=results,
        total=len(results),
        took_ms=round(took_ms, 2),
    )


@router.get(
    "/{entity_id:path}",
    response_model=EntityTagsResponse,
    summary="Get entity tags",
    description="Get all tags assigned to an entity (both detected and propagated).",
)
async def get_entity_tags(
    entity_id: str,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Get all tags for a specific entity."""
    start = time.time()

    # Verify entity exists
    entity_check = storage.execute_query(
        "MATCH (e:Entity {id: $entity_id}) RETURN e.id as id",
        {"entity_id": entity_id},
    )
    if not entity_check:
        raise HTTPException(status_code=404, detail=f"Entity not found: {entity_id}")

    # Get tags
    query = """
        MATCH (e:Entity {id: $entity_id})-[:HAS_TAG]->(t:TagAssignment)
        RETURN t.id as id, t.infotype as infotype, t.category as category,
               t.confidence as confidence, t.source as source,
               t.is_propagated as is_propagated, t.detected_at as detected_at
        ORDER BY t.confidence DESC
    """
    records = storage.execute_query(query, {"entity_id": entity_id})

    tags = [
        TagDetail(
            id=r["id"],
            infotype=r.get("infotype", ""),
            category=r["category"],
            confidence=r["confidence"],
            source=r.get("source", ""),
            is_propagated=r.get("is_propagated", False),
            detected_at=r.get("detected_at"),
        )
        for r in records
    ]

    took_ms = (time.time() - start) * 1000
    return EntityTagsResponse(
        entity_id=entity_id,
        tags=tags,
        total_tags=len(tags),
        took_ms=round(took_ms, 2),
    )


@router.post(
    "/propagate",
    response_model=PropagateResponse,
    summary="Trigger tag propagation",
    description="Trigger batch propagation across the graph or from a specific entity.",
)
async def trigger_propagation(
    request: PropagateRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Trigger tag propagation along lineage edges."""
    engine = PropagationEngine(storage)

    if request.entity_id:
        result = engine.propagate_from_entity(request.entity_id)
    else:
        result = engine.propagate_all()

    return PropagateResponse(
        tags_propagated=result.tags_propagated,
        tags_skipped=result.tags_skipped,
        entities_visited=result.entities_visited,
        lineage_edges_traversed=result.lineage_edges_traversed,
        execution_time_ms=round(result.execution_time_ms, 2),
        errors=result.errors,
    )
