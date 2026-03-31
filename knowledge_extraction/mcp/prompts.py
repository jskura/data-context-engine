"""
MCP prompt definitions for the Knowledge Graph Platform.

Provides 8 reusable prompts that guide AI agents through common
knowledge graph workflows. Each prompt returns a step-by-step
instruction string referencing available MCP tools.
"""

from mcp.server.fastmcp import FastMCP


def register_prompts(server: FastMCP) -> None:
    """Register all 6 MCP prompts on the given server."""

    @server.prompt()
    async def explore_data_landscape(user_role: str = "data") -> str:
        """Understand what data exists in the knowledge graph."""
        return (
            f"You are exploring the data landscape as a {user_role} user.\n\n"
            "Follow these steps:\n"
            "1. Call `get_graph_statistics(include_layer_breakdown=True)` to see entity/relationship counts\n"
            "2. For each layer with entities, call `list_entities_by_layer(layer)` to see what's available\n"
            "3. Summarize the data landscape: what data sources exist, how they're organized, key entity types\n"
            "4. Based on the user's role, suggest the most relevant starting points for exploration"
        )

    @server.prompt()
    async def investigate_data_asset(entity_id: str) -> str:
        """Deep-dive into a specific data entity."""
        return (
            f"Investigate the data asset: {entity_id}\n\n"
            "Follow these steps:\n"
            f"1. Call `get_entity_details('{entity_id}', include_relationships=True, include_tags=True)`\n"
            f"2. Call `trace_lineage('{entity_id}', direction='upstream')` to see data sources\n"
            f"3. Call `trace_lineage('{entity_id}', direction='downstream')` to see consumers\n"
            f"4. Call `find_similar_entities(entity_id='{entity_id}')` to find related entities\n"
            f"5. Call `query_tags(action='get', entity_id='{entity_id}')` for governance tags\n"
            "6. Provide a comprehensive profile: what it is, where data comes from, who uses it, governance status"
        )

    @server.prompt()
    async def prepare_query_context(question: str, user_role: str = "data") -> str:
        """Find tables, columns, and joins needed to answer a SQL question."""
        return (
            f'Prepare context to answer: "{question}"\n'
            f"User role: {user_role}\n\n"
            "Follow these steps:\n"
            f"1. Call `generate_context(question='{question}', user_role='{user_role}')` for full context assembly\n"
            "2. Review the context_package for relevant tables and columns\n"
            "3. If multiple tables, call `discover_joins(tables=[...table_ids...])` for optimal join paths\n"
            "4. Call `suggest_columns(table_ids='...')` for relevant columns\n"
            "5. Present: recommended tables, key columns, join strategy, sample queries, and any ambiguities to resolve"
        )

    @server.prompt()
    async def audit_data_governance() -> str:
        """Run a comprehensive governance audit of the knowledge graph."""
        return (
            "Run a comprehensive data governance audit.\n\n"
            "Follow these steps:\n"
            "1. Call `get_graph_health(include_trends=True, include_layer_health=True)` for overall health\n"
            "2. Call `run_pattern_inspection(pattern='find-pii-exposure')` to check PII governance\n"
            "3. Call `run_pattern_inspection(pattern='find-orphan-entities')` to find disconnected entities\n"
            "4. Call `run_pattern_inspection(pattern='find-stale-entities')` to find outdated data\n"
            "5. For each layer, call `check_layer_health(layer, action='health')`\n"
            "6. Produce an audit report: overall score, critical findings, recommendations"
        )

    @server.prompt()
    async def assess_change_impact(entity_id: str) -> str:
        """Assess the impact of changing a specific data entity."""
        return (
            f"Assess the impact of changes to: {entity_id}\n\n"
            "Follow these steps:\n"
            f"1. Call `get_entity_details('{entity_id}')` to understand the entity\n"
            f"2. Call `analyze_impact('{entity_id}', include_tags=True)` to find all affected downstream entities\n"
            f"3. Call `query_tags(action='get', entity_id='{entity_id}')` to check governance tags\n"
            "4. For high-impact downstream entities, check their tags too\n"
            "5. Produce a risk assessment: affected entities count, PII/sensitive data exposure, critical paths, recommendations"
        )

    @server.prompt()
    async def discover_business_terms(query: str = "") -> str:
        """Explore business terminology in the knowledge graph."""
        query_clause = f" matching: {query}" if query else ""
        return (
            f"Discover business terms{query_clause}\n\n"
            "Follow these steps:\n"
            f"1. Call `browse_glossary(action='search', query='{query}')` to find matching terms\n"
            "2. For top results, call `resolve_business_term(term)` to see definitions and physical mappings\n"
            "3. Call `browse_glossary(action='list_glossaries')` to see available glossary domains\n"
            "4. Present: found terms with definitions, SQL expressions, mapped tables/columns, and related terms"
        )

    @server.prompt()
    async def nl2sql_workflow(question: str, user_role: str = "data") -> str:
        """End-to-end NL2SQL workflow: resolve terms, generate context, suggest SQL approach."""
        return (
            f'NL2SQL workflow for: "{question}"\n'
            f"User role: {user_role}\n\n"
            "Follow these steps:\n"
            f"1. Call `generate_sql_context(question='{question}', user_role='{user_role}')` for full context assembly\n"
            "2. Review the context_package for relevant tables, columns, joins, and sample queries\n"
            f"3. For ambiguous terms, call `resolve_business_term(term, user_role='{user_role}')` to disambiguate\n"
            "4. Call `discover_joins(tables=[...relevant_table_ids...])` for optimal join paths\n"
            "5. Call `suggest_columns(table_ids='...')` for the most relevant columns\n"
            "6. Present: recommended tables, columns, join strategy, business rules, and SQL approach\n"
            f"7. Call `record_query(question='{question}', sql='...generated_sql...')` to feed the learning loop"
        )

    @server.prompt()
    async def relate_business_terms(term_a: str, term_b: str, user_role: str = "data") -> str:
        """Discover how two business terms relate semantically and physically."""
        return (
            f'Discover how "{term_a}" and "{term_b}" relate.\n'
            f"User role: {user_role}\n\n"
            "Follow these steps:\n"
            f"1. Call `relate_terms(term_a='{term_a}', term_b='{term_b}', user_role='{user_role}')` for full resolution\n"
            "2. Review the term resolutions — what physical tables does each term map to?\n"
            "3. Review the semantic path — how are the terms connected in the knowledge graph?\n"
            "4. Review the physical join path — what SQL JOIN connects the resolved tables?\n"
            "5. If the join path is indirect, call `discover_joins(tables=[...table_ids...])` for alternatives\n"
            "6. Present: term definitions, semantic relationship, recommended SQL JOIN with columns"
        )

    @server.prompt()
    async def auto_document_tables(entity_ids: str = "") -> str:
        """Auto-generate and publish metadata descriptions for undocumented tables."""
        ids_clause = f" for entities: {entity_ids}" if entity_ids else ""
        return (
            f"Auto-document tables{ids_clause}\n\n"
            "Follow these steps:\n"
            "1. Call `get_wizard_stats()` to see current documentation coverage\n"
            f"2. Call `generate_descriptions_batch(entity_ids=[{entity_ids}])` to start batch generation\n"
            "3. Poll `poll_wizard_job(job_id)` until the job completes\n"
            "4. Call `list_drafts(status='pending')` to review generated descriptions\n"
            "5. Review the drafts for quality — accept good ones, note issues\n"
            "6. Call `accept_all_drafts()` to accept all reviewed descriptions\n"
            "7. Call `publish_all_drafts(dry_run=True)` to preview publishing\n"
            "8. Call `publish_all_drafts()` to publish to BigQuery and/or Dataplex"
        )
