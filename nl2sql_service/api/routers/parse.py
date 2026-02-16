"""
Parse Endpoint - Extract concepts from natural language

Step 1 of the NL2SQL pipeline.
Extracts business concepts, detects intent, identifies ambiguities.
Supports multi-round clarification for ambiguous queries.

Phase 16.6 Integration: Uses confidence scoring system for intelligent disambiguation.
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
from ..dependencies import get_session_manager, get_behavioral_store

# Phase 16.6: Import confidence scoring system
from tests.fixtures.confidence_scoring import (
    ConfidenceScorer,
    QueryContext,
)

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
# Phase 16.6: Confidence Scoring Setup
# =============================================================================

def _create_minimal_ontology() -> Dict:
    """
    Create a minimal ontology for confidence scoring.

    This is a temporary solution until we have proper Neo4j ontology loading.
    Based on the simplified ontology from integration tests.
    """
    return {
        "terms": {
            "revenue": {
                "term": "revenue",
                "definition": "Money received from business activities",
                "synonyms": ["sales", "income", "top line"],
                "interpretations": [
                    "fct_revenue.gross_amount",
                    "fct_net_revenue.net_amount",
                    "fct_mrr.mrr_amount",
                    "fct_arr.arr_value",
                    "fct_revenue_recognition.recognized_amount",
                ],
                "role_defaults": {
                    "FINANCE": "fct_revenue_recognition.recognized_amount",
                    "SALES": "fct_arr.arr_value",
                    "PRODUCT": "fct_revenue.gross_amount",
                },
            },
            "customer": {
                "term": "customer",
                "definition": "Business or individual who purchases products",
                "synonyms": ["client", "account", "org", "organization"],
                "interpretations": [
                    "dim_customers.customer_id",
                    "dim_accounts.account_id",
                ],
                "role_defaults": {
                    "SALES": "dim_accounts.account_id",
                    "OPERATIONS": "dim_customers.customer_id",
                },
            },
            "profit": {
                "term": "profit",
                "definition": "Revenue minus costs",
                "synonyms": ["earnings", "income"],
                "interpretations": [
                    "fct_profit.gross_profit",
                    "fct_profit.net_profit",
                    "fct_profit.operating_profit",
                ],
                "role_defaults": {
                    "FINANCE": "fct_profit.net_profit",
                },
            },
            "cost": {
                "term": "cost",
                "definition": "Amount spent",
                "synonyms": ["expense", "spending"],
                "interpretations": [
                    "fct_costs.total_cost",
                    "fct_costs.unit_cost",
                    "fct_costs.variable_cost",
                ],
                "role_defaults": {},
            },
        }
    }


# Initialize confidence scorer ontology (singleton)
_ONTOLOGY = None


def _get_ontology() -> Dict:
    """Get or create the ontology."""
    global _ONTOLOGY
    if _ONTOLOGY is None:
        _ONTOLOGY = _create_minimal_ontology()
    return _ONTOLOGY


async def _get_confidence_scorer(user_id: Optional[str] = None) -> ConfidenceScorer:
    """
    Get or create confidence scorer with user preferences loaded.

    Args:
        user_id: User ID to load preferences for

    Returns:
        ConfidenceScorer instance with user preferences
    """
    # Get ontology (singleton)
    ontology = _get_ontology()

    # Load user preferences from Neo4j
    preferences = {}
    if user_id:
        behavioral_store = get_behavioral_store()
        neo4j_prefs = await behavioral_store.get_user_preferences(user_id)

        # Convert from Neo4j UserPreference to test fixture UserPreference
        preferences[user_id] = {}
        for term, neo4j_pref in neo4j_prefs.items():
            # Import the test fixture UserPreference
            from tests.fixtures.confidence_scoring.models import UserPreference as TestUserPreference

            # Convert timestamps to ISO format strings
            created_at_str = neo4j_pref.created_at.isoformat() if neo4j_pref.created_at else ""
            last_used_str = neo4j_pref.last_used.isoformat() if neo4j_pref.last_used else ""

            # Convert to test fixture format
            preferences[user_id][term] = TestUserPreference(
                user_id=neo4j_pref.user_id,
                term=neo4j_pref.term,
                resolved_to=neo4j_pref.resolved_to,
                created_at=created_at_str,
                last_used=last_used_str,
                usage_count=neo4j_pref.usage_count,
                confidence=0.85,  # Default confidence (not stored in Neo4j)
                is_valid=neo4j_pref.is_valid,
                role_at_creation=neo4j_pref.user_role,
            )

    # Create scorer with loaded preferences
    return ConfidenceScorer(
        ontology=ontology,
        preferences=preferences,
        llm_client=None,  # Will be added in Phase 16.6.3
    )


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

    # =========================================================================
    # Phase 16.6: Confidence Scoring Integration (Phase 1 - Parse Stage)
    # =========================================================================

    # Get confidence scorer (with user preferences loaded from Neo4j)
    confidence_scorer = await _get_confidence_scorer(user_id=request.user_id)

    # Build QueryContext for scoring (partial - no table context yet)
    query_context = QueryContext(
        query=request.question,
        user_id=request.user_id,
        user_role=request.user_role,
        session_id=request.session_id,
        previous_queries=session_context.previous_queries if session_context else 0,
        # NO referenced_tables or active_filters yet (Phase 1)
    )

    # Identify ambiguous terms that need confidence scoring
    ambiguous_terms = []
    for concept in concepts:
        # Score metrics and entities that could be ambiguous
        if concept.type in [ConceptType.METRIC, ConceptType.ENTITY]:
            # Skip if already clarified
            if request.clarifications:
                clarified_terms = {c.concept for c in request.clarifications}
                if concept.normalized in clarified_terms:
                    continue
            ambiguous_terms.append(concept.normalized)

    # Score ambiguous terms (Phase 1: skip_context_scorer=True)
    confidence_scores = {}
    resolved_terms = {}
    needs_clarification = []

    for term in ambiguous_terms:
        score = confidence_scorer.score_term(
            term=term,
            context=query_context,
            threshold=0.60,
            skip_context_scorer=True,  # Phase 1 - no table context
        )
        confidence_scores[term] = score.to_dict()

        if score.should_clarify:
            needs_clarification.append((term, score))
        else:
            # High confidence - use best interpretation
            if score.best_interpretation:
                resolved_terms[term] = score.best_interpretation

    # Auto-resolve terms that don't need user input
    still_needs_clarification = []
    for term, score in needs_clarification:
        options = _get_disambiguation_options(term, score)

        # Rule 1: Single option (or no options) — auto-select
        if len(options) <= 1:
            if options:
                resolved_terms[term] = options[0].value
            continue

        # Rule 2: Role has explicit default — auto-resolve
        role_default = _get_role_default(term, request.user_role)
        if role_default:
            resolved_terms[term] = role_default
            continue

        still_needs_clarification.append((term, score, options))

    # Apply auto-resolved terms to concepts (same as manual clarification)
    if resolved_terms:
        auto_clarifications = [
            Clarification(concept=term, resolved_to=value)
            for term, value in resolved_terms.items()
        ]
        concepts = _apply_clarifications(concepts, auto_clarifications)

    # Build ambiguities from remaining unresolved terms
    ambiguities = []
    for term, score, options in still_needs_clarification:
        ambiguities.append(DetectedAmbiguity(
            concept=term,
            options=options,
            clarification_question=f"Which type of {term} did you mean?"
        ))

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
            confidence_scores=confidence_scores,  # NEW: Include confidence scores
            resolved_terms=resolved_terms,  # NEW: Include resolved terms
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
        confidence_scores=confidence_scores,  # NEW: Include even for success
        resolved_terms=resolved_terms,  # NEW: Include resolved terms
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

    Phase 16.6: Also stores user preference and learns synonym if applicable.
    """
    # =========================================================================
    # Phase 16.6: Store user preference and learn synonym
    # =========================================================================
    if response.user_id:
        behavioral_store = get_behavioral_store()

        # Store user preference
        try:
            await behavioral_store.store_preference(
                user_id=response.user_id,
                term=response.concept,
                resolved_to=response.selected_value,
                user_role=response.user_role if hasattr(response, "user_role") else None,
            )

            # Learn synonym if term != resolved_to (democratic learning)
            # Only create synonym if the user used a different term
            if response.concept.lower() != response.selected_value.lower():
                # Extract the canonical term from resolved_to
                # (e.g., "fct_revenue.gross_amount" → "revenue")
                canonical_term = response.concept  # Use the base concept as canonical

                await behavioral_store.learn_synonym(
                    from_term=response.concept,
                    to_term=response.selected_value,
                    user_id=response.user_id,
                )
        except Exception as e:
            # Log error but don't fail the request
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to store preference/synonym: {e}")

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

def _get_disambiguation_options(term: str, score) -> List[AmbiguityOption]:
    """
    Build disambiguation options from ontology interpretations.

    Args:
        term: The ambiguous term
        score: ConfidenceScore with ontology details

    Returns:
        List of AmbiguityOption objects for user selection
    """
    options = []

    # Try to get interpretations from ontology via confidence score
    ontology = _create_minimal_ontology()
    term_data = ontology["terms"].get(term)

    if term_data and "interpretations" in term_data:
        # Build options from ontology interpretations
        for interpretation in term_data["interpretations"]:
            # Extract table and column name for label
            if "." in interpretation:
                table, column = interpretation.rsplit(".", 1)
                label = column.replace("_", " ").title()
                description = f"From {table}"
            else:
                label = interpretation.replace("_", " ").title()
                description = ""

            options.append(AmbiguityOption(
                value=interpretation,
                label=label,
                description=description
            ))
    else:
        # Fallback to hardcoded options if term not in ontology
        if term in AMBIGUOUS_METRICS:
            options = AMBIGUOUS_METRICS[term]
        elif term in AMBIGUOUS_ENTITIES:
            options = AMBIGUOUS_ENTITIES[term]
        else:
            # Last resort: generic option
            options = [
                AmbiguityOption(
                    value=f"{term}_default",
                    label=term.replace("_", " ").title(),
                    description="Default interpretation"
                )
            ]

    return options


def _get_role_default(term: str, user_role: Optional[str]) -> Optional[str]:
    """
    Return role's default interpretation for a term, or None.

    Checks ontology role_defaults for the given term and role.
    """
    if not user_role:
        return None

    ontology = _get_ontology()
    term_data = ontology["terms"].get(term)
    if not term_data:
        return None

    role_defaults = term_data.get("role_defaults", {})
    return role_defaults.get(user_role.upper())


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
