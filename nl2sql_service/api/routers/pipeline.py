"""
Pipeline Endpoint - Full NL2SQL pipeline in one call

Orchestrates: parse → context search (Super Search agent) → generate
Uses the Context Search agent for real graph-informed context discovery.
"""

import time
import uuid as uuid_mod
from fastapi import APIRouter, BackgroundTasks, Depends

from ..models.requests import PipelineRequest, ParseRequest, GenerateRequest
from ..models.responses import (
    PipelineResponse,
    ResponseStatus,
)
from .parse import parse_question
from .generate import generate_sql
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
    2. Context Search - Call Super Search agent for graph-informed context
    3. Generate - Create SQL with Gemini using agent-discovered context

    Returns:
        PipelineResponse with results from all stages.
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

    # Stage 2: Context Search — call Super Search agent
    graph_client = get_graph_api_client()

    user_role = request.user_role
    if not user_role and request.preferences and isinstance(request.preferences, dict):
        user_role = request.preferences.get("role")

    try:
        search_response = await graph_client.context_search(
            question=request.question,
            user_role=user_role,
            max_tables=10,
            timeout=60.0,
        )

        if not search_response.get("success"):
            error_msg = search_response.get("error", "Context Search failed")
            background_tasks.add_task(emit_events, graph_client, reasoning_events)
            return PipelineResponse(
                request_id=request_id,
                status=ResponseStatus.LOW_CONFIDENCE,
                sql=None,
                explanation=f"Context Search agent error: {error_msg}",
                confidence=0.0,
                parse_result=parse_result,
                total_time_ms=int((time.time() - start_time) * 1000),
            )

        search_result = search_response.get("result", {})
        tables = search_result.get("tables", [])
        joins = search_result.get("joins", [])
        concepts_found = search_result.get("concepts", [])
        example_queries = search_result.get("example_queries", [])
        sql_guidance = search_result.get("sql_guidance", {})
        reasoning = search_result.get("reasoning", "")

        chosen_ids = [t.get("entity_id", t.get("name", "")) for t in tables]

    except Exception as e:
        background_tasks.add_task(emit_events, graph_client, reasoning_events)
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.LOW_CONFIDENCE,
            sql=None,
            explanation=f"Context Search unavailable: {e}",
            confidence=0.0,
            parse_result=parse_result,
            total_time_ms=int((time.time() - start_time) * 1000),
        )

    reasoning_events.append(build_reasoning_event(
        event_type="entity_selection",
        chosen_entity_ids=chosen_ids,
        confidence=max(
            (t.get("confidence", 0) for t in tables),
            default=0.0,
        ),
        rationale=f"Context Search found {len(tables)} tables, {len(joins)} joins. {reasoning[:200]}",
        session_id=request.session_id,
        user_id=request.user_id,
        context_snapshot={
            "stage": "context_search",
            "tables_found": len(tables),
            "join_count": len(joins),
            "concepts_resolved": len(concepts_found),
            "source": "super_search_agent",
        },
    ))

    if not tables:
        background_tasks.add_task(emit_events, graph_client, reasoning_events)
        return PipelineResponse(
            request_id=request_id,
            status=ResponseStatus.LOW_CONFIDENCE,
            sql=None,
            explanation="Context Search found no relevant tables for this question",
            confidence=0.0,
            parse_result=parse_result,
            total_time_ms=int((time.time() - start_time) * 1000),
        )

    # Build prompt context from Super Search results for Gemini
    prompt_context = _build_prompt_context(
        question=request.question,
        tables=tables,
        joins=joins,
        concepts=concepts_found,
        example_queries=example_queries,
        sql_guidance=sql_guidance,
        reasoning=reasoning,
    )

    # Stage 3: Generate SQL with Gemini
    generate_request = GenerateRequest(
        request_id=request_id,
        question=request.question,
        context_package={"prompt_context": prompt_context},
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

    # Emit reasoning events (fire-and-forget)
    background_tasks.add_task(emit_events, graph_client, reasoning_events)

    # Build follow-up suggestions
    follow_up_suggestions = _generate_follow_ups(request.question, generate_result.sql)

    total_time = int((time.time() - start_time) * 1000)

    # Create QueryRecord in background
    background_tasks.add_task(
        _create_query_record,
        graph_client,
        request.question,
        generate_result.sql,
        request_id,
        chosen_ids,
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
        context_search_result=search_result,
        follow_up_suggestions=follow_up_suggestions,
        total_time_ms=total_time,
    )


def _build_prompt_context(
    question: str,
    tables: list,
    joins: list,
    concepts: list,
    example_queries: list,
    sql_guidance: dict,
    reasoning: str,
) -> str:
    """
    Build a text prompt context from Super Search results for Gemini.

    Structures the agent's findings into an LLM-optimized format.
    """
    sections = []

    # Question context
    sections.append(f"## Question\n{question}")

    if reasoning:
        sections.append(f"## Search Reasoning\n{reasoning}")

    # Resolved concepts
    if concepts:
        concept_lines = []
        for c in concepts:
            name = c.get("resolved_name") or c.get("concept", "")
            definition = c.get("definition", "")
            line = f"- **{c.get('concept', '')}** → {name}"
            if definition:
                line += f": {definition}"
            concept_lines.append(line)
        sections.append("## Business Concepts\n" + "\n".join(concept_lines))

    # Tables with columns
    if tables:
        table_lines = []
        for t in tables:
            name = t.get("name", "")
            dataset = t.get("dataset", "")
            desc = t.get("description", "")
            fqn = f"{dataset}.{name}" if dataset else name

            header = f"### `{fqn}`"
            if desc:
                header += f"\n{desc}"
            if t.get("relevance_reasoning"):
                header += f"\n_Relevance: {t['relevance_reasoning']}_"

            cols = t.get("columns", [])
            if cols:
                col_lines = []
                for col in cols:
                    col_str = f"  - `{col['name']}` ({col.get('data_type', 'STRING')})"
                    if col.get("description"):
                        col_str += f" — {col['description']}"
                    if col.get("is_key"):
                        col_str += " [KEY]"
                    col_lines.append(col_str)
                header += "\n" + "\n".join(col_lines)

            table_lines.append(header)
        sections.append("## Tables\n" + "\n\n".join(table_lines))

    # Joins
    if joins:
        join_lines = []
        for j in joins:
            join_lines.append(
                f"- `{j.get('from_table', '')}` ↔ `{j.get('to_table', '')}`: "
                f"`{j.get('join_condition', '')}`"
            )
        sections.append("## Join Paths\n" + "\n".join(join_lines))

    # SQL guidance
    if sql_guidance:
        guidance_lines = [f"- {k}: {v}" for k, v in sql_guidance.items()]
        sections.append("## SQL Guidance\n" + "\n".join(guidance_lines))

    # Example queries
    if example_queries:
        eq_lines = []
        for eq in example_queries[:3]:
            eq_lines.append(
                f"**Q:** {eq.get('natural_language', '')}\n"
                f"```sql\n{eq.get('sql', '')}\n```"
            )
        sections.append("## Example Queries\n" + "\n\n".join(eq_lines))

    return "\n\n".join(sections)


def _generate_follow_ups(question: str, sql: str | None) -> list[str]:
    """Generate proactive follow-up suggestions."""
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

    return suggestions[:3]
