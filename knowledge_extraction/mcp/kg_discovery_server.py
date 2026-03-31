"""
KG Discovery MCP Server.

Search, explore, and browse entities in the Knowledge Graph.
Provides 6 tools for entity discovery, neighborhood exploration,
similarity search, and graph statistics.
"""

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-discovery")
api = GraphAPIClient()


@mcp.tool()
async def search_entities(
    query: str,
    entity_types: str | None = None,
    user_role: str | None = None,
    fuzzy: bool = True,
    limit: int = 20,
) -> dict:
    """Unified search across all entity types with role-based personalization.

    Search the knowledge graph for entities matching a text query. Supports
    filtering by entity type and role-based result personalization.

    Args:
        query: Search text (entity names, descriptions, properties)
        entity_types: Comma-separated entity types to filter (e.g., "table,column")
        user_role: Personalization role (sales/marketing/finance/engineering/data/executive)
        fuzzy: Enable fuzzy matching (default: True)
        limit: Maximum results (default: 20)
    """
    try:
        result = await api.get(
            "fast/search",
            params={
                "q": query,
                "entity_type": entity_types,
                "role": user_role,
                "fuzzy": fuzzy,
                "limit": limit,
            },
        )
        return {
            "results": result.get("results", []),
            "total": result.get("total_found", 0),
            "query": query,
        }
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def get_entity_details(
    entity_id: str,
    include_relationships: bool = True,
    include_tags: bool = True,
) -> dict:
    """Get full details for an entity including relationships and tags.

    Retrieves the entity's properties, optionally with its relationships
    and applied tags.

    Args:
        entity_id: The entity identifier
        include_relationships: Include entity relationships (default: True)
        include_tags: Include entity tags (default: True)
    """
    try:
        entity = await api.get(f"entities/{entity_id}")
        result: dict = {"entity": entity}

        if include_relationships:
            rels = await api.get(f"entities/{entity_id}/relationships")
            result["relationships"] = rels
        else:
            result["relationships"] = []

        if include_tags:
            tags = await api.get(f"tags/{entity_id}")
            result["tags"] = tags
        else:
            result["tags"] = []

        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def explore_neighborhood(
    entity_id: str,
    hops: int = 2,
    direction: str = "both",
    entity_types: str | None = None,
) -> dict:
    """Explore entities reachable within N hops of a starting entity.

    Discover the neighborhood around an entity by traversing relationships
    up to the specified depth.

    Args:
        entity_id: Starting entity identifier
        hops: Maximum traversal depth (default: 2)
        direction: Traversal direction — "both", "outgoing", or "incoming" (default: "both")
        entity_types: Comma-separated entity types to filter results
    """
    try:
        result = await api.get(
            f"paths/{entity_id}/reachable",
            params={
                "max_hops": hops,
                "direction": direction,
                "entity_types": entity_types,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def find_similar_entities(
    entity_id: str | None = None,
    text_query: str | None = None,
    algorithm: str = "structural",
    min_score: float = 0.5,
) -> dict:
    """Find entities similar to a given entity or text query.

    Uses structural or embedding-based similarity algorithms to find
    related entities in the knowledge graph.

    Args:
        entity_id: Find entities similar to this entity
        text_query: Find entities similar to this text description
        algorithm: Similarity algorithm — "structural" or "embedding" (default: "structural")
        min_score: Minimum similarity score threshold 0.0-1.0 (default: 0.5)
    """
    try:
        if entity_id:
            result = await api.get(
                f"similarity/entities/{entity_id}/similar",
                params={"algorithm": algorithm, "min_score": min_score},
            )
        elif text_query:
            result = await api.post(
                "similarity/search",
                json_data={"query": text_query, "min_score": min_score},
            )
        else:
            return {"error": "Either entity_id or text_query must be provided"}
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def get_graph_statistics(
    include_layer_breakdown: bool = False,
) -> dict:
    """Get overall knowledge graph statistics and health metrics.

    Returns entity counts, relationship counts, and graph density metrics.
    Optionally includes a breakdown by architectural layer.

    Args:
        include_layer_breakdown: Include per-layer entity/relationship counts (default: False)
    """
    try:
        stats = await api.get("statistics")
        result: dict = {"statistics": stats}

        if include_layer_breakdown:
            layers = await api.get("layers/overview")
            result["layers"] = layers
        else:
            result["layers"] = {}

        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def list_entities_by_layer(
    layer: str,
    entity_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """List entities belonging to a specific architectural layer.

    Browse entities within a layer (physical, logical, semantic, business,
    or metadata) with optional type filtering and pagination.

    Args:
        layer: Layer name (physical/logical/semantic/business/metadata)
        entity_type: Filter by entity type within the layer
        limit: Maximum results per page (default: 50)
        offset: Pagination offset (default: 0)
    """
    try:
        result = await api.get(
            f"layers/{layer}/entities",
            params={
                "entity_type": entity_type,
                "limit": limit,
                "offset": offset,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


if __name__ == "__main__":
    mcp.run()
