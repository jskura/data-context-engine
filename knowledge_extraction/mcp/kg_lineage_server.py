"""
kg-lineage MCP server.

Trace data lineage, analyze impact, find paths and joins in the Knowledge Graph.

Tools:
    - trace_lineage: Trace upstream/downstream data lineage
    - analyze_impact: Analyze downstream impact of changes
    - find_paths: Find paths between two entities
    - discover_joins: Discover join relationships for tables
    - find_duplicates: Detect potential duplicate entities
    - relate_terms: Show how two business terms relate and how to join their physical tables
"""

import asyncio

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


@mcp.tool()
async def relate_terms(
    term_a: str,
    term_b: str,
    user_role: str | None = None,
    max_hops: int = 6,
) -> dict:
    """Show how two business terms relate and how to join their physical tables.

    Resolves both terms to their physical data assets, finds the semantic
    relationship path between them in the knowledge graph, and discovers
    the physical SQL join path between the resolved tables.

    Example: relate_terms("revenue", "customers") →
      - Term resolutions (revenue → fct_orders, customers → dim_customers)
      - Semantic path through the graph linking the two terms
      - Physical join path (fct_orders JOIN dim_customers ON customer_id)

    Args:
        term_a: First business term (e.g., "revenue", "churn rate")
        term_b: Second business term (e.g., "customers", "subscriptions")
        user_role: Personalization role for term disambiguation (sales/marketing/finance/engineering/data/executive)
        max_hops: Maximum hops for semantic path search (default: 6)
    """
    try:
        # Step 1: Resolve both terms in parallel
        resolve_a, resolve_b = await asyncio.gather(
            api.get("fast/terms/resolve", params={"term": term_a, "role": user_role}),
            api.get("fast/terms/resolve", params={"term": term_b, "role": user_role}),
        )

        result: dict = {
            "term_a": {"term": term_a, "resolution": resolve_a},
            "term_b": {"term": term_b, "resolution": resolve_b},
        }

        # Step 2: Find semantic path between term entities
        term_a_id = _extract_entity_id(resolve_a)
        term_b_id = _extract_entity_id(resolve_b)

        if term_a_id and term_b_id:
            try:
                semantic_path = await api.get(
                    "paths",
                    params={
                        "from": term_a_id,
                        "to": term_b_id,
                        "algorithm": "shortest",
                        "max_hops": max_hops,
                    },
                )
                result["semantic_path"] = semantic_path
            except GraphAPIError:
                result["semantic_path"] = {"paths": [], "note": "No semantic path found between terms"}
        else:
            result["semantic_path"] = {"paths": [], "note": "Could not resolve term entity IDs for path search"}

        # Step 3: Find physical join path between resolved tables
        table_ids = _extract_table_ids(resolve_a) + _extract_table_ids(resolve_b)
        unique_table_ids = list(dict.fromkeys(table_ids))  # deduplicate, preserve order

        if len(unique_table_ids) >= 2:
            try:
                join_path = await api.post(
                    "paths/recommend",
                    json_data={"table_ids": unique_table_ids},
                )
                result["physical_join_path"] = join_path
            except GraphAPIError:
                result["physical_join_path"] = {"recommendations": [], "note": "No physical join path found between resolved tables"}
        else:
            result["physical_join_path"] = {
                "recommendations": [],
                "note": f"Need at least 2 distinct tables to find join paths (found {len(unique_table_ids)})",
                "resolved_table_ids": unique_table_ids,
            }

        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


def _extract_entity_id(resolution: dict) -> str | None:
    """Extract the primary entity ID from a term resolution response."""
    # The /fast/terms/resolve endpoint returns matches with entity details
    matches = resolution.get("matches", [])
    if matches and isinstance(matches, list):
        first = matches[0]
        return first.get("entity_id") or first.get("id") or first.get("canonical_id")
    # Fallback: check top-level fields
    return resolution.get("entity_id") or resolution.get("id")


def _extract_table_ids(resolution: dict) -> list[str]:
    """Extract physical table IDs from a term resolution response."""
    table_ids = []
    matches = resolution.get("matches", [])
    if isinstance(matches, list):
        for match in matches:
            # Direct table reference
            tables = match.get("tables", [])
            if isinstance(tables, list):
                for t in tables:
                    tid = t.get("id") or t.get("canonical_id") if isinstance(t, dict) else t
                    if tid:
                        table_ids.append(tid)
            # Or the match itself might be a table
            etype = match.get("entity_type", "")
            if etype in ("table", "view") and (match.get("id") or match.get("canonical_id")):
                table_ids.append(match.get("canonical_id") or match.get("id"))
    return table_ids


if __name__ == "__main__":
    mcp.run()
