"""
KG Governance MCP Server.

Quality monitoring, tag governance, pattern inspection, and health metrics
for the Knowledge Graph. Provides 6 tools for graph health assessment,
tag querying, pattern inspection, layer health, feedback, and export.
"""

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-governance")
api = GraphAPIClient()

VALID_EXPORT_FORMATS = {"cytoscape", "d3", "graphml"}


@mcp.tool()
async def get_graph_health(
    include_trends: bool = False,
    trend_days: int = 30,
    include_layer_health: bool = False,
) -> dict:
    """Get composite graph quality score (0-100) with density, confidence, freshness metrics.

    Optionally include historical trends and per-layer health breakdown.

    Args:
        include_trends: Include historical trend data (default: False)
        trend_days: Number of days of trend history (default: 30)
        include_layer_health: Include per-layer health breakdown (default: False)
    """
    try:
        health = await api.get("graph/health")
        result: dict = {"health": health, "trends": [], "layer_health": {}}

        if include_trends:
            trends = await api.get("graph/health/trends", params={"days": trend_days})
            result["trends"] = trends

        if include_layer_health:
            layer_health = await api.get("layers/health")
            result["layer_health"] = layer_health

        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def query_tags(
    action: str,
    category: str | None = None,
    entity_id: str | None = None,
    min_confidence: float | None = None,
) -> dict:
    """Search entities by tag category (PII, SENSITIVE, etc.) or get all tags for a specific entity.

    Use action='search' with category, or action='get' with entity_id.

    Args:
        action: Action to perform — "search" or "get"
        category: Tag category to search for (used with action='search')
        entity_id: Entity identifier (required with action='get')
        min_confidence: Minimum confidence threshold (used with action='search')
    """
    try:
        if action == "search":
            result = await api.get(
                "tags/search",
                params={"category": category, "min_confidence": min_confidence},
            )
            return result
        elif action == "get":
            if not entity_id:
                return {"error": "entity_id is required for action='get'"}
            result = await api.get(f"tags/{entity_id}")
            return result
        else:
            return {"error": f"Unknown action '{action}'. Use 'search' or 'get'."}
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def run_pattern_inspection(
    pattern: str,
    parameters: dict | None = None,
    limit: int = 100,
) -> dict:
    """Execute a governance pattern inspection.

    Available patterns: 'find-pii-exposure', 'find-untagged-downstream',
    'find-orphan-entities', 'find-low-confidence-paths', 'find-stale-entities',
    'find-cross-system-gaps'. Pass pattern-specific parameters as a dict.

    Args:
        pattern: Pattern template ID to execute
        parameters: Pattern-specific parameters
        limit: Maximum results (default: 100)
    """
    try:
        result = await api.post(
            "patterns/execute",
            json_data={
                "template_id": pattern,
                "parameters": parameters or {},
                "limit": limit,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def check_layer_health(
    layer: str,
    action: str = "health",
    limit: int = 50,
) -> dict:
    """Check health of a specific graph layer (business/semantic/logical/physical/metadata).

    Actions: 'health' (quality metrics), 'orphans' (disconnected entities),
    'metrics' (detailed stats).

    Args:
        layer: Layer name (physical/logical/semantic/business/metadata)
        action: Action to perform — "health", "orphans", or "metrics" (default: "health")
        limit: Maximum orphan results (used with action='orphans', default: 50)
    """
    try:
        if action == "health":
            result = await api.get(f"layers/{layer}/health")
            return result
        elif action == "orphans":
            result = await api.get(f"layers/{layer}/orphans", params={"limit": limit})
            return result
        elif action == "metrics":
            result = await api.get(f"layers/{layer}/metrics")
            return result
        else:
            return {"error": f"Unknown action '{action}'. Use 'health', 'orphans', or 'metrics'."}
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def submit_feedback(
    entity_id: str,
    signal: str,
    feedback_type: str,
    details: str | None = None,
) -> dict:
    """Submit feedback on an entity for confidence adjustment.

    Signal: 'positive', 'negative', or 'correction'. Feedback type: 'relevance',
    'accuracy', 'completeness'. Used by the learning loop to improve recommendations.

    Args:
        entity_id: Entity to provide feedback on
        signal: Feedback signal — "positive", "negative", or "correction"
        feedback_type: Type of feedback — "relevance", "accuracy", or "completeness"
        details: Optional additional details about the feedback
    """
    try:
        result = await api.post(
            "feedback",
            json_data={
                "entity_id": entity_id,
                "signal": signal,
                "feedback_type": feedback_type,
                "details": details,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def export_graph(
    format: str,
    entity_ids: list[str] | None = None,
    max_nodes: int = 100,
) -> dict:
    """Export a graph subset in a visualization-ready format.

    Formats: 'cytoscape' (Cytoscape.js JSON), 'd3' (D3.js force layout),
    'graphml' (XML graph format). Optionally filter to specific entities.

    Args:
        format: Export format — "cytoscape", "d3", or "graphml"
        entity_ids: Optional list of entity IDs to include
        max_nodes: Maximum number of nodes to export (default: 100)
    """
    if format not in VALID_EXPORT_FORMATS:
        return {"error": f"Invalid format '{format}'. Use one of: {', '.join(sorted(VALID_EXPORT_FORMATS))}"}

    try:
        result = await api.get(
            f"export/{format}",
            params={
                "entity_ids": ",".join(entity_ids) if entity_ids else None,
                "max_nodes": max_nodes,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


if __name__ == "__main__":
    mcp.run()
