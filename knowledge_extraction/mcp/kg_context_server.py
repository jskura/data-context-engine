"""
KG Context MCP Server.

Context assembly, glossary browsing, and semantic resolution for the
Knowledge Graph. Provides 6 tools for generating rich context packages,
resolving business terms, browsing glossaries, suggesting columns,
traversing the graph, and querying learned concept resolutions.
"""

import json

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-context")
api = GraphAPIClient()

VALID_GLOSSARY_ACTIONS = {
    "search",
    "list_glossaries",
    "list_categories",
    "list_terms",
    "get_term",
}


@mcp.tool()
async def generate_context(
    question: str,
    user_role: str | None = None,
    max_tables: int = 10,
    extraction_strategy: str | None = None,
    include_lineage: bool = True,
    include_examples: bool = True,
    components: str | None = None,
) -> dict:
    """Generate a rich context package for answering a natural language question about the data.

    Runs a 7-step pipeline: concept extraction → glossary resolution →
    semantic mapping → logical discovery → physical resolution → join
    optimization → context packaging. Returns table schemas, column details,
    join paths, sample queries, and business rules — everything an LLM needs
    to write accurate SQL.

    Args:
        question: The natural language question to generate context for
        user_role: Personalization role (sales/marketing/finance/engineering/data/executive)
        max_tables: Maximum tables to include in the context package (default: 10)
        extraction_strategy: Concept extraction strategy — "regex", "embedding", or "llm_hybrid"
        include_lineage: Include lineage information in context (default: True)
        include_examples: Include sample queries in context (default: True)
        components: JSON string for component selection to get a projected context section. Example: '{"tables": {"layer": "physical"}, "joins": {"physical_only": true}, "glossary": {"grounded": true}}'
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
    to different teams.

    Args:
        term: The business term to resolve (e.g., "revenue", "churn rate")
        user_role: Personalization role for disambiguation (sales/marketing/finance/engineering/data/executive)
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
async def browse_glossary(
    action: str,
    query: str | None = None,
    glossary_id: str | None = None,
    term_id: str | None = None,
    include_synonyms: bool = True,
) -> dict:
    """Browse the business glossary.

    Actions: 'search' (find terms), 'list_glossaries' (all glossaries),
    'list_categories' (categories in a glossary), 'list_terms' (terms in
    a glossary), 'get_term' (term details with synonyms).

    Args:
        action: One of "search", "list_glossaries", "list_categories", "list_terms", "get_term"
        query: Search text (required for action="search")
        glossary_id: Glossary identifier (required for "list_categories" and "list_terms")
        term_id: Term identifier (required for action="get_term")
        include_synonyms: Include synonyms in term details (default: True, used with "get_term")
    """
    if action not in VALID_GLOSSARY_ACTIONS:
        return {
            "error": f"Invalid action '{action}'. Must be one of: {', '.join(sorted(VALID_GLOSSARY_ACTIONS))}"
        }

    try:
        if action == "search":
            return await api.get("glossary/search", params={"q": query})
        elif action == "list_glossaries":
            return await api.get("ontology/glossaries")
        elif action == "list_categories":
            return await api.get(f"ontology/glossaries/{glossary_id}/categories")
        elif action == "list_terms":
            return await api.get(f"ontology/glossaries/{glossary_id}/terms")
        else:  # get_term
            return await api.get(
                f"ontology/terms/{term_id}",
                params={"include_synonyms": include_synonyms},
            )
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def suggest_columns(
    table_ids: str,
    keyword: str | None = None,
    limit: int = 20,
) -> dict:
    """Suggest relevant columns for specified tables, ranked by key status and usage frequency.

    Useful for SQL column selection after identifying target tables.

    Args:
        table_ids: Comma-separated table entity IDs
        keyword: Optional keyword to filter column suggestions
        limit: Maximum suggestions to return (default: 20)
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
async def traverse_graph(
    start_entities: list[str],
    strategies: str | None = None,
    max_depth: int = 4,
    min_confidence: float = 0.3,
) -> dict:
    """Deep 4-layer graph traversal from starting entities through Business→Semantic→Logical→Physical layers.

    Returns discovered entities organized by layer.

    Args:
        start_entities: List of entity IDs to start traversal from
        strategies: Comma-separated traversal strategies to apply
        max_depth: Maximum traversal depth (default: 4)
        min_confidence: Minimum relationship confidence threshold 0.0-1.0 (default: 0.3)
    """
    try:
        result = await api.post(
            "deep/traverse/full",
            json_data={
                "start_entity_ids": start_entities,
                "strategies": strategies.split(",") if strategies else None,
                "max_depth": max_depth,
                "min_confidence": min_confidence,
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
    specific data entities, with frequency and confidence.

    Args:
        concept: The concept or business term to look up resolutions for
        role: Filter resolutions by user role
        limit: Maximum resolutions to return (default: 10)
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
