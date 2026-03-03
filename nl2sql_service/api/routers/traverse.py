"""
Traverse Endpoint - Navigate knowledge graph to find relevant entities

Step 2 of the NL2SQL pipeline.
Traverses the 4-layer architecture: Business → Semantic → Logical → Physical

Calls GET /api/v1/deep/context/generate on the Graph API to perform real
graph traversal, then maps the results to the NL2SQL response schema.
"""

import time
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
from ..dependencies import get_graph_api_client, get_session_manager, GraphAPIClient

router = APIRouter(prefix="/traverse", tags=["traverse"])


@router.post("", response_model=TraverseResponse)
async def traverse_graph(
    request: TraverseRequest,
    graph_client: GraphAPIClient = Depends(get_graph_api_client),
) -> TraverseResponse:
    """
    Traverse the knowledge graph to find relevant tables and columns.

    Calls the Graph API's deep context pipeline, which traverses the
    4-layer architecture (Business → Semantic → Logical → Physical) and
    returns ranked tables with join paths discovered from real graph data.
    """
    start_time = time.time()

    traversal_path, tables, joins = await _traverse_via_graph_api(request, graph_client)

    # Phase 16.6: Confidence scoring with table context (optional enhancement)
    refined_confidence_scores = {}
    decision_changes = []

    if request.confidence_scores and request.user_id:
        try:
            from .parse import _get_confidence_scorer
            from tests.fixtures.confidence_scoring import QueryContext

            confidence_scorer = await _get_confidence_scorer(user_id=request.user_id)
            referenced_tables = [t.name for t in tables]
            active_filters = _extract_filters_from_request(request)

            query_context = QueryContext(
                query=request.question,
                user_id=request.user_id,
                user_role=request.user_role,
                session_id=request.session_id,
                referenced_tables=referenced_tables,
                active_filters=active_filters,
                previous_queries=0,
            )

            for term, phase1_score_dict in request.confidence_scores.items():
                phase2_score = confidence_scorer.score_term(
                    term=term,
                    context=query_context,
                    threshold=0.60,
                    skip_context_scorer=False,
                )
                refined_confidence_scores[term] = phase2_score.to_dict()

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
        except Exception:
            pass  # Confidence scoring is optional

    processing_time = int((time.time() - start_time) * 1000)

    return TraverseResponse(
        request_id=request.request_id,
        status=ResponseStatus.SUCCESS,
        traversal_path=traversal_path,
        tables_found=tables,
        join_paths=joins,
        refined_confidence_scores=refined_confidence_scores if refined_confidence_scores else None,
        decision_changes=decision_changes if decision_changes else None,
        processing_time_ms=processing_time,
    )


async def _traverse_via_graph_api(
    request: TraverseRequest,
    graph_client: GraphAPIClient,
) -> tuple[TraversalPath, List[FoundTable], List[JoinPath]]:
    """
    Call the Graph API deep context pipeline and map results to NL2SQL types.

    Uses POST /api/v1/deep/context/generate with component projection
    for physical-layer tables and collapsed join paths. Falls back to
    legacy context_package parsing when projected is absent.
    """
    components = {
        "tables": {"layer": "physical"},
        "joins": {"physical_only": True, "max_paths": 5},
    }
    try:
        ctx = await graph_client.generate_context(
            question=request.question,
            user_role=request.user_role,
            components=components,
        )
    except Exception as exc:
        # Fallback: return empty results with error trace rather than 500
        return _empty_traversal(f"Graph API unavailable: {exc}"), [], []

    pkg = ctx.get("context_package", {})
    projected = ctx.get("projected")
    business_concepts = pkg.get("business_concepts", [])
    semantic_mappings = pkg.get("semantic_mappings", [])
    metadata = pkg.get("metadata", {})

    # Map tables from projected section (physical, FQN-decomposed)
    proj_tables = projected.get("tables", []) if projected else []
    if proj_tables:
        tables_found = _tables_from_projected(proj_tables)
    else:
        tables_found = _tables_from_context_package(pkg.get("recommended_tables", []))

    # Map joins from projected section (physical-only, deduplicated)
    proj_joins = projected.get("joins", []) if projected else []
    if proj_joins:
        join_paths = _joins_from_projected(proj_joins)
    else:
        join_paths = _joins_from_context_package(
            pkg.get("join_paths", []), {t.name for t in tables_found}
        )

    # Build traversal trace (from context_package — not projected)
    traversal_path = _build_traversal_trace(
        request, business_concepts, semantic_mappings, metadata,
        tables_found, join_paths,
    )

    return traversal_path, tables_found, join_paths


def _tables_from_projected(proj_tables: List[Dict]) -> List[FoundTable]:
    """Build FoundTable list from projected physical tables."""
    tables: List[FoundTable] = []
    seen: set[str] = set()

    for pt in proj_tables[:6]:
        name = pt.get("table_id", pt.get("name", ""))
        if not name or name in seen:
            continue
        seen.add(name)

        tables.append(FoundTable(
            id=pt.get("canonical_id", ""),
            name=name,
            full_name=pt.get("fqn", name),
            relevance_score=min(float(pt.get("relevance_score", 0.5)), 1.0),
            reason="Graph traversal match",
            columns=[c.get("name") for c in pt.get("columns", []) if c.get("name")],
            layer="physical",
        ))
    return tables


def _tables_from_context_package(raw_tables: List[Dict]) -> List[FoundTable]:
    """Legacy fallback: Build FoundTable from context_package.recommended_tables."""
    physical = [t for t in raw_tables if t.get("canonical_id", "").startswith("bigquery:")]
    logical = [t for t in raw_tables if t.get("canonical_id", "").startswith("dbt_model:")]
    source_tables = physical if physical else logical

    tables_found: List[FoundTable] = []
    seen_names: set[str] = set()

    for table_data in source_tables[:6]:
        name = table_data.get("name", "")
        if not name or name in seen_names:
            continue
        seen_names.add(name)

        cid = table_data.get("canonical_id", "")
        if cid.startswith("bigquery:"):
            full_name = cid[len("bigquery:"):]
            layer = "physical"
        elif cid.startswith("dbt_model:"):
            full_name = cid[len("dbt_model:"):]
            layer = "logical"
        else:
            full_name = name
            layer = "physical"

        col_names = [c.get("name") for c in table_data.get("columns", []) if c.get("name")]
        raw_score = table_data.get("relevance_score", 0.5)

        tables_found.append(FoundTable(
            id=cid,
            name=name,
            full_name=full_name,
            relevance_score=min(float(raw_score), 1.0),
            reason=table_data.get("relevance_reason") or "Graph traversal match",
            columns=col_names,
            layer=layer,
        ))
    return tables_found


def _joins_from_projected(proj_joins: List[Dict]) -> List[JoinPath]:
    """Build JoinPath list from projected physical joins."""
    join_paths: List[JoinPath] = []

    for jp in proj_joins[:5]:
        tables = jp.get("tables", [])
        if len(tables) < 2:
            continue

        # Extract short table names from canonical IDs
        t_names = jp.get("table_names", [])
        left = t_names[0] if len(t_names) >= 2 else tables[0].split(".")[-1]
        right = t_names[1] if len(t_names) >= 2 else tables[-1].split(".")[-1]

        conditions = jp.get("conditions", [])
        if not conditions:
            continue

        cond = conditions[0]
        left_col = cond.get("left_column_name") or cond.get("left_column", "id")
        right_col = cond.get("right_column_name") or cond.get("right_column", "id")
        join_type = cond.get("join_type", "INNER")
        confidence = jp.get("path_confidence") or cond.get("confidence", 0.8)

        join_paths.append(JoinPath(
            tables=[left, right],
            condition=f"{left}.{left_col} = {right}.{right_col}",
            type=join_type,
            confidence=float(confidence),
        ))
    return join_paths


def _joins_from_context_package(
    raw_joins: List[Dict], selected_names: set
) -> List[JoinPath]:
    """Legacy fallback: Build JoinPath from context_package.join_paths."""
    join_paths: List[JoinPath] = []
    seen_join_keys: set[tuple] = set()

    for jp in raw_joins:
        t_names = jp.get("table_names", [])
        if len(t_names) < 2:
            continue

        left, right = t_names[0], t_names[1]
        join_key = tuple(sorted([left, right]))
        if join_key in seen_join_keys:
            continue
        seen_join_keys.add(join_key)

        conditions = jp.get("conditions", [])
        if not conditions:
            continue

        cond = conditions[0]
        left_col = cond.get("left_column_name") or cond.get("left_column", "id")
        right_col = cond.get("right_column_name") or cond.get("right_column", "id")
        join_type = cond.get("join_type", "INNER")
        confidence = jp.get("path_confidence") or cond.get("confidence", 0.8)

        join_paths.append(JoinPath(
            tables=[left, right],
            condition=f"{left}.{left_col} = {right}.{right_col}",
            type=join_type,
            confidence=float(confidence),
        ))

        if len(join_paths) >= 5:
            break

    return join_paths


def _build_traversal_trace(
    request: "TraverseRequest",
    business_concepts: List[Dict],
    semantic_mappings: List[Dict],
    metadata: Dict,
    tables_found: List[FoundTable],
    join_paths: List[JoinPath],
) -> TraversalPath:
    """Build TraversalPath trace from context_package data."""
    nodes_visited = metadata.get("nodes_visited", 0)
    traversal_time = metadata.get("traversal_time_ms", 0)

    concept_inputs = [c.get("original_text") or c.get("concept") for c in business_concepts]
    glossary_matches = [
        GlossaryMatch(
            term=bc.get("original_text") or bc.get("concept"),
            glossary_id=f"concept:{bc.get('concept', bc.get('original_text', ''))}",
            confidence=min(float(bc.get("confidence", 0.8)), 1.0),
            match_type=MatchType.EXACT if bc.get("confidence", 0) >= 0.9 else MatchType.FUZZY,
        )
        for bc in business_concepts
    ]

    semantic_ids = [
        sm.get("entity_id") or f"semantic:{sm.get('concept', '')}"
        for sm in semantic_mappings
    ]
    table_ids = [t.id for t in tables_found]

    steps = [
        TraversalStep(
            step=1,
            action="Match business concepts to glossary",
            input=concept_inputs or [request.question[:80]],
            matches=glossary_matches or None,
        ),
        TraversalStep(
            step=2,
            action="Traverse to semantic layer",
            from_entities=[m.glossary_id for m in glossary_matches] or None,
            to_entities=semantic_ids or None,
            relationships=["DEFINES", "APPLIES_TO"],
        ),
        TraversalStep(
            step=3,
            action="Resolve to physical tables",
            from_entities=semantic_ids or None,
            to_entities=table_ids or None,
            relationships=["MATERIALIZES", "SOURCES_FROM"],
        ),
        TraversalStep(
            step=4,
            action="Discover join paths",
            input=[t.name for t in tables_found],
            to_entities=[f"{j.tables[0]}--{j.tables[1]}" for j in join_paths] or None,
        ),
    ]

    stats = TraversalStatistics(
        nodes_visited=nodes_visited or len(tables_found) + len(glossary_matches),
        edges_traversed=len(join_paths) + len(semantic_mappings),
        max_depth=4,
        time_ms=int(traversal_time),
    )

    return TraversalPath(
        algorithm="BFS with semantic weighting (Graph API deep context pipeline)",
        steps=steps,
        statistics=stats,
    )


def _empty_traversal(reason: str) -> TraversalPath:
    """Return an empty traversal path for error cases."""
    return TraversalPath(
        algorithm="Failed",
        steps=[TraversalStep(step=1, action=reason, input=[])],
        statistics=TraversalStatistics(nodes_visited=0, edges_traversed=0, max_depth=0, time_ms=0),
    )


def _extract_filters_from_request(request: TraverseRequest) -> Dict[str, str]:
    """Extract active filters from traverse request for Phase 2 confidence scoring."""
    filters = {}
    for concept in request.concepts:
        if concept.type == "FILTER":
            if hasattr(concept, "column_name") and hasattr(concept, "value"):
                filters[concept.column_name] = concept.value
            else:
                filters[concept.text] = concept.normalized
    return filters
