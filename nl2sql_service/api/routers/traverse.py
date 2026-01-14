"""
Traverse Endpoint - Navigate knowledge graph to find relevant entities

Step 2 of the NL2SQL pipeline.
Traverses the 4-layer architecture: Business → Semantic → Logical → Physical

Phase 16.6 Integration: Phase 2 confidence scoring with table context.
"""

import time
import uuid
from typing import List, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import TraverseRequest, TraversalStrategy
from ..models.responses import (
    TraverseResponse,
    ResponseStatus,
    TraversalPath,
    TraversalStep,
    TraversalStatistics,
    FoundTable,
    JoinPath,
    GlossaryMatch,
    MatchType,
)
from ..dependencies import get_graph_api_client, get_session_manager, get_behavioral_store

# Phase 16.6: Import confidence scoring system
from tests.fixtures.confidence_scoring import (
    ConfidenceScorer,
    QueryContext,
)

router = APIRouter(prefix="/traverse", tags=["traverse"])


@router.post("", response_model=TraverseResponse)
async def traverse_graph(
    request: TraverseRequest,
    # graph_client = Depends(get_graph_api_client),
) -> TraverseResponse:
    """
    Traverse the knowledge graph to find relevant tables and columns.

    This is Step 2 of the NL2SQL pipeline:
    1. Match concepts to glossary terms (Business Layer)
    2. Find semantic definitions (Semantic Layer)
    3. Resolve to logical models (Logical Layer)
    4. Map to physical tables (Physical Layer)
    5. Discover join paths between tables

    The traversal is fully transparent - every step is recorded.

    Returns:
        TraverseResponse with found tables, join paths, and full traversal trace.
    """
    start_time = time.time()

    # Build traversal path based on strategy
    if request.strategy == TraversalStrategy.SEMANTIC_FIRST:
        traversal_path, tables, joins = await _traverse_semantic_first(request)
    elif request.strategy == TraversalStrategy.SCHEMA_FIRST:
        traversal_path, tables, joins = await _traverse_schema_first(request)
    else:  # HYBRID
        traversal_path, tables, joins = await _traverse_hybrid(request)

    # =========================================================================
    # Phase 16.6: Phase 2 Confidence Scoring (with table context)
    # =========================================================================
    refined_confidence_scores = {}
    decision_changes = []

    if request.confidence_scores and request.user_id:
        # Import helper from parse router
        from .parse import _get_confidence_scorer

        # Get confidence scorer (with user preferences)
        confidence_scorer = await _get_confidence_scorer(user_id=request.user_id)

        # Build enriched QueryContext (now with table context!)
        referenced_tables = [t.name for t in tables]
        active_filters = _extract_filters_from_request(request)

        query_context = QueryContext(
            query=request.question,
            user_id=request.user_id,
            user_role=request.user_role,
            session_id=request.session_id,
            referenced_tables=referenced_tables,
            active_filters=active_filters,
            previous_queries=0,  # TODO: Get from session
        )

        # Re-score ambiguous terms with full context (Phase 2)
        for term, phase1_score_dict in request.confidence_scores.items():
            # Score with full context (skip_context_scorer=False)
            phase2_score = confidence_scorer.score_term(
                term=term,
                context=query_context,
                threshold=0.60,
                skip_context_scorer=False,  # Phase 2 - include context!
            )

            refined_confidence_scores[term] = phase2_score.to_dict()

            # Check if decision changed
            phase1_should_clarify = phase1_score_dict.get("should_clarify", False)
            phase2_should_clarify = phase2_score.should_clarify

            if phase1_should_clarify != phase2_should_clarify:
                decision_changes.append({
                    "term": term,
                    "phase1_confidence": phase1_score_dict.get("overall_confidence", 0.0),
                    "phase2_confidence": phase2_score.overall_confidence,
                    "decision_changed": True,
                    "phase1_should_clarify": phase1_should_clarify,
                    "phase2_should_clarify": phase2_should_clarify,
                })

        # Update session with refined interpretations
        if request.session_id:
            session_manager = get_session_manager()
            session = await session_manager.get_session(request.session_id)
            if session:
                for term, score_dict in refined_confidence_scores.items():
                    if not score_dict.get("should_clarify") and score_dict.get("best_interpretation"):
                        # Store resolved term in session
                        # (This would need a new method on SessionManager)
                        pass

    processing_time = int((time.time() - start_time) * 1000)

    return TraverseResponse(
        request_id=request.request_id,
        status=ResponseStatus.SUCCESS,
        traversal_path=traversal_path,
        tables_found=tables,
        join_paths=joins,
        refined_confidence_scores=refined_confidence_scores if refined_confidence_scores else None,
        decision_changes=decision_changes if decision_changes else None,
        processing_time_ms=processing_time
    )


async def _traverse_semantic_first(
    request: TraverseRequest
) -> tuple[TraversalPath, List[FoundTable], List[JoinPath]]:
    """
    Semantic-first traversal strategy.

    Starts from business terms and works down to physical tables.
    This is the preferred strategy as it understands business context.
    """
    steps = []
    tables_found = []
    join_paths = []

    # Extract concept texts
    concept_texts = [c.text for c in request.concepts]

    # Step 1: Match to glossary terms
    glossary_matches = []
    for concept in request.concepts:
        if concept.type in ["ENTITY", "METRIC"]:
            # TODO: Call Graph API to match glossary terms
            # For now, simulate a match
            glossary_matches.append(GlossaryMatch(
                term=concept.text,
                glossary_id=f"glossary:term:{concept.text}",
                confidence=concept.confidence * 0.95,
                match_type=MatchType.EXACT if concept.confidence > 0.9 else MatchType.FUZZY
            ))

    steps.append(TraversalStep(
        step=1,
        action="Match glossary terms",
        input=concept_texts,
        matches=glossary_matches
    ))

    # Step 2: Traverse to semantic layer
    semantic_entities = []
    for match in glossary_matches:
        # TODO: Call Graph API to find semantic definitions
        semantic_entities.append(f"semantic:{match.term}")

    steps.append(TraversalStep(
        step=2,
        action="Traverse to semantic layer",
        from_entities=[m.glossary_id for m in glossary_matches],
        to_entities=semantic_entities,
        relationships=["DEFINES", "APPLIES_TO"]
    ))

    # Step 3: Resolve to logical models
    logical_models = []
    for entity in semantic_entities:
        # TODO: Call Graph API to find logical models
        logical_models.append(f"model:{entity.split(':')[1]}")

    steps.append(TraversalStep(
        step=3,
        action="Resolve to logical models",
        from_entities=semantic_entities,
        to_entities=logical_models,
        relationships=["MATERIALIZES", "REFERENCES"]
    ))

    # Step 4: Map to physical tables
    # TODO: Call Graph API to find physical tables
    # For now, return mock data based on concepts
    physical_tables = _mock_physical_tables(request.concepts)

    steps.append(TraversalStep(
        step=4,
        action="Map to physical tables",
        from_entities=logical_models,
        to_entities=[t.id for t in physical_tables],
        relationships=["SOURCES_FROM"]
    ))

    # Step 5: Discover join paths
    if len(physical_tables) > 1:
        join_paths = _discover_join_paths(physical_tables)

    steps.append(TraversalStep(
        step=5,
        action="Discover join paths",
        input=[t.name for t in physical_tables],
        to_entities=[f"{j.tables[0]}--{j.tables[1]}" for j in join_paths]
    ))

    # Build statistics
    stats = TraversalStatistics(
        nodes_visited=len(glossary_matches) + len(semantic_entities) + len(logical_models) + len(physical_tables),
        edges_traversed=len(glossary_matches) * 3,  # Rough estimate
        max_depth=4,
        time_ms=0  # Will be calculated by caller
    )

    traversal_path = TraversalPath(
        algorithm="BFS with semantic weighting",
        steps=steps,
        statistics=stats
    )

    return traversal_path, physical_tables, join_paths


async def _traverse_schema_first(
    request: TraverseRequest
) -> tuple[TraversalPath, List[FoundTable], List[JoinPath]]:
    """
    Schema-first traversal strategy.

    Starts from column/table names and finds matches directly.
    Faster but may miss business context.
    """
    # TODO: Implement schema-first traversal
    # For now, delegate to semantic-first
    return await _traverse_semantic_first(request)


async def _traverse_hybrid(
    request: TraverseRequest
) -> tuple[TraversalPath, List[FoundTable], List[JoinPath]]:
    """
    Hybrid traversal strategy.

    Combines semantic and schema approaches, merges results.
    Most thorough but potentially slower.
    """
    # TODO: Implement hybrid traversal
    # For now, delegate to semantic-first
    return await _traverse_semantic_first(request)


def _mock_physical_tables(concepts: list) -> List[FoundTable]:
    """
    Generate mock physical tables based on concepts.

    TODO: Replace with actual Graph API calls.
    """
    tables = []

    # Check for common patterns
    concept_texts = [c.text.lower() for c in concepts]

    if any(term in concept_texts for term in ["customer", "customers"]):
        tables.append(FoundTable(
            id="bigquery:project.analytics.dim_customers",
            name="dim_customers",
            full_name="project.analytics.dim_customers",
            relevance_score=0.92,
            reason="Customer dimension table",
            columns=["customer_id", "customer_name", "region", "segment", "created_at"],
            layer="physical"
        ))

    if any(term in concept_texts for term in ["revenue", "sales", "order", "orders"]):
        tables.append(FoundTable(
            id="bigquery:project.analytics.fct_orders",
            name="fct_orders",
            full_name="project.analytics.fct_orders",
            relevance_score=0.95,
            reason="Contains revenue and order metrics",
            columns=["order_id", "customer_id", "product_id", "revenue", "quantity", "order_date"],
            layer="physical"
        ))

    if any(term in concept_texts for term in ["product", "products"]):
        tables.append(FoundTable(
            id="bigquery:project.analytics.dim_products",
            name="dim_products",
            full_name="project.analytics.dim_products",
            relevance_score=0.88,
            reason="Product dimension table",
            columns=["product_id", "product_name", "category", "price"],
            layer="physical"
        ))

    # Ensure at least one table is returned
    if not tables:
        tables.append(FoundTable(
            id="bigquery:project.analytics.fct_orders",
            name="fct_orders",
            full_name="project.analytics.fct_orders",
            relevance_score=0.70,
            reason="Default fact table",
            columns=["order_id", "customer_id", "revenue", "order_date"],
            layer="physical"
        ))

    return tables


def _discover_join_paths(tables: List[FoundTable]) -> List[JoinPath]:
    """
    Discover join paths between tables.

    TODO: Use PathDiscoveryEngine from Graph API.
    """
    join_paths = []

    # Simple FK pattern matching
    table_names = {t.name for t in tables}

    # fct_orders to dim_customers
    if "fct_orders" in table_names and "dim_customers" in table_names:
        join_paths.append(JoinPath(
            tables=["fct_orders", "dim_customers"],
            condition="fct_orders.customer_id = dim_customers.customer_id",
            type="INNER",
            confidence=0.95
        ))

    # fct_orders to dim_products
    if "fct_orders" in table_names and "dim_products" in table_names:
        join_paths.append(JoinPath(
            tables=["fct_orders", "dim_products"],
            condition="fct_orders.product_id = dim_products.product_id",
            type="INNER",
            confidence=0.95
        ))

    return join_paths


def _extract_filters_from_request(request: TraverseRequest) -> Dict[str, str]:
    """
    Extract active filters from traverse request.

    Phase 16.6: Used for Phase 2 confidence scoring with context.

    Args:
        request: TraverseRequest with concepts

    Returns:
        Dictionary of filter column -> filter value
    """
    filters = {}

    for concept in request.concepts:
        if concept.type == "FILTER":
            # Extract filter information from concept
            # Format: column_name -> filter_value
            if hasattr(concept, "column_name") and hasattr(concept, "value"):
                filters[concept.column_name] = concept.value
            else:
                # Simple extraction from text (fallback)
                filters[concept.text] = concept.normalized

    return filters
