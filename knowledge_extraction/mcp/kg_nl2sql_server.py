"""
KG NL2SQL MCP Server.

Tools for natural language to SQL workflows: context generation,
table/term catalogs, batch lookups, SQL validation, intent
reconstruction, and query learning.
"""

import json

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-nl2sql")
api = GraphAPIClient()


@mcp.tool()
async def generate_sql_context(
    question: str,
    user_role: str | None = None,
    max_tables: int = 10,
    extraction_strategy: str | None = None,
    include_lineage: bool = True,
    include_examples: bool = True,
    components: str | None = None,
) -> dict:
    """Generate a full context package for answering a natural language question with SQL.

    Runs the 7-step pipeline: concept extraction → glossary resolution →
    semantic mapping → logical discovery → physical resolution → join
    optimization → context packaging. Returns table schemas, column details,
    join paths, sample queries, and business rules.

    Args:
        question: The natural language question to generate SQL context for
        user_role: Personalization role (sales/marketing/finance/engineering/data/executive)
        max_tables: Maximum tables to include (default: 10)
        extraction_strategy: Concept extraction strategy — "regex", "embedding", or "llm_hybrid"
        include_lineage: Include lineage information (default: True)
        include_examples: Include sample queries (default: True)
        components: JSON string for projected context. Example: '{"tables": {"layer": "physical"}, "joins": {"physical_only": true}}'
    """
    try:
        payload: dict = {
            "question": question,
            "user_role": user_role,
            "max_tables": max_tables,
            "extraction_strategy": extraction_strategy,
            "include_lineage": include_lineage,
            "include_examples": include_examples,
        }
        if components is not None:
            try:
                payload["components"] = json.loads(components)
            except (json.JSONDecodeError, TypeError):
                return {"error": f"Invalid JSON in components parameter: {components}"}
        result = await api.post("deep/context/generate", json_data=payload)
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def resolve_business_term(
    term: str,
    user_role: str | None = None,
) -> dict:
    """Resolve a business term to its definition, SQL expression, and physical data assets.

    Supports role-based disambiguation when a term means different things
    to different teams (e.g., "revenue" for Sales vs. Finance).

    Args:
        term: The business term to resolve (e.g., "revenue", "churn rate", "MRR")
        user_role: Personalization role for disambiguation
    """
    try:
        result = await api.get(
            "fast/terms/resolve",
            params={"term": term, "role": user_role},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def batch_table_context(
    table_name: str,
    include_joins: bool = True,
    include_columns: bool = True,
    limit_joins: int = 5,
    limit_columns: int = 20,
) -> dict:
    """Get table search + joins + columns in a single call.

    Combines table search, join discovery, and column suggestions in one
    round-trip. Ideal for interactive SQL assistance.

    Args:
        table_name: Table name to search for
        include_joins: Include join relationships (default: True)
        include_columns: Include column suggestions (default: True)
        limit_joins: Max join results (default: 5)
        limit_columns: Max column results (default: 20)
    """
    try:
        result = await api.post(
            "fast/batch",
            json_data={
                "table_name": table_name,
                "include_joins": include_joins,
                "include_columns": include_columns,
                "limit_joins": limit_joins,
                "limit_columns": limit_columns,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def list_all_tables() -> dict:
    """List all tables, views, and dbt models in the knowledge graph.

    Returns a complete catalog of data assets for offline reference.
    Useful for understanding what data is available before writing SQL.
    """
    try:
        result = await api.get("fast/tables/list")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def list_all_terms() -> dict:
    """List all business glossary terms with definitions and SQL expressions.

    Returns a complete term catalog for offline reference. Each term
    includes its definition and optional SQL expression mapping.
    """
    try:
        result = await api.get("fast/terms/list")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def discover_joins(
    table_id: str | None = None,
    tables: list[str] | None = None,
    limit: int = 10,
) -> dict:
    """Discover join relationships between tables.

    Either find all joins for a single table, or find optimal join paths
    connecting multiple tables for a query.

    Args:
        table_id: Find all joins for this single table
        tables: Find optimal join paths connecting these tables
        limit: Maximum results (default: 10)
    """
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
async def suggest_columns(
    table_ids: str,
    keyword: str | None = None,
    limit: int = 20,
) -> dict:
    """Suggest relevant columns for tables, ranked by key status and usage.

    Useful for SQL column selection after identifying target tables.

    Args:
        table_ids: Comma-separated table entity IDs
        keyword: Optional keyword to filter column suggestions
        limit: Maximum suggestions (default: 20)
    """
    try:
        result = await api.get(
            "fast/columns/suggest",
            params={"table_ids": table_ids, "keyword": keyword, "limit": limit},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def reconstruct_intent(
    sql: str,
    persist: bool = False,
) -> dict:
    """Reconstruct natural language intent from a SQL query.

    Uses three-layer pipeline: structural parse → graph enrichment → LLM.
    Useful for understanding audit log queries, reverse-engineering SQL,
    and building query documentation.

    Args:
        sql: The SQL query to analyze
        persist: Whether to persist the result as a QueryRecord (default: False)
    """
    try:
        result = await api.post(
            "learning/reconstruct",
            json_data={"sql": sql, "persist": persist},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def record_query(
    question: str,
    sql: str,
    request_id: str | None = None,
    user_role: str | None = None,
) -> dict:
    """Record a question→SQL pair for the learning loop.

    Creates a QueryRecord that feeds into adaptive concept resolution.
    Call this after a successful NL2SQL pipeline run.

    Args:
        question: The natural language question
        sql: The generated SQL query
        request_id: Optional pipeline request ID for linking feedback
        user_role: User role for role-specific learning
    """
    try:
        result = await api.post(
            "learning/query-records",
            json_data={
                "question": question,
                "sql": sql,
                "request_id": request_id,
                "user_role": user_role,
            },
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def get_concept_resolutions(
    concept: str,
    role: str | None = None,
    limit: int = 10,
) -> dict:
    """Query learned concept-to-entity resolutions.

    Shows how ambiguous business terms were historically resolved to
    specific data entities, with frequency and confidence. Useful for
    understanding how the system disambiguates terms.

    Args:
        concept: The concept or business term to look up
        role: Filter resolutions by user role
        limit: Maximum resolutions (default: 10)
    """
    try:
        result = await api.get(
            "learning/resolutions",
            params={"concept": concept, "role": role, "limit": limit},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


if __name__ == "__main__":
    mcp.run()
