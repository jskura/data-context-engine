"""
Fast API Router for SQL Assistant.

Optimized for interactive use with <200ms response target.
Provides quick lookups for table search, join discovery, term resolution,
and column suggestions.
"""

import asyncio
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...traversal import (
    HybridEntryPointSearch,
    EntryPointConfig,
    HybridSearchRequest,
    SearchMode,
)
from ...pathfinder import PathDiscoveryEngine, PathfinderConfig
from ...personalization import RoleScorer, RoleType, UserPreferenceStore


router = APIRouter(
    prefix="/fast",
    tags=["fast"],
    responses={
        404: {"description": "Entity not found"},
        400: {"description": "Invalid request parameters"},
        500: {"description": "Internal server error"},
    },
)


# =============================================================================
# Response Models
# =============================================================================

class TableSearchResult(BaseModel):
    """Single table search result."""

    entity_id: str
    name: str
    description: Optional[str] = None
    confidence: float
    match_type: str
    schema_name: Optional[str] = None
    dataset_name: Optional[str] = None

    model_config = {"extra": "allow"}


class TableSearchResponse(BaseModel):
    """Response for table search."""

    query: str
    results: List[TableSearchResult]
    total_found: int
    took_ms: int

    model_config = {"extra": "allow"}


class JoinSuggestion(BaseModel):
    """A suggested join between tables."""

    from_table: str
    to_table: str
    join_type: str = "INNER"
    join_condition: str
    confidence: float
    source: str  # "foreign_key", "similarity", "usage_pattern"

    model_config = {"extra": "allow"}


class JoinDiscoveryResponse(BaseModel):
    """Response for join discovery."""

    table_id: str
    joins: List[JoinSuggestion]
    total_found: int
    took_ms: int

    model_config = {"extra": "allow"}


class TermResolution(BaseModel):
    """Resolution of a business term."""

    term: str
    resolved_entity_id: str
    resolved_name: str
    entity_type: str
    confidence: float
    sql_expression: Optional[str] = None
    definition: Optional[str] = None
    alternatives: List[Dict[str, Any]] = []
    needs_disambiguation: bool = False

    model_config = {"extra": "allow"}


class TermResolveResponse(BaseModel):
    """Response for term resolution."""

    term: str
    resolution: Optional[TermResolution] = None
    took_ms: int

    model_config = {"extra": "allow"}


class ColumnSuggestion(BaseModel):
    """A suggested column."""

    canonical_id: str
    name: str
    table_name: str
    data_type: str
    description: Optional[str] = None
    relevance_score: float
    sample_values: List[str] = []

    model_config = {"extra": "allow"}


class ColumnSuggestResponse(BaseModel):
    """Response for column suggestions."""

    context_tables: List[str]
    suggestions: List[ColumnSuggestion]
    total_found: int
    took_ms: int

    model_config = {"extra": "allow"}


# =============================================================================
# Dependencies
# =============================================================================

def get_hybrid_search(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> HybridEntryPointSearch:
    """Get hybrid search instance configured for fast mode."""
    config = EntryPointConfig(
        max_results_per_source=10,  # Limit for speed
        max_merged_results=5,
    )
    return HybridEntryPointSearch(storage, config)


def get_path_engine(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> PathDiscoveryEngine:
    """Get path discovery engine."""
    config = PathfinderConfig()
    return PathDiscoveryEngine(storage, config)


# =============================================================================
# Endpoints
# =============================================================================

@router.get(
    "/tables/search",
    response_model=TableSearchResponse,
    summary="Quick table search",
    description="""
    Fast table search optimized for SQL Assistant autocomplete.
    Target response time: <100ms.

    **Search Strategy:**
    - Exact name match (highest confidence)
    - Prefix match (e.g., "cust" matches "customers")
    - Contains match (e.g., "order" matches "sales_orders")
    - Fuzzy match (for typos)

    **Example:**
    ```
    GET /api/v1/fast/tables/search?q=customers
    ```
    """,
)
async def search_tables(
    q: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Search query",
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=20,
        description="Maximum results",
    ),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> TableSearchResponse:
    """Search for tables by name."""
    start_time = time.time()

    # Direct Neo4j query for speed
    # Search physical tables/views directly
    query = """
    MATCH (t:Entity)
    WHERE t.type IN ['table', 'view']
    AND (
        toLower(t.name) = toLower($search)
        OR toLower(t.name) STARTS WITH toLower($search)
        OR toLower(t.name) CONTAINS toLower($search)
    )
    RETURN t.id as id,
           t.name as name,
           t.description as description,
           t.schema as schema,
           t.dataset as dataset,
           CASE
             WHEN toLower(t.name) = toLower($search) THEN 1.0
             WHEN toLower(t.name) STARTS WITH toLower($search) THEN 0.9
             ELSE 0.7
           END as confidence,
           CASE
             WHEN toLower(t.name) = toLower($search) THEN 'exact'
             WHEN toLower(t.name) STARTS WITH toLower($search) THEN 'prefix'
             ELSE 'contains'
           END as match_type
    ORDER BY confidence DESC, t.name
    LIMIT $limit
    """

    results = storage.query(query, {"search": q, "limit": limit})

    # Also search dbt_model/dataform_table and resolve to physical tables via SAME_AS
    logical_query = """
    MATCH (m:Entity)
    WHERE m.type IN ['dbt_model', 'dataform_table']
    AND (
        toLower(m.name) = toLower($search)
        OR toLower(m.name) STARTS WITH toLower($search)
        OR toLower(m.name) CONTAINS toLower($search)
    )
    WITH m,
         CASE
           WHEN toLower(m.name) = toLower($search) THEN 1.0
           WHEN toLower(m.name) STARTS WITH toLower($search) THEN 0.9
           ELSE 0.7
         END as confidence,
         CASE
           WHEN toLower(m.name) = toLower($search) THEN 'exact'
           WHEN toLower(m.name) STARTS WITH toLower($search) THEN 'prefix'
           ELSE 'contains'
         END as match_type
    OPTIONAL MATCH (m)-[:`RelationshipType.SAME_AS`]-(phys:Entity)
    WHERE phys.type IN ['table', 'view']
    RETURN COALESCE(phys.id, m.id) as id,
           COALESCE(phys.name, m.name) as name,
           COALESCE(m.description, phys.description) as description,
           COALESCE(phys.schema, m.schema) as schema,
           COALESCE(phys.dataset, m.dataset) as dataset,
           confidence,
           match_type,
           m.name as matched_model,
           phys.id IS NOT NULL as resolved_to_physical
    ORDER BY confidence DESC, m.name
    LIMIT $limit
    """

    logical_results = storage.query(logical_query, {"search": q, "limit": limit})

    # Merge: add logical matches that resolved to physical tables not already found
    seen_ids = {r.get("id") for r in results}
    for lr in logical_results:
        if lr.get("id") not in seen_ids:
            results.append(lr)
            seen_ids.add(lr.get("id"))

    took_ms = int((time.time() - start_time) * 1000)

    return TableSearchResponse(
        query=q,
        results=[
            TableSearchResult(
                entity_id=r.get("id", ""),
                name=r.get("name", ""),
                description=r.get("description"),
                confidence=r.get("confidence", 0.7),
                match_type=r.get("match_type", "contains"),
                schema_name=r.get("schema"),
                dataset_name=r.get("dataset"),
            )
            for r in results
        ],
        total_found=len(results),
        took_ms=took_ms,
    )


@router.get(
    "/tables/{table_id}/joins",
    response_model=JoinDiscoveryResponse,
    summary="Discover joinable tables",
    description="""
    Find tables that can be joined with the specified table.
    Target response time: <150ms.

    **Join Sources:**
    - Foreign key relationships (highest confidence)
    - Column name similarity
    - Historical usage patterns

    **Example:**
    ```
    GET /api/v1/fast/tables/bigquery:project.dataset.orders/joins
    ```
    """,
)
async def discover_joins(
    table_id: str,
    limit: int = Query(
        default=10,
        ge=1,
        le=20,
        description="Maximum joins to return",
    ),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> JoinDiscoveryResponse:
    """Discover tables joinable with the specified table."""
    start_time = time.time()

    decoded_id = unquote(table_id)

    # Resolve table name (callers may pass name, entity_id, or a dbt_model id)
    # First try direct match on physical tables, then resolve via SAME_AS
    table_name_query = """
    MATCH (t:Entity)
    WHERE (t.name = $table_id OR t.entity_id = $table_id OR t.id = $table_id)
      AND t.entity_type IN ['table', 'view']
    RETURN t.name as name
    LIMIT 1
    """
    table_result = storage.query(table_name_query, {"table_id": decoded_id})

    if not table_result:
        # Try resolving via SAME_AS (e.g. dbt_model → physical table)
        same_as_query = """
        MATCH (m:Entity)
        WHERE (m.name = $table_id OR m.entity_id = $table_id OR m.id = $table_id)
        MATCH (m)-[:`RelationshipType.SAME_AS`]-(phys:Entity)
        WHERE phys.entity_type IN ['table', 'view']
        RETURN phys.name as name
        LIMIT 1
        """
        table_result = storage.query(same_as_query, {"table_id": decoded_id})

    table_name = table_result[0].get("name", decoded_id) if table_result else decoded_id

    # 1. JOINED_ON: column-to-column join edges (highest confidence)
    joined_on_query = """
    MATCH (t1:Entity {name: $table_name, entity_type: 'table'})
          -[:`RelationshipType.HAS_COLUMN`]->(c1:Entity {entity_type: 'column'})
          -[j:JOINED_ON]->(c2:Entity {entity_type: 'column'})
          <-[:`RelationshipType.HAS_COLUMN`]-(t2:Entity {entity_type: 'table'})
    WHERE t2.name <> $table_name
    RETURN t2.name as target_name,
           c1.name as from_column,
           c2.name as to_column,
           j.frequency as frequency,
           1.0 as confidence,
           'joined_on' as source
    UNION
    MATCH (t1:Entity {name: $table_name, entity_type: 'table'})
          -[:`RelationshipType.HAS_COLUMN`]->(c1:Entity {entity_type: 'column'})
          <-[j:JOINED_ON]-(c2:Entity {entity_type: 'column'})
          <-[:`RelationshipType.HAS_COLUMN`]-(t2:Entity {entity_type: 'table'})
    WHERE t2.name <> $table_name
    RETURN t2.name as target_name,
           c2.name as from_column,
           c1.name as to_column,
           j.frequency as frequency,
           1.0 as confidence,
           'joined_on' as source
    """
    joined_results = storage.query(joined_on_query, {"table_name": table_name})

    # 2. QUERIED_TOGETHER: co-occurrence from usage patterns
    queried_together_query = """
    MATCH (t1:Entity {name: $table_name, entity_type: 'table'})
          -[q:QUERIED_TOGETHER]-(t2:Entity {entity_type: 'table'})
    WHERE t2.name <> $table_name
    RETURN DISTINCT t2.name as target_name,
           q.frequency as frequency,
           0.7 as confidence,
           'usage_pattern' as source
    """
    usage_results = storage.query(queried_together_query, {"table_name": table_name})

    # 3. Shared column names: tables sharing identically-named columns (FK candidates)
    shared_col_query = """
    MATCH (t1:Entity {name: $table_name, entity_type: 'table'})
          -[:`RelationshipType.HAS_COLUMN`]->(c1:Entity {entity_type: 'column'})
    WHERE c1.name ENDS WITH '_id' OR c1.name ENDS WITH '_key'
    WITH t1, c1
    MATCH (t2:Entity {entity_type: 'table'})
          -[:`RelationshipType.HAS_COLUMN`]->(c2:Entity {entity_type: 'column'})
    WHERE t2.name <> $table_name
      AND c2.name = c1.name
    RETURN DISTINCT t2.name as target_name,
           c1.name as from_column,
           c2.name as to_column,
           0.6 as confidence,
           'column_name_match' as source
    """
    shared_results = storage.query(shared_col_query, {"table_name": table_name})

    # Deduplicate: prefer joined_on > usage_pattern > column_name_match
    seen_targets: dict[str, JoinSuggestion] = {}

    for r in joined_results:
        target = r.get("target_name", "")
        join_condition = f"{table_name}.{r.get('from_column')} = {target}.{r.get('to_column')}"
        if target not in seen_targets:
            seen_targets[target] = JoinSuggestion(
                from_table=table_name,
                to_table=target,
                join_type="INNER",
                join_condition=join_condition,
                confidence=r.get("confidence", 1.0),
                source="joined_on",
            )

    for r in shared_results:
        target = r.get("target_name", "")
        join_condition = f"{table_name}.{r.get('from_column')} = {target}.{r.get('to_column')}"
        if target not in seen_targets:
            seen_targets[target] = JoinSuggestion(
                from_table=table_name,
                to_table=target,
                join_type="INNER",
                join_condition=join_condition,
                confidence=r.get("confidence", 0.6),
                source="column_name_match",
            )

    for r in usage_results:
        target = r.get("target_name", "")
        if target not in seen_targets:
            seen_targets[target] = JoinSuggestion(
                from_table=table_name,
                to_table=target,
                join_type="INNER",
                join_condition=f"(co-queried, check columns for join key)",
                confidence=r.get("confidence", 0.7),
                source="usage_pattern",
            )

    joins = sorted(seen_targets.values(), key=lambda j: j.confidence, reverse=True)[:limit]
    took_ms = int((time.time() - start_time) * 1000)

    return JoinDiscoveryResponse(
        table_id=decoded_id,
        joins=joins,
        total_found=len(joins),
        took_ms=took_ms,
    )


@router.get(
    "/terms/resolve",
    response_model=TermResolveResponse,
    summary="Resolve business term",
    description="""
    Resolve a business term to its definition and SQL expression.
    Target response time: <100ms.

    **Resolution Priority:**
    1. Exact glossary match
    2. Synonym match
    3. Role-specific default (if role provided)

    **Example:**
    ```
    GET /api/v1/fast/terms/resolve?term=revenue&role=sales
    ```
    """,
)
async def resolve_term(
    term: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Business term to resolve",
    ),
    role: Optional[str] = Query(
        default=None,
        description="User role for personalized resolution",
    ),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> TermResolveResponse:
    """Resolve a business term to its definition."""
    start_time = time.time()

    # Query glossary
    query = """
    MATCH (g:GlossaryTerm)
    WHERE toLower(g.name) = toLower($term)
       OR EXISTS((g)-[:HAS_SYNONYM]->(:Synonym {name: $term}))
    OPTIONAL MATCH (g)-[:BELONGS_TO]->(cat:GlossaryCategory)
    RETURN g.canonical_id as id,
           g.name as name,
           g.definition as definition,
           g.sql_expression as sql_expression,
           g.domain as domain,
           cat.name as category,
           CASE
             WHEN toLower(g.name) = toLower($term) THEN 1.0
             ELSE 0.9
           END as confidence
    ORDER BY confidence DESC
    LIMIT 5
    """

    results = storage.query(query, {"term": term})

    took_ms = int((time.time() - start_time) * 1000)

    if not results:
        return TermResolveResponse(
            term=term,
            resolution=None,
            took_ms=took_ms,
        )

    # Check if disambiguation needed
    needs_disambiguation = len(results) > 1 and results[0].get("confidence", 0) < 0.95

    # Get top result
    top = results[0]

    # Apply role preference if available
    if role and len(results) > 1:
        role_domain_map = {
            "sales": ["sales", "revenue", "customers"],
            "finance": ["finance", "accounting", "revenue"],
            "marketing": ["marketing", "campaigns", "leads"],
        }
        preferred_domains = role_domain_map.get(role.lower(), [])

        for r in results:
            domain = (r.get("domain") or r.get("category") or "").lower()
            if domain in preferred_domains:
                top = r
                needs_disambiguation = False
                break

    # Build alternatives
    alternatives = [
        {
            "entity_id": r.get("id"),
            "name": r.get("name"),
            "confidence": r.get("confidence"),
            "domain": r.get("domain") or r.get("category"),
        }
        for r in results[1:4]
    ]

    resolution = TermResolution(
        term=term,
        resolved_entity_id=top.get("id", ""),
        resolved_name=top.get("name", ""),
        entity_type="glossary_term",
        confidence=top.get("confidence", 0.8),
        sql_expression=top.get("sql_expression"),
        definition=top.get("definition"),
        alternatives=alternatives,
        needs_disambiguation=needs_disambiguation,
    )

    return TermResolveResponse(
        term=term,
        resolution=resolution,
        took_ms=took_ms,
    )


@router.get(
    "/columns/suggest",
    response_model=ColumnSuggestResponse,
    summary="Suggest relevant columns",
    description="""
    Suggest columns relevant to the given table context.
    Target response time: <100ms.

    **Use Cases:**
    - Autocomplete in SQL editor
    - Suggest columns after FROM clause
    - Recommend SELECT columns based on context

    **Example:**
    ```
    GET /api/v1/fast/columns/suggest?context=table:customers,table:orders
    ```
    """,
)
async def suggest_columns(
    context: str = Query(
        ...,
        description="Comma-separated table IDs for context",
    ),
    filter_keyword: Optional[str] = Query(
        default=None,
        description="Optional keyword to filter columns",
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
        description="Maximum columns to suggest",
    ),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ColumnSuggestResponse:
    """Suggest columns based on table context."""
    start_time = time.time()

    table_ids = [t.strip() for t in context.split(",")]

    # Resolve any logical entities (dbt_model, dataform_table) to physical tables via SAME_AS
    resolve_query = """
    UNWIND $table_ids AS tid
    OPTIONAL MATCH (m:Entity)
    WHERE (m.id = tid OR m.canonical_id = tid OR m.name = tid)
      AND m.type IN ['dbt_model', 'dataform_table']
    OPTIONAL MATCH (m)-[:`RelationshipType.SAME_AS`]-(phys:Entity)
    WHERE phys.type IN ['table', 'view']
    WITH tid, COALESCE(phys.name, phys.id, tid) AS resolved
    WHERE resolved <> tid
    RETURN tid AS original, resolved
    """
    resolved = storage.query(resolve_query, {"table_ids": table_ids})
    resolved_map = {r["original"]: r["resolved"] for r in resolved if r.get("resolved")}
    effective_ids = [resolved_map.get(tid, tid) for tid in table_ids]

    # Build filter clause
    filter_clause = ""
    if filter_keyword:
        filter_clause = "AND toLower(c.name) CONTAINS toLower($filter)"

    query = f"""
    MATCH (t:Entity)-[]->(c:Entity)
    WHERE (t.id IN $table_ids OR t.canonical_id IN $table_ids OR t.name IN $table_ids)
      AND c.type = 'column'
      {filter_clause}
    RETURN c.id as id,
           c.name as name,
           t.name as table_name,
           c.data_type as data_type,
           c.description as description,
           c.sample_values as sample_values,
           CASE
             WHEN c.is_primary_key THEN 1.0
             WHEN c.is_foreign_key THEN 0.9
             ELSE 0.7
           END as relevance
    ORDER BY relevance DESC, c.name
    LIMIT $limit
    """

    params = {"table_ids": effective_ids, "limit": limit}
    if filter_keyword:
        params["filter"] = filter_keyword

    results = storage.query(query, params)

    took_ms = int((time.time() - start_time) * 1000)

    return ColumnSuggestResponse(
        context_tables=table_ids,
        suggestions=[
            ColumnSuggestion(
                canonical_id=r.get("id", ""),
                name=r.get("name", ""),
                table_name=r.get("table_name", ""),
                data_type=r.get("data_type") or "STRING",
                description=r.get("description"),
                relevance_score=r.get("relevance", 0.7),
                sample_values=(r.get("sample_values") or [])[:5],
            )
            for r in results
        ],
        total_found=len(results),
        took_ms=took_ms,
    )


@router.get(
    "/search",
    summary="Unified fast search",
    description="""
    Unified search across tables, columns, and glossary terms.
    Target response time: <150ms.

    **Use Cases:**
    - Global search in SQL Assistant
    - Quick entity discovery
    - Autocomplete suggestions

    **Example:**
    ```
    GET /api/v1/fast/search?q=customer%20revenue
    ```
    """,
)
async def unified_search(
    q: str = Query(
        ...,
        min_length=1,
        max_length=200,
        description="Search query",
    ),
    user_id: Optional[str] = Query(
        default=None,
        description="User ID for personalization",
    ),
    user_role: Optional[str] = Query(
        default=None,
        description="User role for personalization",
    ),
    entity_types: Optional[List[str]] = Query(
        default=None,
        description="Filter by entity types",
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=20,
        description="Maximum results",
    ),
    search: HybridEntryPointSearch = Depends(get_hybrid_search),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Unified search across all entity types."""
    request = HybridSearchRequest(
        query=q,
        mode=SearchMode.FAST,
        user_id=user_id,
        user_role=user_role,
        entity_types=entity_types,
        max_results=limit,
    )

    response = await search.search(request)

    results = response.results

    # Apply role-based personalization if user_role provided
    if user_role and results:
        role = RoleType.from_string(user_role)
        if role:
            scorer = RoleScorer(storage)
            entity_ids = [
                r.get("entity_id") or r.get("id", "")
                for r in results
                if r.get("entity_id") or r.get("id")
            ]
            if entity_ids:
                role_scores = scorer.score_entities(
                    entity_ids=entity_ids,
                    role=role,
                    user_id=user_id,
                )
                score_map = {s.entity_id: s.total_score for s in role_scores}
                for r in results:
                    eid = r.get("entity_id") or r.get("id", "")
                    rs = score_map.get(eid, 0.0)
                    if rs > 0:
                        orig = r.get("confidence", r.get("relevance_score", 0.7))
                        r["relevance_score"] = scorer.adjust_relevance(eid, orig, rs)
                        r["role_boost"] = rs
                results.sort(
                    key=lambda r: r.get("relevance_score", 0), reverse=True
                )

    # Track user interaction if user_id provided
    if user_id and user_role and results:
        try:
            pref_store = UserPreferenceStore(storage)
            pref_store.get_or_create_user(user_id, role=user_role)
            top_ids = [
                r.get("entity_id") or r.get("id", "")
                for r in results[:5]
                if r.get("entity_id") or r.get("id")
            ]
            if top_ids:
                pref_store.record_interaction(user_id, top_ids)
        except Exception:
            pass  # Non-critical - don't fail the search

    return {
        "query": q,
        "results": results,
        "total_found": response.total_found,
        "sources_searched": response.sources_searched,
        "needs_disambiguation": response.needs_disambiguation,
        "took_ms": response.took_ms,
    }


# =============================================================================
# Batch Models (Chrome Plugin)
# =============================================================================

class BatchTableRequest(BaseModel):
    """Request for batch table context lookup."""
    table_name: str = Field(..., min_length=1, max_length=100)
    include_joins: bool = True
    include_columns: bool = True
    user_role: Optional[str] = None
    limit_joins: int = Field(default=10, ge=1, le=20)
    limit_columns: int = Field(default=20, ge=1, le=50)

class BatchTableResponse(BaseModel):
    """Response for batch table context lookup."""
    table: TableSearchResponse
    joins: Optional[JoinDiscoveryResponse] = None
    columns: Optional[ColumnSuggestResponse] = None
    took_ms: int


# =============================================================================
# Batch Endpoints (Chrome Plugin)
# =============================================================================

@router.post(
    "/batch",
    response_model=BatchTableResponse,
    summary="Batch table context lookup",
    description="Combines table search, join discovery, and column suggestions in a single call. Optimized for Chrome plugin.",
)
async def batch_table_context(
    request: BatchTableRequest,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> BatchTableResponse:
    """Single round-trip for Chrome plugin: search + joins + columns."""
    start = time.time()

    # Step 1: Search for the table
    table_result = await search_tables(q=request.table_name, limit=5, storage=storage)

    if not table_result.results:
        return BatchTableResponse(
            table=table_result,
            took_ms=int((time.time() - start) * 1000),
        )

    table_id = table_result.results[0].entity_id

    # Step 2: Parallel fetch joins + columns
    tasks = []
    if request.include_joins:
        tasks.append(discover_joins(table_id=table_id, limit=request.limit_joins, storage=storage))
    if request.include_columns:
        tasks.append(suggest_columns(context=table_id, limit=request.limit_columns, storage=storage))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    joins_result = None
    columns_result = None
    idx = 0

    if request.include_joins:
        r = results[idx]
        if not isinstance(r, Exception):
            joins_result = r
        idx += 1

    if request.include_columns:
        r = results[idx]
        if not isinstance(r, Exception):
            columns_result = r

    return BatchTableResponse(
        table=table_result,
        joins=joins_result,
        columns=columns_result,
        took_ms=int((time.time() - start) * 1000),
    )


@router.get("/tables/list", summary="List all tables for offline cache")
async def list_all_tables(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Return all table names and descriptions for offline cache."""
    result = storage.query(
        "MATCH (t:Entity) WHERE t.type IN ['table', 'view'] "
        "RETURN t.id AS id, t.name AS name, t.description AS description "
        "ORDER BY t.name",
    )
    return {"tables": result, "count": len(result), "timestamp": datetime.utcnow().isoformat()}


@router.get("/terms/list", summary="List all glossary terms for offline cache")
async def list_all_terms(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Return all glossary terms for offline cache."""
    result = storage.query(
        "MATCH (g:Entity) WHERE g.type = 'glossary_term' "
        "RETURN g.id AS id, g.name AS name, g.definition AS definition, "
        "g.sql_expression AS sql_expression "
        "ORDER BY g.name",
    )
    return {"terms": result, "count": len(result), "timestamp": datetime.utcnow().isoformat()}
