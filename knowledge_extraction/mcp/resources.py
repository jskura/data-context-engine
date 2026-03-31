"""
MCP resource definitions for the Knowledge Graph Platform.

Provides 12 resources exposing schema, statistics, config, and glossary
data as read-only MCP resources that AI agents can inspect.

Resources are organized into four groups:
- Schema (7): Entity types, relationship types, layers, roles, strategies, patterns, exports
- Stats (2): Graph overview and health score (dynamic, cached)
- Glossary (1): Glossary categories (dynamic, cached)
- Config (2): API base URL and capabilities
"""

import json
import time
from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, GRAPH_API_BASE_URL
from ..core.models import EntityType, RelationshipType
from ..layers.models import Layer, ENTITY_TYPE_TO_LAYER
from ..personalization.models import RoleType


# Simple TTL cache: key -> (value, timestamp)
_cache: Dict[str, tuple] = {}


def _cached(key: str, ttl_seconds: int) -> Optional[str]:
    """Return cached value if still valid, else None."""
    if key in _cache:
        value, timestamp = _cache[key]
        if time.time() - timestamp < ttl_seconds:
            return value
    return None


def _set_cache(key: str, value: str) -> None:
    _cache[key] = (value, time.time())


# Role descriptions (not available from RoleType enum itself)
_ROLE_DESCRIPTIONS: Dict[str, str] = {
    "sales": "Sales team — revenue, pipeline, customer metrics",
    "marketing": "Marketing team — campaigns, attribution, conversion",
    "finance": "Finance team — P&L, budgets, forecasting",
    "engineering": "Engineering team — infrastructure, pipelines, data quality",
    "data": "Data team — all domains, technical depth",
    "executive": "Executive — high-level KPIs, cross-functional",
}

_EXTRACTION_STRATEGIES = [
    {"id": "regex", "description": "Zero-dependency pattern matching (default, fastest)"},
    {"id": "embedding", "description": "Vector similarity via Neo4j semantic index"},
    {"id": "llm_hybrid", "description": "LLM structured extraction + grounding verification"},
]

_PATTERN_TEMPLATES = [
    {"id": "find-pii-exposure", "description": "Find PII data exposed downstream without masking"},
    {"id": "find-untagged-downstream", "description": "Find downstream entities missing governance tags"},
    {"id": "find-orphan-entities", "description": "Find disconnected entities without relationships"},
    {"id": "find-low-confidence-paths", "description": "Find data paths with low confidence links"},
    {"id": "find-stale-entities", "description": "Find entities not updated recently"},
    {"id": "find-cross-system-gaps", "description": "Find gaps between cross-system entity links"},
]

_EXPORT_FORMATS = [
    {"id": "cytoscape", "description": "Cytoscape.js JSON (nodes + edges)"},
    {"id": "d3", "description": "D3.js force-directed layout"},
    {"id": "graphml", "description": "GraphML XML format"},
]

_CAPABILITIES = {
    "tools": 23,
    "resources": 12,
    "prompts": 6,
    "servers": ["kg-discovery", "kg-lineage", "kg-context", "kg-governance"],
    "features": [
        "entity_search",
        "graph_traversal",
        "lineage_tracing",
        "impact_analysis",
        "context_assembly",
        "glossary_browsing",
        "tag_management",
        "pattern_inspection",
        "health_monitoring",
        "feedback_submission",
        "path_finding",
        "duplicate_detection",
    ],
}


def register_resources(server: FastMCP, api: GraphAPIClient) -> None:
    """Register all 12 MCP resources on the given server."""

    # ---------------------------------------------------------------
    # 1. kg://schema/entity-types — all EntityType enum members
    # ---------------------------------------------------------------
    @server.resource("kg://schema/entity-types")
    async def get_entity_types() -> str:
        """All entity types supported by the knowledge graph."""
        data = [{"type": et.name, "value": et.value} for et in EntityType]
        return json.dumps(data, indent=2)

    # ---------------------------------------------------------------
    # 2. kg://schema/relationship-types — all RelationshipType enum members
    # ---------------------------------------------------------------
    @server.resource("kg://schema/relationship-types")
    async def get_relationship_types() -> str:
        """All relationship types supported by the knowledge graph."""
        data = [{"type": rt.name, "value": rt.value} for rt in RelationshipType]
        return json.dumps(data, indent=2)

    # ---------------------------------------------------------------
    # 3. kg://schema/layers — 5 layers with their entity types
    # ---------------------------------------------------------------
    @server.resource("kg://schema/layers")
    async def get_layers() -> str:
        """The 5 graph layers and which entity types belong to each."""
        # Invert ENTITY_TYPE_TO_LAYER: layer -> [entity_types]
        layer_entities: Dict[str, List[str]] = {l.value: [] for l in Layer}
        for entity_type_value, layer in ENTITY_TYPE_TO_LAYER.items():
            layer_entities[layer.value].append(entity_type_value)
        data = [
            {"layer": l.value, "entity_types": sorted(layer_entities[l.value])}
            for l in Layer
        ]
        return json.dumps(data, indent=2)

    # ---------------------------------------------------------------
    # 4. kg://schema/roles — 6 personalization roles with descriptions
    # ---------------------------------------------------------------
    @server.resource("kg://schema/roles")
    async def get_roles() -> str:
        """The 6 personalization roles and their descriptions."""
        data = [
            {
                "role": rt.value,
                "description": _ROLE_DESCRIPTIONS.get(rt.value, ""),
            }
            for rt in RoleType
        ]
        return json.dumps(data, indent=2)

    # ---------------------------------------------------------------
    # 5. kg://schema/extraction-strategies — 3 concept extraction strategies
    # ---------------------------------------------------------------
    @server.resource("kg://schema/extraction-strategies")
    async def get_extraction_strategies() -> str:
        """Available concept extraction strategies for context assembly."""
        return json.dumps(_EXTRACTION_STRATEGIES, indent=2)

    # ---------------------------------------------------------------
    # 6. kg://schema/pattern-templates — 6 governance pattern templates
    # ---------------------------------------------------------------
    @server.resource("kg://schema/pattern-templates")
    async def get_pattern_templates() -> str:
        """Available governance pattern inspection templates."""
        return json.dumps(_PATTERN_TEMPLATES, indent=2)

    # ---------------------------------------------------------------
    # 7. kg://schema/export-formats — 3 graph export formats
    # ---------------------------------------------------------------
    @server.resource("kg://schema/export-formats")
    async def get_export_formats() -> str:
        """Available graph export formats."""
        return json.dumps(_EXPORT_FORMATS, indent=2)

    # ---------------------------------------------------------------
    # 8. kg://stats/overview — graph statistics (dynamic, 5 min cache)
    # ---------------------------------------------------------------
    @server.resource("kg://stats/overview")
    async def get_stats_overview() -> str:
        """Graph statistics: entity counts, relationship counts, layer breakdown."""
        cached = _cached("stats_overview", 300)
        if cached is not None:
            return cached
        try:
            result = await api.get("statistics")
            value = json.dumps(result, indent=2)
            _set_cache("stats_overview", value)
            return value
        except GraphAPIError as e:
            return json.dumps({"error": f"Error ({e.status_code}): {e.detail}"})

    # ---------------------------------------------------------------
    # 9. kg://stats/health-score — graph health (dynamic, 5 min cache)
    # ---------------------------------------------------------------
    @server.resource("kg://stats/health-score")
    async def get_health_score() -> str:
        """Graph health score, density trends, and layer health."""
        cached = _cached("health_score", 300)
        if cached is not None:
            return cached
        try:
            result = await api.get("graph/health")
            value = json.dumps(result, indent=2)
            _set_cache("health_score", value)
            return value
        except GraphAPIError as e:
            return json.dumps({"error": f"Error ({e.status_code}): {e.detail}"})

    # ---------------------------------------------------------------
    # 10. kg://glossary/categories — glossary list (dynamic, 15 min cache)
    # ---------------------------------------------------------------
    @server.resource("kg://glossary/categories")
    async def get_glossary_categories() -> str:
        """Available glossaries and their categories."""
        cached = _cached("glossary_categories", 900)
        if cached is not None:
            return cached
        try:
            result = await api.get("glossary")
            value = json.dumps(result, indent=2)
            _set_cache("glossary_categories", value)
            return value
        except GraphAPIError as e:
            return json.dumps({"error": f"Error ({e.status_code}): {e.detail}"})

    # ---------------------------------------------------------------
    # 11. kg://config/api-base-url — current API base URL
    # ---------------------------------------------------------------
    @server.resource("kg://config/api-base-url")
    async def get_api_base_url() -> str:
        """The Graph API base URL this MCP server connects to."""
        return json.dumps({"base_url": GRAPH_API_BASE_URL})

    # ---------------------------------------------------------------
    # 12. kg://config/capabilities — platform capabilities
    # ---------------------------------------------------------------
    @server.resource("kg://config/capabilities")
    async def get_capabilities() -> str:
        """Platform capabilities: available servers, tools, and features."""
        return json.dumps(_CAPABILITIES, indent=2)
