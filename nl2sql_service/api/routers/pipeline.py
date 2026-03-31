"""
Pipeline Endpoint - Full NL2SQL pipeline in one call

Orchestrates: parse → context (Graph API) → generate → validate
Uses the Knowledge Graph context service for real graph-informed context.
Phase 23.5: Emits reasoning events after each stage for adaptive learning.
"""

import time
import uuid as uuid_mod
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..models.requests import PipelineRequest, ParseRequest, GenerateRequest, ValidateRequest
from ..models.responses import (
    PipelineResponse,
    ResponseStatus,
    ClarificationNeeded,
)
from .parse import parse_question
from .generate import generate_sql
from .validate import validate_sql
from ..dependencies import get_graph_api_client
from ..reasoning_emitter import build_reasoning_event, emit_events

import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


async def _create_query_record(
    graph_client,
    question: str,
    sql: str,
    request_id: str,
    offered_table_ids: list,
    concepts: list,
    user_id: str,
    user_role: str,
    session_id: str,
    confidence: float,
    processing_time_ms: int,
) -> None:
    """Fire-and-forget: create QueryRecord via Graph API."""
    try:
        concept_data = [
            {"text": c.text, "resolved_to": None, "method": "pipeline"}
            for c in concepts
        ]
        await graph_client.create_query_record({
            "nl_question": question,
            "sql": sql,
            "sql_source": "pipeline",
            "request_id": request_id,
            "user_id": user_id,
            "user_role": user_role,
            "session_id": session_id,
            "confidence": confidence,
            "offered_tables": offered_table_ids,
            "concepts": concept_data,
            "processing_time_ms": processing_time_ms,
        })
    except Exception as e:
        logger.debug(f"Failed to create QueryRecord: {e}")


@router.post("", response_model=PipelineResponse)
async def run_pipeline(
    request: PipelineRequest,
    background_tasks: BackgroundTasks,
) -> PipelineResponse:
    """
    Run the full NL2SQL pipeline in a single call.

    Stages:
    1. Parse - Extract concepts from question
    2. Context - Call Graph API context service (traversal + assembly)
    3. Generate - Create SQL with Gemini using graph-informed context
    4. Validate - Dry-run against BigQuery (optional)

    If clarification is needed during parsing, the pipeline pauses
    and returns with status CLARIFICATION_NEEDED.

    Returns:
        PipelineResponse with results from all stages and full transparency.
    """
    start_time = time.time()
    request_id = f"pipeline_{uuid_mod.uuid4().hex[:12]}"
    reasoning_events = []

    # Stage 1: Parse
    parse_request = ParseRequest(
        question=request.question,
        session_id=request.session_id,
        user_id=request.user_id,
        user_role=request.user_role,
    )
    parse_result = await parse_question(parse_request)

    reasoning_events.append(build_reasoning_event(
        event_type="concept_extraction",
        confidence=max((c.confidence for c in parse_result.concepts), default=0.0),
        rationale=f"Extracted {len(parse_result.concepts)} concepts from: {request.question[:100]}",
        session_id=request.session_id,
        user_id=request.user_id,
        context_snapshot={
            "stage": "parse",
            "concept_count": len(parse_result.concepts),
            "concepts": [c.text for c in parse_result.concepts],
        },
    ))

    # Check if clarification needed
    if parse_result.status == ResponseStatus.CLARIFICATION_NEEDED:
        reasoning_events.append(build_reasoning_event(
            event_type="disambiguation",
            confidence=0.3,
            rationale="Clarification needed - ambiguous concepts",
            session_id=request.session_id,
            user_id=request.user_id,
            context_snapshot={"stage": "parse", "status": "clarification_needed"},
        ))
        graph_client = get_graph_api_client()
        background_tasks.add_task(emit_events, graph_client, reasoning_events)
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.CLARIFICATION_NEEDED,
            sql=None,
            explanation=None,
            confidence=None,
            parse_result=parse_result,
            clarification=parse_result.clarification,
            total_time_ms=int((time.time() - start_time) * 1000)
        )

    # Stage 2: Context — call Graph API context service
    # This replaces the old mock traverse + context steps with a real call
    # to POST /api/v1/deep/context/generate which runs the full 7-step
    # pipeline: concept extraction, glossary matching, semantic discovery,
    # metric resolution, table discovery, join inference, column pruning,
    # subgraph extraction, and packaging.
    graph_client = get_graph_api_client()

    # Extract user role — prefer top-level field, fall back to preferences.role
    user_role = request.user_role
    if not user_role and request.preferences and isinstance(request.preferences, dict):
        user_role = request.preferences.get("role")

    try:
        context_response = await graph_client.generate_context(
            question=request.question,
            user_id=request.user_id,
            user_role=user_role,
        )
        context_package = context_response.get("context_package", {})
        prompt_context = context_package.get("prompt_context", "")
        tables_included = context_response.get("tables_included", 0)

        # Extract table IDs for reasoning events
        recommended_tables = context_package.get("recommended_tables", [])
        chosen_ids = [t.get("canonical_id", t.get("name", "")) for t in recommended_tables]
        join_paths = context_package.get("join_paths", [])

    except Exception as e:
        # If Graph API is unavailable, return low confidence
        background_tasks.add_task(emit_events, graph_client, reasoning_events)
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.LOW_CONFIDENCE,
            sql=None,
            explanation=f"Context service unavailable: {e}",
            confidence=0.0,
            parse_result=parse_result,
            total_time_ms=int((time.time() - start_time) * 1000)
        )

    reasoning_events.append(build_reasoning_event(
        event_type="entity_selection",
        chosen_entity_ids=chosen_ids,
        confidence=max(
            (t.get("relevance_score", 0) for t in recommended_tables),
            default=0.0,
        ),
        rationale=f"Graph API returned {tables_included} tables, {len(join_paths)} join paths",
        session_id=request.session_id,
        user_id=request.user_id,
        context_snapshot={
            "stage": "context",
            "tables_found": tables_included,
            "join_path_count": len(join_paths),
            "source": "graph_api",
        },
    ))

    # Check if no tables found
    if tables_included == 0:
        background_tasks.add_task(emit_events, graph_client, reasoning_events)
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.LOW_CONFIDENCE,
            sql=None,
            explanation="Could not find relevant tables for this question",
            confidence=0.0,
            parse_result=parse_result,
            total_time_ms=int((time.time() - start_time) * 1000)
        )

    # Stage 3: Generate SQL with Gemini using graph-informed context
    # Pass the prompt_context from the Graph API directly — it already
    # contains schema graph triples, pruned columns, metrics, etc.
    generate_request = GenerateRequest(
        request_id=request_id,
        question=request.question,
        context_package={"prompt_context": prompt_context, **context_package},
    )
    generate_result = await generate_sql(generate_request)

    reasoning_events.append(build_reasoning_event(
        event_type="sql_generation",
        chosen_entity_ids=chosen_ids,
        confidence=generate_result.confidence or 0.5,
        rationale=f"Generated SQL with confidence {generate_result.confidence}",
        session_id=request.session_id,
        user_id=request.user_id,
        context_snapshot={
            "stage": "generate",
            "sql_length": len(generate_result.sql) if generate_result.sql else 0,
        },
    ))

    # Stage 4: Validate (optional)
    validate_result = None
    if request.validate_sql and generate_result.sql:
        validate_request = ValidateRequest(
            request_id=generate_result.request_id,
            sql=generate_result.sql
        )
        validate_result = await validate_sql(validate_request)

    # Emit all reasoning events (fire-and-forget)
    background_tasks.add_task(emit_events, graph_client, reasoning_events)

    # Build follow-up suggestions
    follow_up_suggestions = _generate_follow_ups(request.question, generate_result.sql)

    total_time = int((time.time() - start_time) * 1000)

    # Extract offered table IDs from context response
    offered_table_ids = [
        t.get("canonical_id", t.get("name", ""))
        for t in recommended_tables
    ]

    # Create QueryRecord in background (fire-and-forget)
    background_tasks.add_task(
        _create_query_record,
        graph_client,
        request.question,
        generate_result.sql,
        request_id,
        offered_table_ids,
        parse_result.concepts,
        request.user_id,
        user_role,
        request.session_id,
        generate_result.confidence,
        total_time,
    )

    return PipelineResponse(
        request_id=request_id,
        status=ResponseStatus.SUCCESS,
        sql=generate_result.sql,
        explanation=generate_result.explanation,
        confidence=generate_result.confidence,
        parse_result=parse_result if request.include_trace else None,
        generate_result=generate_result,
        validate_result=validate_result,
        follow_up_suggestions=follow_up_suggestions,
        total_time_ms=total_time
    )


def _generate_follow_ups(question: str, sql: str | None) -> list[str]:
    """
    Generate proactive follow-up suggestions.

    TODO: Use learned patterns from behavioral graph.
    """
    suggestions = []
    question_lower = question.lower()

    if "customer" in question_lower:
        suggestions.append("Show customer breakdown by region")
        suggestions.append("Compare with previous quarter")

    if "revenue" in question_lower:
        suggestions.append("Show revenue trend over time")
        suggestions.append("Break down by product category")

    if "top" in question_lower:
        suggestions.append("Show bottom performers for comparison")
        suggestions.append("Filter to specific region or segment")

    return suggestions[:3]  # Limit to 3 suggestions
