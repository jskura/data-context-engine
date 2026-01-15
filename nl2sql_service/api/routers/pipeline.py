"""
Pipeline Endpoint - Full NL2SQL pipeline in one call

Orchestrates all 5 stages: parse → traverse → context → generate → validate
Provides full transparency with results from each stage.
"""

import time
import uuid
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import PipelineRequest, ParseRequest, TraverseRequest, ContextRequest, GenerateRequest, ValidateRequest, TraversalStrategy
from ..models.responses import (
    PipelineResponse,
    ResponseStatus,
    ClarificationNeeded,
)
from .parse import parse_question
from .traverse import traverse_graph
from .context import build_context
from .generate import generate_sql
from .validate import validate_sql

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.post("", response_model=PipelineResponse)
async def run_pipeline(
    request: PipelineRequest,
) -> PipelineResponse:
    """
    Run the full NL2SQL pipeline in a single call.

    Stages:
    1. Parse - Extract concepts from question
    2. Traverse - Find relevant tables in graph
    3. Context - Build rich context package
    4. Generate - Create SQL with Gemini
    5. Validate - Dry-run against BigQuery (optional)

    If clarification is needed during parsing, the pipeline pauses
    and returns with status CLARIFICATION_NEEDED.

    Returns:
        PipelineResponse with results from all stages and full transparency.
    """
    start_time = time.time()
    request_id = f"pipeline_{uuid.uuid4().hex[:12]}"

    # Stage 1: Parse
    parse_request = ParseRequest(
        question=request.question,
        session_id=request.session_id,
        user_id=request.user_id
    )
    parse_result = await parse_question(parse_request)

    # Check if clarification needed
    if parse_result.status == ResponseStatus.CLARIFICATION_NEEDED:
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

    # Stage 2: Traverse
    traverse_request = TraverseRequest(
        request_id=parse_result.request_id,
        question=request.question,
        user_id=request.user_id,
        concepts=[
            {"text": c.text, "type": c.type.value, "confidence": c.confidence}
            for c in parse_result.concepts
        ],
        strategy=TraversalStrategy.SEMANTIC_FIRST
    )
    traverse_result = await traverse_graph(traverse_request)

    # Check if no tables found
    if not traverse_result.tables_found:
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.LOW_CONFIDENCE,
            sql=None,
            explanation="Could not find relevant tables for this question",
            confidence=0.0,
            parse_result=parse_result,
            traverse_result=traverse_result,
            total_time_ms=int((time.time() - start_time) * 1000)
        )

    # Stage 3: Context
    context_request = ContextRequest(
        request_id=traverse_result.request_id,
        tables=[
            {
                "id": t.id,
                "name": t.name,
                "relevance_score": t.relevance_score,
                "columns": t.columns
            }
            for t in traverse_result.tables_found
        ],
        join_paths=[
            {
                "tables": j.tables,
                "condition": j.condition,
                "type": j.type,
                "confidence": j.confidence
            }
            for j in traverse_result.join_paths
        ],
        user_preferences=request.preferences
    )
    context_result = await build_context(context_request)

    # Stage 4: Generate
    generate_request = GenerateRequest(
        request_id=context_result.request_id,
        question=request.question,
        context_package=context_result.context_package.model_dump()
    )
    generate_result = await generate_sql(generate_request)

    # Stage 5: Validate (optional)
    validate_result = None
    if request.validate_sql and generate_result.sql:
        validate_request = ValidateRequest(
            request_id=generate_result.request_id,
            sql=generate_result.sql
        )
        validate_result = await validate_sql(validate_request)

    # Build follow-up suggestions
    follow_up_suggestions = _generate_follow_ups(request.question, generate_result.sql)

    total_time = int((time.time() - start_time) * 1000)

    return PipelineResponse(
        request_id=request_id,
        status=ResponseStatus.SUCCESS,
        sql=generate_result.sql,
        explanation=generate_result.explanation,
        confidence=generate_result.confidence,
        parse_result=parse_result if request.include_trace else None,
        traverse_result=traverse_result if request.include_trace else None,
        context_result=context_result if request.include_trace else None,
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
