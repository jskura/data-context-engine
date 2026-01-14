"""
Parse Endpoint - Extract concepts from natural language

Step 1 of the NL2SQL pipeline.
Extracts business concepts, detects intent, identifies ambiguities.
Supports multi-round clarification for ambiguous queries.
"""

import time
import uuid
import re
from typing import Optional, List, Dict
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import ParseRequest, ClarificationResponse, Clarification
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
from ..dependencies import get_session_manager

router = APIRouter(prefix="/parse", tags=["parse"])


# =============================================================================
# Ambiguity Definitions
# =============================================================================

AMBIGUOUS_METRICS: Dict[str, List[AmbiguityOption]] = {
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
    "sales": [
        AmbiguityOption(value="total_sales", label="Total Sales", description="All sales transactions"),
        AmbiguityOption(value="net_sales", label="Net Sales", description="After returns and cancellations"),
        AmbiguityOption(value="unit_sales", label="Unit Sales", description="Number of units sold"),
    ],
    "cost": [
        AmbiguityOption(value="total_cost", label="Total Cost", description="All costs combined"),
        AmbiguityOption(value="unit_cost", label="Unit Cost", description="Cost per unit"),
        AmbiguityOption(value="variable_cost", label="Variable Cost", description="Costs that vary with volume"),
    ],
}

AMBIGUOUS_ENTITIES: Dict[str, List[AmbiguityOption]] = {
    "customer": [
        AmbiguityOption(value="all_customers", label="All Customers", description="All customer records"),
        AmbiguityOption(value="active_customers", label="Active Customers", description="Customers with recent orders"),
        AmbiguityOption(value="new_customers", label="New Customers", description="Customers acquired in the period"),
    ],
    "product": [
        AmbiguityOption(value="all_products", label="All Products", description="All product records"),
        AmbiguityOption(value="active_products", label="Active Products", description="Currently sold products"),
        AmbiguityOption(value="top_products", label="Top Products", description="Best-selling products"),
    ],
}

AMBIGUOUS_TEMPORAL: Dict[str, List[AmbiguityOption]] = {
    "recent": [
        AmbiguityOption(value="last_7_days", label="Last 7 Days", description="Past week"),
        AmbiguityOption(value="last_30_days", label="Last 30 Days", description="Past month"),
        AmbiguityOption(value="last_90_days", label="Last 90 Days", description="Past quarter"),
    ],
}


# =============================================================================
# Main Endpoints
# =============================================================================

@router.post("", response_model=ParseResponse)
async def parse_question(
    request: ParseRequest,
) -> ParseResponse:
    """
    Parse a natural language question to extract business concepts.

    This is Step 1 of the NL2SQL pipeline:
    1. Extract concepts (entities, metrics, filters, temporal references)
    2. Detect query intent (aggregate, rank, trend, compare, etc.)
    3. Identify ambiguities requiring clarification
    4. Incorporate session context if available

    If clarification is needed, returns status=CLARIFICATION_NEEDED with options.
    Provide clarifications in the request to resolve ambiguities.

    Returns:
        ParseResponse with extracted concepts, intent, and any clarifications needed.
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

    # Apply any provided clarifications
    if request.clarifications:
        concepts = _apply_clarifications(concepts, request.clarifications)

    # Detect intent
    intent = _detect_intent_basic(request.question, concepts)

    # Check for remaining ambiguities
    ambiguities = _detect_ambiguities(concepts, request.clarifications)

    # Calculate clarification round
    current_round = 1
    if request.clarifications:
        current_round = len(request.clarifications) + 1

    processing_time = int((time.time() - start_time) * 1000)

    # If clarification needed and under max rounds
    if ambiguities and current_round <= 3:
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
                round=current_round,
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
    Chains back to parse with the new clarification added.
    """
    # Build updated clarifications list
    clarifications = list(response.previous_clarifications or [])
    clarifications.append(Clarification(
        concept=response.concept,
        resolved_to=response.selected_value
    ))

    # Re-parse with clarifications
    parse_request = ParseRequest(
        question=response.original_question,
        session_id=response.session_id,
        user_id=response.user_id,
        clarifications=clarifications
    )

    return await parse_question(parse_request)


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
    }

    for pattern, normalized in metric_patterns.items():
        if re.search(rf'\b{pattern}\b', question_lower):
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
        ("recent", "recent"),  # This is ambiguous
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
    has_temporal = any(c.type == ConceptType.TEMPORAL for c in concepts)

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


def _detect_ambiguities(
    concepts: List[ExtractedConcept],
    clarifications: Optional[List[Clarification]] = None
) -> List[DetectedAmbiguity]:
    """
    Detect concepts that could have multiple interpretations.
    """
    ambiguities = []
    clarified = set()

    if clarifications:
        clarified = {c.concept for c in clarifications}

    # Check metrics
    for concept in concepts:
        if concept.type == ConceptType.METRIC and concept.normalized in AMBIGUOUS_METRICS:
            if concept.normalized not in clarified:
                ambiguities.append(DetectedAmbiguity(
                    concept=concept.normalized,
                    options=AMBIGUOUS_METRICS[concept.normalized],
                    clarification_question=f"Which type of {concept.normalized} did you mean?"
                ))

    # Check entities
    for concept in concepts:
        if concept.type == ConceptType.ENTITY and concept.normalized in AMBIGUOUS_ENTITIES:
            if concept.normalized not in clarified:
                ambiguities.append(DetectedAmbiguity(
                    concept=concept.normalized,
                    options=AMBIGUOUS_ENTITIES[concept.normalized],
                    clarification_question=f"Which {concept.normalized} should we include?"
                ))

    # Check temporal
    for concept in concepts:
        if concept.type == ConceptType.TEMPORAL and concept.normalized in AMBIGUOUS_TEMPORAL:
            if concept.normalized not in clarified:
                ambiguities.append(DetectedAmbiguity(
                    concept=concept.normalized,
                    options=AMBIGUOUS_TEMPORAL[concept.normalized],
                    clarification_question=f"What time period did you mean by '{concept.text}'?"
                ))

    return ambiguities


def _apply_clarifications(
    concepts: List[ExtractedConcept],
    clarifications: List[Clarification]
) -> List[ExtractedConcept]:
    """
    Apply clarifications to update concept interpretations.
    """
    clarification_map = {c.concept: c.resolved_to for c in clarifications}

    updated = []
    for concept in concepts:
        if concept.normalized in clarification_map:
            # Update the concept with clarified value
            updated.append(ExtractedConcept(
                text=concept.text,
                type=concept.type,
                confidence=1.0,  # Clarified = certain
                normalized=clarification_map[concept.normalized],
                source="clarified"
            ))
        else:
            updated.append(concept)

    return updated
