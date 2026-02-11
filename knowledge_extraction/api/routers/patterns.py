"""
Pattern Templates API Router.

Endpoints for listing and executing reusable graph pattern templates.
Templates are parameterized Cypher queries for common graph inspections.

Part of Phase 21.8: API Enrichment.
"""

import time
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status

from ..dependencies import get_neo4j_adapter
from ..models.requests import PatternExecutionRequest
from ..models.responses import (
    PatternTemplate,
    PatternParameter,
    PatternTemplateListResponse,
    PatternMatch,
    PatternExecutionResponse,
    PatternSuggestionsResponse,
)
from ...storage.neo4j_adapter import Neo4jAdapter


router = APIRouter(
    prefix="/patterns",
    tags=["patterns"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Template not found"},
        500: {"description": "Internal server error"},
    },
)


# ============================================================================
# Pattern Template Definitions
# ============================================================================

PATTERN_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "find-untagged-downstream": {
        "id": "find-untagged-downstream",
        "name": "Find Untagged Downstream Entities",
        "description": "Find entities downstream of tagged entities that lack tags themselves.",
        "category": "governance",
        "parameters": [
            {"name": "tag_category", "type": "string", "description": "Filter by tag category", "required": False, "default": None, "suggestions_key": "tag_category"},
            {"name": "max_depth", "type": "integer", "description": "Maximum traversal depth", "required": False, "default": 3},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH (tagged:Entity)-[:HAS_TAG]->(t:Tag)
            {tag_filter}
            WITH tagged
            MATCH path = (tagged)<-[:DERIVES_FROM|DEPENDS_ON|SOURCES_FROM*1..{max_depth}]-(downstream:Entity)
            WHERE NOT (downstream)-[:HAS_TAG]->()
            RETURN DISTINCT downstream.id AS entity_id, downstream.entity_type AS entity_type,
                   downstream.name AS name, length(path) AS depth
            ORDER BY depth
            LIMIT {limit}
        """,
    },
    "find-pii-exposure": {
        "id": "find-pii-exposure",
        "name": "Find PII Exposure Paths",
        "description": "Find downstream entities that may contain PII based on lineage from PII-tagged sources.",
        "category": "governance",
        "parameters": [
            {"name": "max_depth", "type": "integer", "description": "Maximum traversal depth", "required": False, "default": 5},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH (pii:Entity)-[:HAS_TAG]->(t:Tag)
            WHERE t.category IN ['PII', 'SENSITIVE', 'PII_ANONYMIZED']
            WITH pii, t.category AS source_tag
            MATCH path = (pii)<-[:DERIVES_FROM|DEPENDS_ON|SOURCES_FROM*1..{max_depth}]-(downstream:Entity)
            RETURN DISTINCT downstream.id AS entity_id, downstream.entity_type AS entity_type,
                   downstream.name AS name, length(path) AS depth, source_tag,
                   pii.id AS pii_source
            ORDER BY depth
            LIMIT {limit}
        """,
    },
    "find-orphan-entities": {
        "id": "find-orphan-entities",
        "name": "Find Orphan Entities",
        "description": "Find entities with no relationships (isolated nodes).",
        "category": "quality",
        "parameters": [
            {"name": "entity_type", "type": "string", "description": "Filter by entity type", "required": False, "default": None, "suggestions_key": "entity_type"},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH (e:Entity)
            WHERE NOT (e)-[]-()
            {type_filter}
            RETURN e.id AS entity_id, e.entity_type AS entity_type, e.name AS name
            ORDER BY e.name
            LIMIT {limit}
        """,
    },
    "find-low-confidence-paths": {
        "id": "find-low-confidence-paths",
        "name": "Find Low Confidence Paths",
        "description": "Find relationship paths where cumulative confidence is below a threshold.",
        "category": "quality",
        "parameters": [
            {"name": "confidence_threshold", "type": "float", "description": "Maximum confidence threshold", "required": False, "default": 0.5},
            {"name": "max_depth", "type": "integer", "description": "Maximum path depth", "required": False, "default": 3},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH path = (a:Entity)-[rels*1..{max_depth}]->(b:Entity)
            WITH a, b, path,
                 reduce(conf = 1.0, r IN relationships(path) | conf * coalesce(r.confidence, 1.0)) AS path_confidence
            WHERE path_confidence < $confidence_threshold AND path_confidence > 0
            RETURN a.id AS source_id, b.id AS target_id,
                   a.name AS source_name, b.name AS target_name,
                   length(path) AS depth, path_confidence
            ORDER BY path_confidence ASC
            LIMIT {limit}
        """,
    },
    "find-stale-entities": {
        "id": "find-stale-entities",
        "name": "Find Stale Entities",
        "description": "Find entities that haven't been updated recently.",
        "category": "quality",
        "parameters": [
            {"name": "stale_days", "type": "integer", "description": "Days since last update to consider stale", "required": False, "default": 90},
            {"name": "entity_type", "type": "string", "description": "Filter by entity type", "required": False, "default": None, "suggestions_key": "entity_type"},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH (e:Entity)
            WHERE e.extracted_at < datetime() - duration({days: $stale_days})
            {type_filter}
            RETURN e.id AS entity_id, e.entity_type AS entity_type, e.name AS name,
                   e.extracted_at AS last_updated
            ORDER BY e.extracted_at ASC
            LIMIT {limit}
        """,
    },
    "find-cross-system-gaps": {
        "id": "find-cross-system-gaps",
        "name": "Find Cross-System Gaps",
        "description": "Find entities in one system that lack SAME_AS links to another system.",
        "category": "discovery",
        "parameters": [
            {"name": "source_system", "type": "string", "description": "Source system name", "required": True, "default": None, "suggestions_key": "source_system"},
            {"name": "target_system", "type": "string", "description": "Target system name", "required": True, "default": None, "suggestions_key": "source_system"},
            {"name": "limit", "type": "integer", "description": "Maximum results", "required": False, "default": 100},
        ],
        "cypher": """
            MATCH (e:Entity)
            WHERE e.source_system = $source_system
              AND NOT (e)-[:SAME_AS]-(:Entity {source_system: $target_system})
            RETURN e.id AS entity_id, e.entity_type AS entity_type, e.name AS name,
                   e.source_system AS source_system
            ORDER BY e.name
            LIMIT {limit}
        """,
    },
}


def _validate_depth(value: Any, param_name: str, min_val: int = 1, max_val: int = 10) -> int:
    """Validate and return an integer depth parameter."""
    try:
        val = int(value)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Parameter '{param_name}' must be an integer",
        )
    if val < min_val or val > max_val:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Parameter '{param_name}' must be between {min_val} and {max_val}",
        )
    return val


def _validate_limit(value: Any) -> int:
    """Validate and return a limit parameter."""
    return _validate_depth(value, "limit", min_val=1, max_val=1000)


def _build_query(template_id: str, params: Dict[str, Any]) -> tuple:
    """
    Build an executable Cypher query from a template and parameters.

    Returns (cypher_string, cypher_params_dict).
    Uses validated integer interpolation for depth (no injection risk since
    they are validated integers), and $-params for string values.
    """
    template = PATTERN_TEMPLATES[template_id]
    cypher = template["cypher"]
    cypher_params: Dict[str, Any] = {}

    # Get defaults for missing params
    for param_def in template["parameters"]:
        name = param_def["name"]
        if name not in params or params[name] is None:
            if param_def.get("required"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Required parameter '{name}' is missing",
                )
            params[name] = param_def["default"]

    # Handle max_depth interpolation (validated integer, safe for interpolation)
    if "max_depth" in params and params["max_depth"] is not None:
        max_depth = _validate_depth(params["max_depth"], "max_depth")
        cypher = cypher.replace("{max_depth}", str(max_depth))

    # Handle limit interpolation
    if "limit" in params and params["limit"] is not None:
        limit = _validate_limit(params["limit"])
        cypher = cypher.replace("{limit}", str(limit))

    # Handle optional filters
    if "{tag_filter}" in cypher:
        if params.get("tag_category"):
            cypher = cypher.replace("{tag_filter}", "WHERE t.category = $tag_category")
            cypher_params["tag_category"] = params["tag_category"]
        else:
            cypher = cypher.replace("{tag_filter}", "")

    if "{type_filter}" in cypher:
        if params.get("entity_type"):
            cypher = cypher.replace("{type_filter}", "AND e.entity_type = $entity_type")
            cypher_params["entity_type"] = params["entity_type"]
        else:
            cypher = cypher.replace("{type_filter}", "")

    # Handle $-parameterized values
    if "confidence_threshold" in params and params["confidence_threshold"] is not None:
        cypher_params["confidence_threshold"] = float(params["confidence_threshold"])

    if "stale_days" in params and params["stale_days"] is not None:
        cypher_params["stale_days"] = _validate_depth(params["stale_days"], "stale_days", 1, 3650)

    if "source_system" in params and params["source_system"] is not None:
        cypher_params["source_system"] = str(params["source_system"])

    if "target_system" in params and params["target_system"] is not None:
        cypher_params["target_system"] = str(params["target_system"])

    return cypher, cypher_params


# ============================================================================
# Endpoints
# ============================================================================

@router.get(
    "/templates",
    response_model=PatternTemplateListResponse,
    summary="List pattern templates",
    description="List all available pattern templates with their parameters.",
)
async def list_templates():
    """Return all available pattern templates."""
    templates = []
    for tid, tdef in PATTERN_TEMPLATES.items():
        templates.append(PatternTemplate(
            id=tdef["id"],
            name=tdef["name"],
            description=tdef["description"],
            category=tdef["category"],
            parameters=[PatternParameter(**p) for p in tdef["parameters"]],
        ))

    return PatternTemplateListResponse(templates=templates, total=len(templates))


@router.get(
    "/suggestions",
    response_model=PatternSuggestionsResponse,
    summary="Get parameter suggestions",
    description="Get available values for pattern parameters (entity types, source systems, tag categories).",
)
async def get_suggestions(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Return distinct values for pattern parameter lookahead."""
    entity_types: list[str] = []
    source_systems: list[str] = []
    tag_categories: list[str] = []

    try:
        rows = storage.query(
            "MATCH (e:Entity) "
            "RETURN DISTINCT e.entity_type AS val ORDER BY val"
        )
        entity_types = [r["val"] for r in rows if r.get("val")]
    except Exception:
        pass

    try:
        rows = storage.query(
            "MATCH (e:Entity) "
            "RETURN DISTINCT e.source_system AS val ORDER BY val"
        )
        source_systems = [r["val"] for r in rows if r.get("val")]
    except Exception:
        pass

    try:
        rows = storage.query(
            "MATCH (t:Tag) "
            "RETURN DISTINCT t.category AS val ORDER BY val"
        )
        tag_categories = [r["val"] for r in rows if r.get("val")]
    except Exception:
        pass

    return PatternSuggestionsResponse(
        entity_type=entity_types,
        source_system=source_systems,
        tag_category=tag_categories,
    )


@router.post(
    "/execute",
    response_model=PatternExecutionResponse,
    summary="Execute pattern template",
    description="Execute a pattern template with provided parameters.",
)
async def execute_template(
    request: PatternExecutionRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Execute a pattern template and return matches."""
    if request.template_id not in PATTERN_TEMPLATES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template not found: {request.template_id}",
        )

    params = dict(request.parameters)
    if "limit" not in params:
        params["limit"] = request.limit

    cypher, cypher_params = _build_query(request.template_id, params)

    start = time.time()
    try:
        results = storage.query(cypher, cypher_params)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pattern execution failed: {e}",
        )
    took_ms = int((time.time() - start) * 1000)

    matches = []
    for row in results:
        match = PatternMatch(
            entity_id=row.get("entity_id") or row.get("source_id"),
            entity_type=row.get("entity_type"),
            name=row.get("name") or row.get("source_name"),
            properties={k: v for k, v in row.items()
                        if k not in ("entity_id", "entity_type", "name")},
        )
        matches.append(match)

    return PatternExecutionResponse(
        template_id=request.template_id,
        matches=matches,
        total=len(matches),
        took_ms=took_ms,
    )
