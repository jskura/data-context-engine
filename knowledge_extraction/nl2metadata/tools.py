"""ADK tool functions for NL2Metadata agent.

Tools are created via create_tools() factory which binds an httpx.AsyncClient.
The client is created per-runner invocation and closed after the run.
"""

import logging
from typing import List

import httpx

logger = logging.getLogger(__name__)


def create_tools(client: httpx.AsyncClient) -> List:
    """Create tool functions bound to a specific httpx client."""

    async def search_entities(
        query: str,
        entity_types: str | None = None,
        limit: int = 10,
    ) -> dict:
        """Search across all entity types in the knowledge graph (tables, columns,
        glossary terms, metrics, dbt models, etc.).

        Args:
            query: Search keyword (e.g. "customer", "revenue", "dim_customers")
            entity_types: Comma-separated types to filter (e.g. "table,glossary_term,column")
            limit: Maximum results (default 10)
        """
        try:
            params: dict = {"q": query, "limit": limit}
            if entity_types:
                params["entity_types"] = entity_types.split(",")
            resp = await client.get("/fast/search", params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def search_tables(query: str, limit: int = 10) -> dict:
        """Search specifically for database tables by keyword.

        Args:
            query: Search keyword (e.g. "customer", "revenue", "orders")
            limit: Maximum results (default 10)
        """
        try:
            resp = await client.get(
                "/fast/tables/search", params={"q": query, "limit": limit}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def find_similar_entities(
        text: str,
        entity_types: str | None = None,
        limit: int = 10,
    ) -> dict:
        """Find entities semantically similar to the given text using vector
        embeddings. Catches synonyms that keyword search misses.

        Args:
            text: Natural language text to find similar entities for
            entity_types: Comma-separated types (e.g. "table,glossary_term")
            limit: Maximum results (default 10)
        """
        try:
            body: dict = {"query": text, "limit": limit, "min_score": 0.3}
            if entity_types:
                body["entity_types"] = entity_types.split(",")
            resp = await client.post("/similarity/search", json=body)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_entity_detail(entity_id: str) -> dict:
        """Get full details of a specific entity including all properties
        (description, tags, confidence, timestamps, etc.).

        Args:
            entity_id: Entity ID or name (e.g. "dim_customers", "fct_revenue")
        """
        try:
            resp = await client.get(f"/entities/{entity_id}")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_entity_relationships(entity_id: str) -> dict:
        """Get all relationships of a specific entity (incoming and outgoing).

        Args:
            entity_id: Entity ID or name
        """
        try:
            resp = await client.get(f"/entities/{entity_id}/relationships")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_table_columns(table_id: str, keyword: str | None = None) -> dict:
        """Get columns for a specific table, with data types and descriptions.

        Args:
            table_id: Table entity ID or name (e.g. "dim_customers")
            keyword: Optional keyword to filter columns (e.g. "revenue")
        """
        try:
            params: dict = {"context": table_id, "limit": 50}
            if keyword:
                params["filter_keyword"] = keyword
            resp = await client.get("/fast/columns/suggest", params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def discover_joins(table_id: str, limit: int = 10) -> dict:
        """Discover tables that can be joined with the specified table.

        Args:
            table_id: Table entity ID or name
            limit: Maximum joins to return (default 10)
        """
        try:
            resp = await client.get(
                f"/fast/tables/{table_id}/joins", params={"limit": limit}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def find_path(
        source_id: str, target_id: str, max_hops: int = 5
    ) -> dict:
        """Find the shortest path between two entities in the knowledge graph.

        Args:
            source_id: Source entity ID or name
            target_id: Target entity ID or name
            max_hops: Maximum path length (default 5)
        """
        try:
            resp = await client.get(
                "/paths",
                params={
                    "from": source_id,
                    "to": target_id,
                    "max_hops": max_hops,
                    "algorithm": "shortest",
                },
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_upstream_lineage(entity_id: str, max_hops: int = 5) -> dict:
        """Get upstream lineage — what feeds INTO this entity.

        Args:
            entity_id: Entity ID or name
            max_hops: Maximum lineage depth (default 5)
        """
        try:
            resp = await client.get(
                f"/lineage/{entity_id}/upstream",
                params={"max_hops": max_hops},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_downstream_lineage(entity_id: str, max_hops: int = 5) -> dict:
        """Get downstream lineage — what depends ON this entity.

        Args:
            entity_id: Entity ID or name
            max_hops: Maximum lineage depth (default 5)
        """
        try:
            resp = await client.get(
                f"/lineage/{entity_id}/downstream",
                params={"max_hops": max_hops},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def resolve_term(term: str, role: str | None = None) -> dict:
        """Resolve a business term to its glossary definition and mapped tables.

        Args:
            term: Business term (e.g. "revenue", "churn rate", "MRR")
            role: User role for disambiguation (sales/marketing/finance/engineering/data/executive)
        """
        try:
            params: dict = {"term": term}
            if role:
                params["role"] = role
            resp = await client.get("/fast/terms/resolve", params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def search_glossary(query: str) -> dict:
        """Search the business glossary for terms, definitions, and synonyms.

        Args:
            query: Search text (e.g. "revenue", "customer lifetime")
        """
        try:
            resp = await client.get("/glossary/search", params={"q": query})
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_graph_health() -> dict:
        """Get graph statistics: total entities, relationships, quality score,
        entity type distribution, relationship type distribution."""
        try:
            resp = await client.get("/graph/health/")
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def list_entities(
        entity_type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        """List entities in the graph, optionally filtered by type.

        Args:
            entity_type: Filter by entity type (e.g. "table", "column", "glossary_term")
            limit: Maximum results (default 20)
            offset: Pagination offset (default 0)
        """
        try:
            params: dict = {"limit": limit, "offset": offset}
            if entity_type:
                params["entity_type"] = entity_type
            resp = await client.get("/entities/", params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def run_cypher(query: str, params: str | None = None) -> dict:
        """Execute a read-only Cypher query against the knowledge graph.
        Use for complex queries: counting, filtering by property, aggregation,
        negation (WHERE NOT EXISTS), and pattern matching.

        Write operations are blocked. Max 1000 rows returned.

        Args:
            query: Cypher query string (e.g. "MATCH (n:Entity) WHERE n.entity_type = 'table' RETURN count(n) AS total")
            params: JSON string of query parameters (e.g. '{"name": "dim_customers"}')
        """
        import json as json_mod

        try:
            body: dict = {"query": query}
            if params:
                body["params"] = json_mod.loads(params)
            resp = await client.post("/query/cypher", json=body)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": e.response.text}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    return [
        search_entities,
        search_tables,
        find_similar_entities,
        get_entity_detail,
        get_entity_relationships,
        get_table_columns,
        discover_joins,
        find_path,
        get_upstream_lineage,
        get_downstream_lineage,
        resolve_term,
        search_glossary,
        get_graph_health,
        list_entities,
        run_cypher,
    ]
