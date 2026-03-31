"""
kg-lineage MCP server.

Trace data lineage, analyze impact, find paths and joins in the Knowledge Graph.

Tools:
    - trace_lineage: Trace upstream/downstream data lineage
    - analyze_impact: Analyze downstream impact of changes
    - find_paths: Find paths between two entities
    - discover_joins: Discover join relationships for tables
    - find_duplicates: Detect potential duplicate entities
"""

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-lineage")
api = GraphAPIClient()


@mcp.tool()
async def trace_lineage(
    entity_id: str,
    direction: str = "upstream",
    max_depth: int = 5,
    relationship_types: str | None = None,
) -> dict:
    """Trace upstream or downstream data lineage from an entity. Returns a DAG of lineage relationships showing how data flows through transformations."""
    try:
        if direction not in ("upstream", "downstream"):
            return {"error": f"Invalid direction '{direction}'. Must be 'upstream' or 'downstream'."}
        params = {"max_depth": max_depth}
        if relationship_types is not None:
            params["relationship_types"] = relationship_types
        result = await api.get(f"lineage/{entity_id}/{direction}", params=params)
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def analyze_impact(
    entity_id: str,
    max_depth: int = 5,
    include_tags: bool = True,
) -> dict:
    """Analyze downstream impact of changes to an entity. Shows all entities that would be affected, with tag propagation details for governance."""
    try:
        result = await api.get(
            f"impact/{entity_id}",
            params={"max_depth": max_depth, "include_tags": include_tags},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def find_paths(
    from_entity: str,
    to_entity: str,
    algorithm: str = "shortest",
    max_hops: int = 6,
) -> dict:
    """Find paths between two entities in the knowledge graph. Supports shortest path, all paths, and optimal path (with quality scoring) algorithms."""
    try:
        result = await api.get(
            "paths",
            params={
                "from": from_entity,
                "to": to_entity,
                "algorithm": algorithm,
                "max_hops": max_hops,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def discover_joins(
    table_id: str | None = None,
    tables: list[str] | None = None,
    limit: int = 10,
) -> dict:
    """Discover join relationships for tables. Either find all joins for a single table, or find optimal join paths connecting multiple tables."""
    try:
        if table_id:
            result = await api.get(
                f"fast/tables/{table_id}/joins",
                params={"limit": limit},
            )
        elif tables:
            result = await api.post(
                "paths/recommend",
                json_data={"table_ids": tables, "limit": limit},
            )
        else:
            return {"error": "Either table_id or tables must be provided."}
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def find_duplicates(
    threshold: float = 0.7,
    entity_types: str | None = None,
    limit: int = 20,
) -> dict:
    """Detect potential duplicate entities by structural and semantic similarity. Useful for data quality and entity resolution."""
    try:
        result = await api.get(
            "similarity/duplicates",
            params={
                "threshold": threshold,
                "entity_types": entity_types,
                "limit": limit,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


if __name__ == "__main__":
    mcp.run()
