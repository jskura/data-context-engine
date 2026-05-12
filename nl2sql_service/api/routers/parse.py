"""
Parse Endpoint - Extract concepts from natural language

Step 1 of the NL2SQL pipeline.
Extracts business concepts and detects intent.
Always returns SUCCESS — disambiguation is handled by the Context Search agent.
"""

import time
import uuid
import re
from typing import Optional, List, Dict
from fastapi import APIRouter

from ..models.requests import ParseRequest
from ..models.responses import (
    ParseResponse,
    ResponseStatus,
    ExtractedConcept,
    DetectedIntent,
    SessionContext,
    ConceptType,
    IntentType,
)
from ..dependencies import get_session_manager

router = APIRouter(prefix="/parse", tags=["parse"])


# =============================================================================
# Main Endpoint
# =============================================================================

@router.post("", response_model=ParseResponse)
async def parse_question(
    request: ParseRequest,
) -> ParseResponse:
    """
    Parse a natural language question to extract business concepts.

    Step 1 of the NL2SQL pipeline:
    1. Extract concepts (entities, metrics, filters, temporal references)
    2. Detect query intent (aggregate, rank, trend, compare, etc.)

    Always returns SUCCESS. Concept resolution and disambiguation are
    handled downstream by the Context Search agent.
    """
    start_time = time.time()
    request_id = f"req_{uuid.uuid4().hex[:12]}"

    # Get session context if available
    session_context = None
    if request.session_id:
        session_manager = get_session_manager()
        session = await session_manager.get_session(request.session_id)
        if session:
            session_context = SessionContext(
                previous_tables=list(session.tables_referenced),
                filters_applied=list(session.filters_applied.keys()),
                previous_queries=len(session.queries)
            )

    # Extract concepts with pattern matching
    concepts = _extract_concepts_basic(request.question)

    # Detect intent
    intent = _detect_intent_basic(request.question, concepts)

    processing_time = int((time.time() - start_time) * 1000)

    return ParseResponse(
        request_id=request_id,
        status=ResponseStatus.SUCCESS,
        concepts=concepts,
        intent=intent,
        ambiguities=[],
        clarification=None,
        confidence_scores={},
        resolved_terms={},
        session_context=session_context,
        processing_time_ms=processing_time,
    )


# =============================================================================
# Helper Functions
# =============================================================================

def _extract_concepts_basic(question: str) -> List[ExtractedConcept]:
    """
    Basic concept extraction using pattern matching.
    """
    concepts = []
    question_lower = question.lower()

    # Entity patterns
    entity_patterns = {
        "customer": "customer",
        "customers": "customer",
        "client": "customer",
        "product": "product",
        "products": "product",
        "item": "product",
        "order": "order",
        "orders": "order",
        "transaction": "order",
        "user": "user",
        "users": "user",
        "employee": "employee",
        "employees": "employee",
        "region": "region",
        "regions": "region",
        "category": "category",
        "categories": "category",
        "segment": "segment",
        "segments": "segment",
    }

    for pattern, normalized in entity_patterns.items():
        if re.search(rf'\b{pattern}\b', question_lower):
            # Avoid duplicates
            if not any(c.normalized == normalized and c.type == ConceptType.ENTITY for c in concepts):
                concepts.append(ExtractedConcept(
                    text=pattern,
                    type=ConceptType.ENTITY,
                    confidence=0.85,
                    normalized=normalized,
                    source="pattern"
                ))

    # Metric patterns
    metric_patterns = {
        "revenue": "revenue",
        "sales": "sales",
        "profit": "profit",
        "margin": "margin",
        "cost": "cost",
        "costs": "cost",
        "count": "count",
        "amount": "amount",
        "total": "total",
        "average": "average",
        "avg": "average",
        "sum": "sum",
        "volume": "volume",
        "quantity": "quantity",
        "growth": "growth",
        "rate": "rate",
        "churn": "churn",
        "arr": "arr",
        "mrr": "mrr",
        "adoption": "adoption",
        "win rate": "win_rate",
        "resolution time": "resolution_time",
    }

    for pattern, normalized in metric_patterns.items():
        if re.search(rf'\b{re.escape(pattern)}\b', question_lower):
            if not any(c.normalized == normalized and c.type == ConceptType.METRIC for c in concepts):
                concepts.append(ExtractedConcept(
                    text=pattern,
                    type=ConceptType.METRIC,
                    confidence=0.90,
                    normalized=normalized,
                    source="pattern"
                ))

    # Temporal patterns (ordered by specificity)
    temporal_patterns = [
        ("this quarter", "current_quarter"),
        ("last quarter", "previous_quarter"),
        ("this year", "current_year"),
        ("last year", "previous_year"),
        ("this month", "current_month"),
        ("last month", "previous_month"),
        ("last 30 days", "last_30_days"),
        ("last 7 days", "last_7_days"),
        ("last 90 days", "last_90_days"),
        ("past week", "last_7_days"),
        ("past month", "last_30_days"),
        ("ytd", "year_to_date"),
        ("year to date", "year_to_date"),
        ("mtd", "month_to_date"),
        ("today", "today"),
        ("yesterday", "yesterday"),
        ("recent", "recent"),
    ]

    for pattern, normalized in temporal_patterns:
        if pattern in question_lower:
            concepts.append(ExtractedConcept(
                text=pattern,
                type=ConceptType.TEMPORAL,
                confidence=0.95,
                normalized=normalized,
                source="pattern"
            ))
            break  # Only match one temporal

    # Ranking patterns
    ranking_match = re.search(r'\b(top|bottom|best|worst|highest|lowest)\s*(\d+)?\b', question_lower)
    if ranking_match:
        rank_type = ranking_match.group(1)
        rank_num = ranking_match.group(2) or "10"  # Default to 10
        concepts.append(ExtractedConcept(
            text=ranking_match.group(0),
            type=ConceptType.RANKING,
            confidence=0.92,
            normalized=f"{rank_type}_{rank_num}",
            source="pattern"
        ))

    # Aggregation/Dimension patterns
    by_match = re.search(r'\bby\s+(\w+)', question_lower)
    if by_match:
        dimension = by_match.group(1)
        concepts.append(ExtractedConcept(
            text=f"by {dimension}",
            type=ConceptType.DIMENSION,
            confidence=0.80,
            normalized=dimension,
            source="pattern"
        ))

    # Filter patterns
    filter_patterns = [
        (r'where\s+(\w+)\s*[=<>]', "filter"),
        (r'with\s+(\w+)\s+(?:greater|less|more|over|under)', "filter"),
        (r'only\s+(\w+)', "filter"),
        (r'excluding?\s+(\w+)', "filter"),
    ]

    for pattern, filter_type in filter_patterns:
        match = re.search(pattern, question_lower)
        if match:
            concepts.append(ExtractedConcept(
                text=match.group(0),
                type=ConceptType.FILTER,
                confidence=0.75,
                normalized=match.group(1),
                source="pattern"
            ))

    # Comparison patterns
    if any(word in question_lower for word in ["compare", "vs", "versus", "against", "between"]):
        concepts.append(ExtractedConcept(
            text="comparison",
            type=ConceptType.COMPARISON,
            confidence=0.85,
            normalized="compare",
            source="pattern"
        ))

    return concepts


def _detect_intent_basic(question: str, concepts: List[ExtractedConcept]) -> DetectedIntent:
    """
    Basic intent detection based on concepts and keywords.
    """
    question_lower = question.lower()

    has_ranking = any(c.type == ConceptType.RANKING for c in concepts)
    has_metric = any(c.type == ConceptType.METRIC for c in concepts)
    has_comparison = any(c.type == ConceptType.COMPARISON for c in concepts)

    # Ranking with metric
    if has_ranking and has_metric:
        return DetectedIntent(
            type=IntentType.AGGREGATE_RANK,
            confidence=0.90,
            secondary_intents=[IntentType.AGGREGATE]
        )

    # Comparison
    if has_comparison:
        return DetectedIntent(
            type=IntentType.COMPARE,
            confidence=0.85,
            secondary_intents=[]
        )

    # Trend analysis
    if any(word in question_lower for word in ["trend", "over time", "monthly", "daily", "weekly", "growth"]):
        return DetectedIntent(
            type=IntentType.TREND,
            confidence=0.85,
            secondary_intents=[IntentType.AGGREGATE] if has_metric else []
        )

    # Aggregation
    if has_metric:
        return DetectedIntent(
            type=IntentType.AGGREGATE,
            confidence=0.85,
            secondary_intents=[]
        )

    # Filter/lookup
    if any(word in question_lower for word in ["what is", "show me", "find", "get"]):
        return DetectedIntent(
            type=IntentType.LOOKUP,
            confidence=0.75,
            secondary_intents=[]
        )

    # Default to list
    return DetectedIntent(
        type=IntentType.LIST,
        confidence=0.65,
        secondary_intents=[]
    )
