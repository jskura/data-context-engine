"""
KG Metadata MCP Server.

Tools for metadata management: auto-generate descriptions via the
Wizard, manage ontology glossaries/categories/terms, and export
glossaries in multiple formats.
"""

from mcp.server.fastmcp import FastMCP

from .base import GraphAPIClient, GraphAPIError, format_error

mcp = FastMCP("kg-metadata")
api = GraphAPIClient()


# ─── Wizard: Description Generation ─────────────────────────────────


@mcp.tool()
async def generate_description(
    entity_id: str,
    instructions: str | None = None,
    model: str | None = None,
) -> dict:
    """Start an async job to auto-generate descriptions for a table and its columns.

    Uses graph context (lineage, glossary, usage patterns) to produce
    high-quality metadata descriptions. Returns a job_id to poll.

    Args:
        entity_id: The table/view/dbt_model entity ID to generate descriptions for
        instructions: Optional extra instructions for the LLM (e.g., "focus on business meaning")
        model: Optional LLM model override
    """
    try:
        payload: dict = {"entity_id": entity_id}
        if instructions:
            payload["instructions"] = instructions
        if model:
            payload["model"] = model
        result = await api.post("wizard/generate", json_data=payload)
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def generate_descriptions_batch(
    entity_ids: list[str],
    instructions: str | None = None,
) -> dict:
    """Start batch description generation for multiple tables.

    Generates descriptions for all specified tables in a single job.
    Returns a job_id to poll for progress.

    Args:
        entity_ids: List of table/view/dbt_model entity IDs
        instructions: Optional extra instructions for the LLM
    """
    try:
        payload: dict = {"entity_ids": entity_ids}
        if instructions:
            payload["instructions"] = instructions
        result = await api.post("wizard/generate/batch", json_data=payload)
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def poll_wizard_job(
    job_id: str,
) -> dict:
    """Poll a wizard generation job for status and results.

    Returns job status (pending/running/completed/failed), progress
    percentage, and generated drafts when complete.

    Args:
        job_id: The job ID returned by generate_description or generate_descriptions_batch
    """
    try:
        result = await api.get(f"wizard/jobs/{job_id}")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def list_drafts(
    status: str | None = None,
    entity_type: str | None = None,
    limit: int = 50,
) -> dict:
    """List generated description drafts with optional filtering.

    Args:
        status: Filter by draft status — "pending", "accepted", "edited", "rejected", "published"
        entity_type: Filter by entity type — "table", "column", "view", "dbt_model"
        limit: Maximum drafts to return (default: 50)
    """
    try:
        result = await api.get(
            "wizard/drafts",
            params={"status": status, "entity_type": entity_type, "limit": limit},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def accept_all_drafts() -> dict:
    """Accept all pending description drafts in one call.

    Moves all drafts with status 'pending' to 'accepted', making them
    ready for publishing to BigQuery/Dataplex.
    """
    try:
        result = await api.post("wizard/drafts/accept-all")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def publish_all_drafts(
    targets: str = "both",
    dry_run: bool = False,
) -> dict:
    """Publish all accepted/edited drafts to BigQuery and/or Dataplex.

    Args:
        targets: Publish targets — "bigquery", "dataplex", or "both" (default: "both")
        dry_run: If True, simulate publishing without making changes (default: False)
    """
    try:
        result = await api.post(
            "wizard/publish-all",
            params={"targets": targets, "dry_run": dry_run},
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def get_wizard_stats() -> dict:
    """Get documentation coverage and generation statistics.

    Returns counts of documented vs undocumented tables, draft status
    breakdown, and generation history.
    """
    try:
        result = await api.get("wizard/stats")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


# ─── Ontology: Glossary Management ──────────────────────────────────


@mcp.tool()
async def manage_glossary(
    action: str,
    glossary_id: str | None = None,
    display_name: str | None = None,
    description: str | None = None,
) -> dict:
    """Create, list, get, or delete ontology glossaries.

    Actions: 'create' (new glossary), 'list' (all glossaries),
    'get' (single glossary), 'delete' (remove glossary).

    Args:
        action: One of "create", "list", "get", "delete"
        glossary_id: Glossary ID (required for "get" and "delete"; optional for "create" — auto-generated if omitted)
        display_name: Display name (required for "create")
        description: Description (optional, used with "create")
    """
    try:
        if action == "list":
            return await api.get("ontology/glossaries")
        elif action == "get":
            if not glossary_id:
                return {"error": "glossary_id is required for action='get'"}
            return await api.get(f"ontology/glossaries/{glossary_id}")
        elif action == "create":
            if not display_name:
                return {"error": "display_name is required for action='create'"}
            payload: dict = {"display_name": display_name}
            if glossary_id:
                payload["id"] = glossary_id
            if description:
                payload["description"] = description
            return await api.post("ontology/glossaries", json_data=payload)
        elif action == "delete":
            if not glossary_id:
                return {"error": "glossary_id is required for action='delete'"}
            await api.get(f"ontology/glossaries/{glossary_id}")  # verify exists
            # DELETE not supported via GraphAPIClient.get/post — use direct call
            import httpx
            async with httpx.AsyncClient(base_url=api.base_url, timeout=api.timeout) as client:
                response = await client.delete(f"/api/v1/ontology/glossaries/{glossary_id}")
                if response.status_code == 204:
                    return {"status": "deleted", "glossary_id": glossary_id}
                return {"error": f"Delete failed with status {response.status_code}"}
        else:
            return {"error": f"Invalid action '{action}'. Must be one of: create, list, get, delete"}
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def manage_term(
    action: str,
    glossary_id: str | None = None,
    term_id: str | None = None,
    display_name: str | None = None,
    description: str | None = None,
    abbreviation: str | None = None,
    category_id: str | None = None,
) -> dict:
    """Create, list, get, or delete glossary terms.

    Actions: 'create' (new term in glossary), 'list' (terms in glossary),
    'get' (single term), 'delete' (remove term).

    Args:
        action: One of "create", "list", "get", "delete"
        glossary_id: Glossary ID (required for "create" and "list")
        term_id: Term ID (required for "get" and "delete"; optional for "create")
        display_name: Display name (required for "create")
        description: Term description/definition (optional, used with "create")
        abbreviation: Common abbreviation (optional, used with "create")
        category_id: Category to place the term in (optional, used with "create")
    """
    try:
        if action == "list":
            if not glossary_id:
                return {"error": "glossary_id is required for action='list'"}
            return await api.get(f"ontology/glossaries/{glossary_id}/terms")
        elif action == "get":
            if not term_id:
                return {"error": "term_id is required for action='get'"}
            return await api.get(f"ontology/terms/{term_id}")
        elif action == "create":
            if not glossary_id:
                return {"error": "glossary_id is required for action='create'"}
            if not display_name:
                return {"error": "display_name is required for action='create'"}
            payload: dict = {"display_name": display_name}
            if term_id:
                payload["id"] = term_id
            if description:
                payload["description"] = description
            if abbreviation:
                payload["abbreviation"] = abbreviation
            if category_id:
                payload["category_id"] = category_id
            return await api.post(
                f"ontology/glossaries/{glossary_id}/terms",
                json_data=payload,
            )
        elif action == "delete":
            if not term_id:
                return {"error": "term_id is required for action='delete'"}
            import httpx
            async with httpx.AsyncClient(base_url=api.base_url, timeout=api.timeout) as client:
                response = await client.delete(f"/api/v1/ontology/terms/{term_id}")
                if response.status_code == 204:
                    return {"status": "deleted", "term_id": term_id}
                return {"error": f"Delete failed with status {response.status_code}"}
        else:
            return {"error": f"Invalid action '{action}'. Must be one of: create, list, get, delete"}
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def export_glossary(
    glossary_id: str,
    format: str = "yaml",
    options: str | None = None,
) -> dict:
    """Export a glossary in the specified format.

    Supported formats: 'yaml' (YAML file), 'skos' (RDF/SKOS),
    'dataplex' (Google Dataplex Catalog).

    Args:
        glossary_id: ID of the glossary to export
        format: Export format — "yaml", "skos", or "dataplex" (default: "yaml")
        options: Optional JSON string of format-specific options
    """
    try:
        import json as _json
        payload: dict = {"format": format}
        if options:
            try:
                payload["options"] = _json.loads(options)
            except (_json.JSONDecodeError, TypeError):
                return {"error": f"Invalid JSON in options: {options}"}
        result = await api.post(
            f"ontology/glossaries/{glossary_id}/export",
            json_data=payload,
        )
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


@mcp.tool()
async def list_exporters() -> dict:
    """List available glossary export formats and their capabilities."""
    try:
        result = await api.get("ontology/exporters")
        return result
    except GraphAPIError as e:
        return {"error": format_error(e)}


if __name__ == "__main__":
    mcp.run()
