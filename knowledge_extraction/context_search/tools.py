"""ADK tool functions for Context Search.

Tools are created via create_tools() factory which binds an httpx.AsyncClient.
The client is created per-runner invocation and closed after the run.
"""

import asyncio
import logging
from typing import List

import httpx

logger = logging.getLogger(__name__)


def create_tools(client: httpx.AsyncClient) -> List:
    """Create tool functions bound to a specific httpx client.

    Each tool closes over `client` so ADK can call them as plain async functions.
    """

    async def search_tables(query: str, limit: int = 10) -> dict:
        """Search for database tables by keyword. Returns matching tables
        with names, descriptions, key columns, and confidence scores.

        Args:
            query: Search keyword (e.g. "customers", "revenue", "orders")
            limit: Maximum results (default 10)
        """
        try:
            resp = await client.get(
                "/fast/tables/search", params={"q": query, "limit": limit}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def search_entities(
        query: str,
        entity_types: str | None = None,
        limit: int = 10,
    ) -> dict:
        """Search across all entity types (tables, columns, glossary terms, metrics).
        Broader than search_tables — covers the whole knowledge graph.

        Args:
            query: Search keyword
            entity_types: Comma-separated types to filter (e.g. "glossary_term,metric")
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
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def find_similar_entities(
        text: str,
        entity_types: str | None = None,
        limit: int = 10,
    ) -> dict:
        """Find entities semantically similar to the given text using vector
        embeddings. Use when keyword search misses results — embeddings catch
        synonyms (e.g. "income" finds "revenue").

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
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def resolve_business_term(term: str, role: str | None = None) -> dict:
        """Resolve a business term to its glossary definition, SQL expression,
        and mapped physical tables. Supports role-based disambiguation.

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
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_table_columns(table_id: str, keyword: str | None = None) -> dict:
        """Get columns for a specific table, including data types and descriptions.
        Use after finding relevant tables to understand their full schema.

        Args:
            table_id: Table entity ID or name
            keyword: Optional keyword to filter columns
        """
        try:
            params: dict = {"context": table_id, "limit": 50}
            if keyword:
                params["filter_keyword"] = keyword
            resp = await client.get("/fast/columns/suggest", params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def discover_joins(table_id: str, limit: int = 10) -> dict:
        """Discover tables that can be joined with the specified table.
        Finds foreign key relationships and historical query patterns.

        Args:
            table_id: Table entity ID to find joins for
            limit: Maximum joins to return (default 10)
        """
        try:
            resp = await client.get(
                f"/fast/tables/{table_id}/joins", params={"limit": limit}
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def find_graph_path(
        source_id: str, target_id: str, max_hops: int = 4
    ) -> dict:
        """Find the shortest path between two entities in the knowledge graph.
        Use to discover indirect relationships between entities.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            max_hops: Maximum path length (default 4)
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
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def browse_glossary(query: str) -> dict:
        """Search the business glossary for terms, definitions, and synonyms.

        Args:
            query: Search text (e.g. "revenue", "customer lifetime")
        """
        try:
            resp = await client.get("/glossary/search", params={"q": query})
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_example_queries(table_ids: str, limit: int = 5) -> dict:
        """Get example SQL queries that use the specified tables.
        Useful for showing the user how these tables are typically queried.

        Args:
            table_ids: Comma-separated table entity IDs
            limit: Maximum examples (default 5)
        """
        try:
            resp = await client.get(
                "/deep/examples",
                params={"table_ids": table_ids, "limit": limit},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def get_sql_guidance(table_ids: str) -> dict:
        """Get SQL guidance for the specified tables: metric expressions,
        common WHERE patterns, recommended aggregations.

        Args:
            table_ids: Comma-separated table entity IDs
        """
        try:
            resp = await client.get(
                "/deep/sql-guidance",
                params={"table_ids": table_ids},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            return {"error": f"API returned {e.response.status_code}", "detail": str(e)}
        except httpx.ConnectError:
            return {"error": "Graph API unreachable"}

    async def enrich_tables(table_ids: str) -> dict:
        """Batch-enrich multiple tables at once: fetches columns, joins,
        example queries, and SQL guidance for ALL specified tables in parallel.
        Much faster than calling get_table_columns/discover_joins/get_example_queries/
        get_sql_guidance individually. Use this in Turn 2 after identifying candidate tables.

        Args:
            table_ids: Comma-separated table entity IDs (e.g. "dim_customers,fct_revenue")
        """
        ids = [t.strip() for t in table_ids.split(",") if t.strip()]
        if not ids:
            return {"error": "No table IDs provided"}

        async def _get_columns(tid: str) -> dict:
            try:
                resp = await client.get(
                    "/fast/columns/suggest", params={"context": tid, "limit": 50}
                )
                resp.raise_for_status()
                return {"table_id": tid, "columns": resp.json()}
            except Exception as e:
                return {"table_id": tid, "columns": [], "error": str(e)}

        async def _get_joins(tid: str) -> dict:
            try:
                resp = await client.get(
                    f"/fast/tables/{tid}/joins", params={"limit": 10}
                )
                resp.raise_for_status()
                return {"table_id": tid, "joins": resp.json()}
            except Exception as e:
                return {"table_id": tid, "joins": [], "error": str(e)}

        async def _get_examples() -> dict:
            try:
                resp = await client.get(
                    "/deep/examples",
                    params={"table_ids": ",".join(ids), "limit": 5},
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                return {"examples": [], "error": str(e)}

        async def _get_guidance() -> dict:
            try:
                resp = await client.get(
                    "/deep/sql-guidance",
                    params={"table_ids": ",".join(ids)},
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                return {"guidance": {}, "error": str(e)}

        # Run ALL requests in parallel: columns + joins per table + shared examples + guidance
        tasks = []
        for tid in ids:
            tasks.append(_get_columns(tid))
            tasks.append(_get_joins(tid))
        tasks.append(_get_examples())
        tasks.append(_get_guidance())

        results = await asyncio.gather(*tasks)

        # Unpack: first len(ids)*2 are columns/joins pairs, last 2 are examples/guidance
        tables = {}
        for i, tid in enumerate(ids):
            tables[tid] = {
                "columns": results[i * 2]["columns"],
                "joins": results[i * 2 + 1]["joins"],
            }
            # Include per-table errors if any
            for key in ("columns", "joins"):
                idx = i * 2 if key == "columns" else i * 2 + 1
                if "error" in results[idx]:
                    tables[tid][f"{key}_error"] = results[idx]["error"]

        return {
            "tables": tables,
            "example_queries": results[-2],
            "sql_guidance": results[-1],
        }

    return [
        search_tables,
        search_entities,
        find_similar_entities,
        resolve_business_term,
        get_table_columns,
        discover_joins,
        find_graph_path,
        browse_glossary,
        get_example_queries,
        get_sql_guidance,
        enrich_tables,
    ]
