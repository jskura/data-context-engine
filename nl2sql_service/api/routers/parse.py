"""
Parse Endpoint - Extract concepts from natural language

Step 1 of the NL2SQL pipeline.
Extracts business concepts, detects intent, identifies ambiguities.
"""

import time
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import ParseRequest, ClarificationResponse
from ..models.responses import (
    ParseResponse,
    ResponseStatus,
    ExtractedConcept,
    DetectedIntent,
    DetectedAmbiguity,
    AmbiguityOption,
    ClarificationNeeded,
    SessionContext,
    ConceptType,
    IntentType,
)
from ..dependencies import get_concept_extractor, get_session_manager

router = APIRouter(prefix="/parse", tags=["parse"])


@router.post("", response_model=ParseResponse)
async def parse_question(
    request: ParseRequest,
    # extractor = Depends(get_concept_extractor),
    # session_manager = Depends(get_session_manager),
) -> ParseResponse:
    """
    Parse a natural language question to extract business concepts.

    This is Step 1 of the NL2SQL pipeline:
    1. Extract concepts (entities, metrics, filters, temporal references)
    2. Detect query intent (aggregate, rank, trend, compare, etc.)
    3. Identify ambiguities requiring clarification
    4. Incorporate session context if available

    Returns:
        ParseResponse with extracted concepts, intent, and any clarifications needed.
    """
    start_time = time.time()
    request_id = f"req_{uuid.uuid4().hex[:12]}"

    # TODO: Get session context if session_id provided
    session_context = None
    if request.session_id:
        # session_context = await session_manager.get_session(request.session_id)
        session_context = SessionContext(
            previous_tables=[],
            filters_applied=[],
            previous_queries=0
        )

    # TODO: Use enhanced ConceptExtractor with Gemini
    # For now, use basic pattern matching
    concepts = _extract_concepts_basic(request.question)
    intent = _detect_intent_basic(request.question, concepts)

    # Check for ambiguities
    ambiguities = _detect_ambiguities(concepts, request.clarifications)

    # Build response
    processing_time = int((time.time() - start_time) * 1000)

    # If clarification needed
    if ambiguities and not request.clarifications:
        first_ambiguity = ambiguities[0]
        return ParseResponse(
            request_id=request_id,
            status=ResponseStatus.CLARIFICATION_NEEDED,
            concepts=concepts,
            intent=intent,
            ambiguities=ambiguities,
            clarification=ClarificationNeeded(
                question=first_ambiguity.clarification_question,
                options=first_ambiguity.options,
                round=1,
                max_rounds=3
            ),
            session_context=session_context,
            processing_time_ms=processing_time
        )

    return ParseResponse(
        request_id=request_id,
        status=ResponseStatus.SUCCESS,
        concepts=concepts,
        intent=intent,
        ambiguities=[],
        clarification=None,
        session_context=session_context,
        processing_time_ms=processing_time
    )


@router.post("/clarify", response_model=ParseResponse)
async def submit_clarification(
    response: ClarificationResponse,
) -> ParseResponse:
    """
    Submit a clarification response and continue parsing.

    Called when user selects an option from a clarification question.
    """
    # TODO: Implement clarification handling
    raise HTTPException(status_code=501, detail="Clarification handling not yet implemented")


def _extract_concepts_basic(question: str) -> list[ExtractedConcept]:
    """
    Basic concept extraction using pattern matching.

    TODO: Replace with Gemini-enhanced extraction.
    """
    concepts = []
    question_lower = question.lower()

    # Entity patterns
    entity_patterns = {
        "customer": "customers",
        "product": "products",
        "order": "orders",
        "user": "users",
        "employee": "employees",
        "region": "regions",
        "category": "categories",
    }

    for pattern, normalized in entity_patterns.items():
        if pattern in question_lower:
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
        "count": "count",
        "amount": "amount",
        "total": "total",
        "average": "average",
        "sum": "sum",
    }

    for pattern, normalized in metric_patterns.items():
        if pattern in question_lower:
            concepts.append(ExtractedConcept(
                text=pattern,
                type=ConceptType.METRIC,
                confidence=0.90,
                normalized=normalized,
                source="pattern"
            ))

    # Temporal patterns
    temporal_patterns = [
        ("this quarter", "current_quarter"),
        ("last quarter", "previous_quarter"),
        ("this year", "current_year"),
        ("last year", "previous_year"),
        ("this month", "current_month"),
        ("last month", "previous_month"),
        ("last 30 days", "last_30_days"),
        ("ytd", "year_to_date"),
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

    # Ranking patterns
    ranking_patterns = [
        ("top 10", 10),
        ("top 5", 5),
        ("top 20", 20),
        ("bottom 10", -10),
        ("top", None),
        ("best", None),
        ("worst", None),
    ]

    for pattern, _ in ranking_patterns:
        if pattern in question_lower:
            concepts.append(ExtractedConcept(
                text=pattern,
                type=ConceptType.RANKING,
                confidence=0.92,
                normalized=pattern,
                source="pattern"
            ))
            break  # Only match one ranking

    # Aggregation patterns
    if any(word in question_lower for word in ["by", "per", "group", "each"]):
        # Find what comes after "by"
        if " by " in question_lower:
            after_by = question_lower.split(" by ")[1].split()[0]
            concepts.append(ExtractedConcept(
                text=f"by {after_by}",
                type=ConceptType.DIMENSION,
                confidence=0.80,
                normalized=after_by,
                source="pattern"
            ))

    return concepts


def _detect_intent_basic(question: str, concepts: list[ExtractedConcept]) -> DetectedIntent:
    """
    Basic intent detection.

    TODO: Replace with Gemini-enhanced detection.
    """
    question_lower = question.lower()

    # Check for ranking intent
    has_ranking = any(c.type == ConceptType.RANKING for c in concepts)
    has_metric = any(c.type == ConceptType.METRIC for c in concepts)

    if has_ranking and has_metric:
        return DetectedIntent(
            type=IntentType.AGGREGATE_RANK,
            confidence=0.88,
            secondary_intents=[]
        )

    if has_metric:
        return DetectedIntent(
            type=IntentType.AGGREGATE,
            confidence=0.85,
            secondary_intents=[]
        )

    # Check for trend
    if any(word in question_lower for word in ["trend", "over time", "monthly", "daily", "weekly"]):
        return DetectedIntent(
            type=IntentType.TREND,
            confidence=0.82,
            secondary_intents=[]
        )

    # Check for comparison
    if any(word in question_lower for word in ["compare", "vs", "versus", "difference"]):
        return DetectedIntent(
            type=IntentType.COMPARE,
            confidence=0.80,
            secondary_intents=[]
        )

    # Default to list
    return DetectedIntent(
        type=IntentType.LIST,
        confidence=0.70,
        secondary_intents=[]
    )


def _detect_ambiguities(
    concepts: list[ExtractedConcept],
    clarifications: Optional[list] = None
) -> list[DetectedAmbiguity]:
    """
    Detect concepts that could have multiple interpretations.

    TODO: Use graph to find actual alternatives.
    """
    ambiguities = []
    clarified = set()

    if clarifications:
        clarified = {c.concept for c in clarifications}

    # Check for ambiguous metrics
    ambiguous_metrics = {
        "revenue": [
            AmbiguityOption(value="net_revenue", label="Net Revenue", description="After discounts and returns"),
            AmbiguityOption(value="gross_revenue", label="Gross Revenue", description="Before any deductions"),
            AmbiguityOption(value="recurring_revenue", label="Recurring Revenue", description="Subscription-based only"),
        ],
        "profit": [
            AmbiguityOption(value="gross_profit", label="Gross Profit", description="Revenue minus COGS"),
            AmbiguityOption(value="net_profit", label="Net Profit", description="After all expenses"),
            AmbiguityOption(value="operating_profit", label="Operating Profit", description="Before interest and taxes"),
        ],
    }

    for concept in concepts:
        if concept.type == ConceptType.METRIC and concept.normalized in ambiguous_metrics:
            if concept.normalized not in clarified:
                ambiguities.append(DetectedAmbiguity(
                    concept=concept.normalized,
                    options=ambiguous_metrics[concept.normalized],
                    clarification_question=f"Which type of {concept.normalized} did you mean?"
                ))

    return ambiguities
