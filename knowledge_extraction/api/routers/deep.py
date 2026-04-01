"""
Deep API Router for Talk-to-Data (NL2SQL).

Optimized for comprehensive context assembly with 128K+ token output.
Provides full graph traversal and context generation for LLM-based SQL generation.
"""

import json
import time
from typing import Any, Dict, List, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Body, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...context import ContextGenerator, ContextGeneratorConfig
from ...context.projection_models import ComponentSelection
from ...context.projector import ComponentProjector
from ...traversal import (
    HybridEntryPointSearch,
    EntryPointConfig,
    BidirectionalSearch,
    RelevancePruner,
    AlgorithmConfig,
)
from ...embeddings import DualEmbeddingEngine, EmbeddingConfig, EmbeddingMode
from ...explainability import ExplainabilityEngine, ExplainabilityConfig, ExplainabilityLevel
from ...personalization import UserPreferenceStore


router = APIRouter(
    prefix="/deep",
    tags=["deep"],
    responses={
        404: {"description": "Entity not found"},
        400: {"description": "Invalid request parameters"},
        500: {"description": "Internal server error"},
    },
)


# =============================================================================
# Context Search (ADK Agent)
# =============================================================================

from ...context_search import (
    ContextSearchConfig,
    ContextSearchRequest,
    ContextSearchResponse,
    ContextSearchRunner,
)


def get_context_search_runner() -> ContextSearchRunner:
    return ContextSearchRunner(ContextSearchConfig())


@router.post(
    "/context-search",
    summary="Context Search — agentic graph search",
    description="Uses an LLM agent to dynamically search the knowledge graph "
    "and return relevant tables, joins, and business context.",
)
async def context_search(
    request: ContextSearchRequest = Body(...),
    runner: ContextSearchRunner = Depends(get_context_search_runner),
):
    if request.stream:
        return StreamingResponse(
            _stream_context_search(runner, request),
            media_type="text/event-stream",
        )

    result = await runner.run(
        question=request.question,
        user_role=request.user_role,
        max_tables=request.max_tables,
        model=request.model,
        timeout=request.timeout,
    )
    return ContextSearchResponse(
        success=result.error is None,
        result=result.to_dict(),
        processing_time_ms=result.processing_time_ms,
        error=result.error,
    )


async def _stream_context_search(runner: ContextSearchRunner, request: ContextSearchRequest):
    async for event in runner.run_stream(
        question=request.question,
        user_role=request.user_role,
        max_tables=request.max_tables,
        model=request.model,
        timeout=request.timeout,
    ):
        data = event.data
        # ContextSearchResult is not JSON-serializable by default
        if "result" in data and hasattr(data["result"], "to_dict"):
            data = {**data, "result": data["result"].to_dict()}
        yield f"event: {event.event_type.value}\ndata: {json.dumps(data, default=str)}\n\n"


# =============================================================================
# Request/Response Models (Legacy Context Package)
# =============================================================================

class ContextGenerationRequest(BaseModel):
    """Request for context generation."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Natural language question"
    )

    # User context for personalization
    user_id: Optional[str] = Field(default=None)
    user_role: Optional[str] = Field(default=None)
    user_department: Optional[str] = Field(default=None)

    # Output options
    max_tokens: int = Field(
        default=128000,
        ge=1000,
        le=200000,
        description="Maximum tokens in context package"
    )
    include_examples: bool = Field(default=True)
    include_lineage: bool = Field(default=True)
    include_quality_info: bool = Field(default=True)

    # Embedding discovery
    enable_embeddings: bool = Field(
        default=True,
        description="Enable embedding-based semantic discovery"
    )
    embedding_mode: str = Field(
        default="semantic",
        pattern="^(structural|semantic|hybrid)$",
        description="Embedding strategy: structural, semantic, or hybrid"
    )

    # Table limit
    max_tables: int = Field(
        default=10,
        ge=1,
        le=15,
        description="Maximum tables in context package. Higher values improve recall."
    )

    # Extraction strategy
    extraction_strategy: Optional[str] = Field(
        default=None,
        description="Concept extraction strategy: regex, embedding, llm_hybrid. Default: regex."
    )

    # Explainability
    explanation_level: ExplainabilityLevel = Field(
        default=ExplainabilityLevel.PATH_CONFIDENCE
    )

    # Component selection for post-processing projection
    components: Optional[ComponentSelection] = Field(
        default=None,
        description="Component selection for post-processing projection. When set, a 'projected' section is added to the response."
    )

    model_config = {"extra": "forbid"}


class ContextGenerationResponse(BaseModel):
    """Response with generated context."""

    question: str
    context_package: Dict[str, Any]  # Full NL2SQL context

    # Metadata
    tables_included: int
    columns_included: int
    examples_included: int
    token_estimate: int

    # Explainability
    explanation: Optional[Dict[str, Any]] = None

    # Projected results when components specified
    projected: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Projected results when components specified in request"
    )

    # Performance
    took_ms: int

    model_config = {"extra": "allow"}


class FullTraversalRequest(BaseModel):
    """Request for full graph traversal."""

    start_entities: List[str] = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Starting entity IDs"
    )

    # Traversal strategies to use
    strategies: List[str] = Field(
        default=["glossary", "lineage", "usage", "similarity"],
        description="Traversal strategies"
    )

    # Depth control
    max_depth: int = Field(default=5, ge=1, le=10)

    # Pruning
    min_confidence: float = Field(default=0.3, ge=0.0, le=1.0)

    # User context
    user_id: Optional[str] = None
    user_role: Optional[str] = None

    model_config = {"extra": "forbid"}


class FullTraversalResponse(BaseModel):
    """Response from full traversal."""

    start_entities: List[str]
    strategies_used: List[str]

    # Results by layer
    business_layer: List[Dict[str, Any]]
    semantic_layer: List[Dict[str, Any]]
    logical_layer: List[Dict[str, Any]]
    physical_layer: List[Dict[str, Any]]

    # Relationships discovered
    relationships: List[Dict[str, Any]]

    # Statistics
    total_nodes: int
    total_relationships: int
    took_ms: int

    model_config = {"extra": "allow"}


class SimilaritySearchRequest(BaseModel):
    """Request for semantic similarity search."""

    query_text: Optional[str] = Field(
        default=None,
        description="Text to find similar entities for"
    )
    query_entity_id: Optional[str] = Field(
        default=None,
        description="Entity to find similar entities for"
    )

    mode: EmbeddingMode = Field(default=EmbeddingMode.HYBRID)
    min_similarity: float = Field(default=0.4, ge=0.0, le=1.0)
    limit: int = Field(default=20, ge=1, le=100)
    entity_types: Optional[List[str]] = None

    model_config = {"extra": "forbid"}


class SimilaritySearchResponse(BaseModel):
    """Response from similarity search."""

    query: str
    mode: str
    matches: List[Dict[str, Any]]
    total_found: int
    took_ms: int

    model_config = {"extra": "allow"}


# =============================================================================
# Dependencies
# =============================================================================

def get_context_generator(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ContextGenerator:
    """Get context generator for NL2SQL with optional embedding engine."""
    config = ContextGeneratorConfig()
    embedding_engine = None
    try:
        embedding_engine = DualEmbeddingEngine(storage, EmbeddingConfig(), use_mock_gemini=False)
    except Exception:
        pass  # Graceful degradation - works without embeddings
    return ContextGenerator(storage, config=config, embedding_engine=embedding_engine)


def get_traversal_components(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Get traversal components."""
    algo_config = AlgorithmConfig()
    entry_config = EntryPointConfig()

    return {
        "search": HybridEntryPointSearch(storage, entry_config),
        "bidirectional": BidirectionalSearch(storage, algo_config),
        "pruner": RelevancePruner(storage, algo_config),
        "storage": storage,
    }


def get_embedding_engine(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> DualEmbeddingEngine:
    """Get dual embedding engine."""
    config = EmbeddingConfig()
    return DualEmbeddingEngine(storage, config, use_mock_gemini=False)


def get_explainability_engine(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ExplainabilityEngine:
    """Get explainability engine."""
    config = ExplainabilityConfig()
    return ExplainabilityEngine(storage, config)


# =============================================================================
# Endpoints
# =============================================================================

@router.post(
    "/context/generate",
    response_model=ContextGenerationResponse,
    summary="Generate NL2SQL context",
    description="""
    Generate comprehensive context package for NL2SQL query generation.
    Target output: 128K+ tokens of relevant context.

    **Process:**
    1. Extract concepts from question
    2. Traverse graph through 4 layers (Business → Semantic → Logical → Physical)
    3. Discover join paths between relevant tables
    4. Assemble context with examples, lineage, and quality info
    5. Generate explanation for context selection

    **Output includes:**
    - Schema definitions (tables, columns, types)
    - Semantic layer (metrics, dimensions, business terms)
    - Example queries with SQL patterns
    - Data quality and freshness information
    - Join path recommendations
    - Explainability trace

    **Example:**
    ```json
    {
      "question": "Show me top customers by revenue this quarter",
      "user_role": "sales",
      "max_tokens": 128000
    }
    ```
    """,
)
async def generate_context(
    request: ContextGenerationRequest = Body(...),
    generator: ContextGenerator = Depends(get_context_generator),
    explainer: ExplainabilityEngine = Depends(get_explainability_engine),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ContextGenerationResponse:
    """Generate comprehensive NL2SQL context."""
    start_time = time.time()

    # Build user context
    user_context = {}
    if request.user_id:
        user_context["user_id"] = request.user_id
    if request.user_role:
        user_context["role"] = request.user_role
    if request.user_department:
        user_context["department"] = request.user_department

    # Generate context
    generator._config.enable_embedding_discovery = request.enable_embeddings
    generator._config.embedding_mode = request.embedding_mode

    context_package = await generator.generate(
        question=request.question,
        user_context=user_context if user_context else None,
        max_tables=request.max_tables,
        max_examples=5 if request.include_examples else 0,
        extraction_strategy=request.extraction_strategy,
    )

    # Generate explanation if requested
    explanation = None
    if request.explanation_level != ExplainabilityLevel.PATH_ONLY:
        # Extract entities from context for explanation
        table_ids = [t.canonical_id for t in context_package.recommended_tables]

        if table_ids:
            explanation = await explainer.explain_path(
                path_id=f"context_{int(time.time())}",
                path_entities=table_ids[:10],  # Limit for explanation
                source_id=table_ids[0] if table_ids else "",
                target_id=table_ids[-1] if table_ids else "",
                level=request.explanation_level,
                scoring_data=context_package.metadata,
                user_context=user_context,
            )
            explanation = explanation.to_dict()

    # Track user interaction for preference learning
    if request.user_id and request.user_role:
        try:
            pref_store = UserPreferenceStore(storage)
            pref_store.get_or_create_user(
                request.user_id, role=request.user_role
            )
            table_ids = [t.canonical_id for t in context_package.recommended_tables if t.canonical_id]
            if table_ids:
                pref_store.record_interaction(request.user_id, table_ids[:10])
        except Exception:
            pass  # Non-critical

    took_ms = int((time.time() - start_time) * 1000)

    context_dict = context_package.to_dict()

    # Post-processing projection when components specified
    projected = None
    if request.components is not None:
        projector = ComponentProjector(storage=storage)
        projected = projector.project(context_dict, request.components)

    return ContextGenerationResponse(
        question=request.question,
        context_package=context_dict,
        tables_included=len(context_package.recommended_tables),
        columns_included=sum(len(t.columns) for t in context_package.recommended_tables),
        examples_included=len(context_package.example_queries),
        token_estimate=len(context_package.prompt_context) // 4,
        explanation=explanation,
        projected=projected,
        took_ms=took_ms,
    )


@router.post(
    "/traverse/full",
    response_model=FullTraversalResponse,
    summary="Full 4-layer traversal",
    description="""
    Perform comprehensive traversal through all 4 graph layers.

    **Layers:**
    1. Business Layer - Glossary terms, business definitions
    2. Semantic Layer - Metrics, dimensions, exposures
    3. Logical Layer - dbt models, Dataform tables
    4. Physical Layer - BigQuery tables, columns

    **Strategies:**
    - `glossary`: Follow glossary term relationships
    - `lineage`: Follow data lineage
    - `usage`: Follow usage patterns
    - `similarity`: Follow similarity relationships

    **Example:**
    ```json
    {
      "start_entities": ["glossary:revenue"],
      "strategies": ["glossary", "lineage", "usage"],
      "max_depth": 5
    }
    ```
    """,
)
async def full_traversal(
    request: FullTraversalRequest = Body(...),
    components: Dict[str, Any] = Depends(get_traversal_components),
) -> FullTraversalResponse:
    """Perform full 4-layer graph traversal."""
    start_time = time.time()

    storage = components["storage"]

    # Initialize layer results
    business_layer: List[Dict[str, Any]] = []
    semantic_layer: List[Dict[str, Any]] = []
    logical_layer: List[Dict[str, Any]] = []
    physical_layer: List[Dict[str, Any]] = []
    relationships: List[Dict[str, Any]] = []

    visited_ids = set(request.start_entities)

    # Layer 1: Business Layer (Glossary Terms)
    if "glossary" in request.strategies:
        business_query = """
        MATCH (start)
        WHERE start.canonical_id IN $start_ids
        OPTIONAL MATCH (start)-[r1:IMPLEMENTS|DEFINES|MAPS_TO|RELATED_TO*1..2]->(g:GlossaryTerm)
        OPTIONAL MATCH (g)-[:HAS_SYNONYM]->(s:Synonym)
        WITH g, collect(DISTINCT s.name) as synonyms
        WHERE g IS NOT NULL
        RETURN DISTINCT g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.domain as domain,
               synonyms
        """
        results = storage.query(business_query, {"start_ids": request.start_entities})

        for r in results:
            if r.get("id") and r["id"] not in visited_ids:
                business_layer.append({
                    "entity_id": r.get("id"),
                    "entity_type": "GlossaryTerm",
                    "name": r.get("name"),
                    "definition": r.get("definition"),
                    "sql_expression": r.get("sql_expression"),
                    "domain": r.get("domain"),
                    "synonyms": r.get("synonyms", []),
                })
                visited_ids.add(r["id"])

    # Layer 2: Semantic Layer (Metrics, Dimensions)
    semantic_query = """
    MATCH (start)
    WHERE start.canonical_id IN $visited_ids
    OPTIONAL MATCH (start)-[r:IMPLEMENTS|MATERIALIZES|REFERENCES*1..2]->(s)
    WHERE s:Metric OR s:Dimension OR s:Exposure OR s:SemanticModel
    RETURN DISTINCT s.canonical_id as id,
           labels(s)[0] as type,
           s.name as name,
           s.definition as definition,
           s.calculation as calculation
    """
    results = storage.query(semantic_query, {"visited_ids": list(visited_ids)})

    for r in results:
        if r.get("id") and r["id"] not in visited_ids:
            semantic_layer.append({
                "entity_id": r.get("id"),
                "entity_type": r.get("type"),
                "name": r.get("name"),
                "definition": r.get("definition"),
                "calculation": r.get("calculation"),
            })
            visited_ids.add(r["id"])

    # Layer 3: Logical Layer (dbt Models, Dataform)
    if "lineage" in request.strategies:
        logical_query = """
        MATCH (start)
        WHERE start.canonical_id IN $visited_ids
        OPTIONAL MATCH (start)-[r:MATERIALIZES|DEPENDS_ON|REFERENCES*1..2]->(l)
        WHERE l:DbtModel OR l:DbtSource OR l:DataformTable OR l:Model
        RETURN DISTINCT l.canonical_id as id,
               labels(l)[0] as type,
               l.name as name,
               l.schema as schema,
               l.materialization as materialization,
               l.description as description
        """
        results = storage.query(logical_query, {"visited_ids": list(visited_ids)})

        for r in results:
            if r.get("id") and r["id"] not in visited_ids:
                logical_layer.append({
                    "entity_id": r.get("id"),
                    "entity_type": r.get("type"),
                    "name": r.get("name"),
                    "schema": r.get("schema"),
                    "materialization": r.get("materialization"),
                    "description": r.get("description"),
                })
                visited_ids.add(r["id"])

    # Layer 4: Physical Layer (Tables, Columns)
    physical_query = """
    MATCH (start)
    WHERE start.canonical_id IN $visited_ids
    OPTIONAL MATCH (start)-[r:MATERIALIZES_TO|WRITES_TO|REFERENCES*1..2]->(t:Entity)
    WHERE t.type IN ['table', 'view']
    OPTIONAL MATCH (t)-[]->(c:Entity)
    WHERE c.type = 'column'
    WITH t, collect({
        id: c.canonical_id,
        name: c.name,
        type: c.data_type,
        description: c.description,
        is_pk: c.is_primary_key,
        is_fk: c.is_foreign_key
    }) as columns
    WHERE t IS NOT NULL
    RETURN DISTINCT t.id as id,
           t.name as name,
           t.description as description,
           t.row_count as row_count,
           t.quality_score as quality_score,
           columns
    """
    results = storage.query(physical_query, {"visited_ids": list(visited_ids)})

    for r in results:
        if r.get("id") and r["id"] not in visited_ids:
            physical_layer.append({
                "entity_id": r.get("id"),
                "entity_type": "Table",
                "name": r.get("name"),
                "description": r.get("description"),
                "row_count": r.get("row_count"),
                "quality_score": r.get("quality_score"),
                "columns": r.get("columns", []),
            })
            visited_ids.add(r["id"])

    # Get relationships between discovered entities
    rel_query = """
    MATCH (a)-[r]->(b)
    WHERE a.canonical_id IN $entity_ids
      AND b.canonical_id IN $entity_ids
    RETURN DISTINCT a.canonical_id as source,
           b.canonical_id as target,
           type(r) as relationship_type,
           r.confidence as confidence
    """
    rel_results = storage.query(rel_query, {"entity_ids": list(visited_ids)})

    for r in rel_results:
        relationships.append({
            "source": r.get("source"),
            "target": r.get("target"),
            "type": r.get("relationship_type"),
            "confidence": r.get("confidence", 1.0),
        })

    took_ms = int((time.time() - start_time) * 1000)

    return FullTraversalResponse(
        start_entities=request.start_entities,
        strategies_used=request.strategies,
        business_layer=business_layer,
        semantic_layer=semantic_layer,
        logical_layer=logical_layer,
        physical_layer=physical_layer,
        relationships=relationships,
        total_nodes=len(business_layer) + len(semantic_layer) + len(logical_layer) + len(physical_layer),
        total_relationships=len(relationships),
        took_ms=took_ms,
    )


@router.post(
    "/similarity/search",
    response_model=SimilaritySearchResponse,
    summary="Semantic similarity search",
    description="""
    Find entities similar to a query text or entity using dual embeddings.

    **Modes:**
    - `structural`: Graph-based similarity (relationships, structure)
    - `semantic`: Text-based similarity (meaning, description)
    - `hybrid`: Weighted combination (default)

    **Example:**
    ```json
    {
      "query_text": "customer lifetime value and churn prediction",
      "mode": "hybrid",
      "min_similarity": 0.5,
      "limit": 20
    }
    ```
    """,
)
async def similarity_search(
    request: SimilaritySearchRequest = Body(...),
    engine: DualEmbeddingEngine = Depends(get_embedding_engine),
) -> SimilaritySearchResponse:
    """Search for similar entities."""
    start_time = time.time()

    if not request.query_text and not request.query_entity_id:
        raise HTTPException(
            status_code=400,
            detail="Either query_text or query_entity_id is required"
        )

    if request.query_text:
        result = await engine.find_similar_by_text(
            query_text=request.query_text,
            mode=request.mode,
            min_similarity=request.min_similarity,
            limit=request.limit,
            entity_types=request.entity_types,
        )
        query = request.query_text
    else:
        result = await engine.find_similar(
            entity_id=request.query_entity_id,
            mode=request.mode,
            min_similarity=request.min_similarity,
            limit=request.limit,
            entity_types=request.entity_types,
        )
        query = request.query_entity_id

    took_ms = int((time.time() - start_time) * 1000)

    return SimilaritySearchResponse(
        query=query,
        mode=result.mode.value,
        matches=[m.to_dict() for m in result.matches],
        total_found=result.total_found,
        took_ms=took_ms,
    )


@router.get(
    "/health",
    summary="Deep API health check",
    description="Check health of deep API components.",
)
async def health_check(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Check health of all deep API components."""
    start_time = time.time()

    components = {
        "neo4j": False,
        "context_generator": False,
        "embedding_engine": False,
    }

    # Check Neo4j
    try:
        storage.query("RETURN 1 as test", {})
        components["neo4j"] = True
    except Exception:
        pass

    # Check context generator (just initialization)
    try:
        config = ContextGeneratorConfig()
        generator = ContextGenerator(storage, config=config)
        components["context_generator"] = True
    except Exception:
        pass

    # Check embedding engine (just initialization)
    try:
        config = EmbeddingConfig()
        engine = DualEmbeddingEngine(storage, config, use_mock_gemini=False)
        components["embedding_engine"] = True
    except Exception:
        pass

    took_ms = int((time.time() - start_time) * 1000)

    all_healthy = all(components.values())

    return {
        "status": "healthy" if all_healthy else "degraded",
        "components": components,
        "took_ms": took_ms,
    }


# =============================================================================
# Example Queries & SQL Guidance (used by Context Search tools)
# =============================================================================


@router.get(
    "/examples",
    summary="Find example queries for tables",
    description="Find example SQL queries that reference the given tables.",
)
async def get_examples(
    table_ids: str = Query(..., description="Comma-separated table IDs"),
    limit: int = Query(default=5, ge=1, le=20),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Find example queries for the given tables."""
    ids = [t.strip() for t in table_ids.split(",")]
    query = """
    MATCH (e:Entity)
    WHERE e.type = 'example_query'
      AND any(table IN e.tables_used WHERE table IN $table_ids)
    RETURN e.natural_language as natural_language,
           e.sql as sql,
           e.tables_used as tables_used,
           e.verified as verified,
           e.success_rate as success_rate
    ORDER BY CASE WHEN e.verified THEN 1 ELSE 2 END,
             coalesce(e.success_rate, 0) DESC
    LIMIT $limit
    """
    results = storage.query(query, {"table_ids": ids, "limit": limit})
    return {"examples": results, "total": len(results)}


@router.get(
    "/sql-guidance",
    summary="Get SQL guidance for tables",
    description="Get metric expressions, measure definitions, and SQL patterns for tables.",
)
async def get_sql_guidance(
    table_ids: str = Query(..., description="Comma-separated table IDs"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> Dict[str, Any]:
    """Get SQL guidance (metrics, measures) for the given tables."""
    ids = [t.strip() for t in table_ids.split(",")]
    query = """
    MATCH (t:Entity)-[r]->(m:Entity)
    WHERE (t.canonical_id IN $table_ids OR t.name IN $table_ids)
      AND m.type IN ['metric', 'dbt_metric', 'dbt_measure']
      AND type(r) CONTAINS 'MEASURE'
    RETURN m.name as metric_name,
           m.sql_expression as sql_expression,
           m.description as description,
           t.name as source_table
    LIMIT 20
    """
    results = storage.query(query, {"table_ids": ids})
    guidance = {}
    for r in results:
        if r.get("sql_expression"):
            guidance[r["metric_name"]] = r["sql_expression"]
    return {"guidance": guidance, "metrics": results}
