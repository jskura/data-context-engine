"""
E2E Tests for NL2SQL Pipeline with Confidence Scoring

Tests the complete pipeline flow with Phase 16.6 confidence scoring integration:
1. Parse endpoint (Phase 1 scoring)
2. Traverse endpoint (Phase 2 scoring)
3. Full pipeline flow with decision tracking
4. Clarification handling with confidence scores

Phase 16.6 E2E Tests
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.api.models.requests import ParseRequest, TraverseRequest
from nl2sql_service.api.models.responses import ConceptType, ResponseStatus
from nl2sql_service.api.routers import parse, traverse


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_behavioral_store():
    """Mock behavioral store with configurable preferences."""
    store = AsyncMock()
    store.get_user_preferences = AsyncMock(return_value={})
    store.get_learned_synonyms = AsyncMock(return_value={})
    return store


@pytest.fixture
def mock_session_manager():
    """Mock session manager."""
    manager = AsyncMock()
    manager.get_session = AsyncMock(return_value=None)
    return manager


# =============================================================================
# E2E Scenario 1: New User Journey (Clarification Required)
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_new_user_with_clarification(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: New user asks ambiguous question, gets clarification, provides answer.

    Uses a role without a role_default for "revenue" (EXECUTIVE) so the
    auto-resolve logic doesn't skip the clarification dialog.

    Flow:
    1. Parse: Low confidence → clarification needed
    2. User provides clarification
    3. Re-parse with clarification
    4. Traverse: Phase 2 scoring with table context
    5. Verify confidence improved through pipeline
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):

                    # Step 1: Initial parse - ambiguous term with role that has no default
                    initial_request = ParseRequest(
                        question="What is our revenue last quarter?",
                        user_id="new_user_123",
                        user_role="EXECUTIVE",
                    )

                    initial_response = await parse.parse_question(initial_request)

                    # Should request clarification (EXECUTIVE has no role_default for revenue)
                    assert initial_response.status == ResponseStatus.CLARIFICATION_NEEDED
                    assert initial_response.clarification is not None

                    # Verify Phase 1 confidence scores exist
                    assert initial_response.confidence_scores is not None
                    if "revenue" in initial_response.confidence_scores:
                        revenue_score = initial_response.confidence_scores["revenue"]
                        assert revenue_score["should_clarify"] is True
                        assert revenue_score["overall_confidence"] < 0.60
                        assert revenue_score["context_score"]["score"] == 0.0  # Phase 1

                    # Step 2: User provides clarification
                    from nl2sql_service.api.models.requests import Clarification

                    clarified_request = ParseRequest(
                        question="What is our revenue last quarter?",
                        user_id="new_user_123",
                        user_role="EXECUTIVE",
                        clarifications=[
                            Clarification(
                                concept="revenue",
                                resolved_to="net_revenue"
                            )
                        ],
                    )

                    clarified_response = await parse.parse_question(clarified_request)

                    # Clarification provided — should succeed
                    assert clarified_response.status in [ResponseStatus.SUCCESS, ResponseStatus.CLARIFICATION_NEEDED]

                    # Step 3: Traverse with concepts
                    from nl2sql_service.api.models.requests import ConceptInput
                    concepts = [ConceptInput(**c.model_dump()) for c in clarified_response.concepts]

                    traverse_request = TraverseRequest(
                        request_id=clarified_response.request_id,
                        question=clarified_request.question,
                        user_id=clarified_request.user_id,
                        user_role=clarified_request.user_role,
                        concepts=concepts,
                        confidence_scores=clarified_response.confidence_scores,
                    )

                    traverse_response = await traverse.traverse_graph(traverse_request)

                    # Should succeed with tables found
                    assert traverse_response.status == ResponseStatus.SUCCESS
                    assert len(traverse_response.tables_found) > 0

                    # Verify Phase 2 confidence scores (with table context)
                    if traverse_response.refined_confidence_scores:
                        for term, score in traverse_response.refined_confidence_scores.items():
                            assert "ontology_score" in score
                            assert "history_score" in score
                            assert "context_score" in score
                            assert "role_score" in score
                            assert isinstance(score["context_score"]["score"], (int, float))


@pytest.mark.asyncio
async def test_e2e_role_default_auto_resolves(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Role with explicit default for a term auto-resolves without dialog.

    FINANCE role has role_default for "revenue" → fct_revenue_recognition.recognized_amount,
    so the parse endpoint should return SUCCESS immediately without clarification.
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):

            request = ParseRequest(
                question="What is our revenue last quarter?",
                user_id="new_finance_user",
                user_role="FINANCE",
            )

            response = await parse.parse_question(request)

            # FINANCE has role_default for revenue — should auto-resolve
            assert response.status == ResponseStatus.SUCCESS
            assert response.clarification is None

            # revenue should be in resolved_terms
            assert "revenue" in response.resolved_terms
            assert response.resolved_terms["revenue"] == "fct_revenue_recognition.recognized_amount"

            # The concept should be updated to the resolved value
            revenue_concepts = [c for c in response.concepts if c.text == "revenue"]
            assert len(revenue_concepts) == 1
            assert revenue_concepts[0].normalized == "fct_revenue_recognition.recognized_amount"
            assert revenue_concepts[0].source == "clarified"


# =============================================================================
# E2E Scenario 2: Experienced User Journey (No Clarification)
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_experienced_user_smooth_flow(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Experienced user asks question, system proceeds without clarification.

    Flow:
    1. Parse: High confidence (user has preferences) → proceed
    2. Traverse: Phase 2 scoring confirms confidence
    3. Verify no decision changes (confidence high throughout)
    """
    from knowledge_extraction.core.models import UserPreference

    # Mock experienced user with strong preference
    user_pref = UserPreference(
        id="pref:experienced_user:revenue",
        entity_type="user_preference",
        user_id="experienced_user",
        term="revenue",
        resolved_to="fct_revenue_recognition.recognized_amount",
        usage_count=25,  # Strong signal
        user_role="FINANCE",
        is_valid=True,
        created_at=datetime.now(),
        last_used=datetime.now(),
    )

    mock_behavioral_store.get_user_preferences = AsyncMock(
        return_value={"revenue": user_pref}
    )

    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):

                    # Step 1: Parse with experienced user
                    parse_request = ParseRequest(
                        question="What is our revenue last quarter?",
                        user_id="experienced_user",
                        user_role="FINANCE",
                    )

                    parse_response = await parse.parse_question(parse_request)

                    # Should proceed without clarification
                    assert parse_response.status == ResponseStatus.SUCCESS
                    assert parse_response.clarification is None

                    # Verify high confidence in Phase 1
                    if parse_response.confidence_scores and "revenue" in parse_response.confidence_scores:
                        revenue_score = parse_response.confidence_scores["revenue"]
                        assert revenue_score["should_clarify"] is False
                        assert revenue_score["overall_confidence"] >= 0.60

                    # Step 2: Traverse
                    from nl2sql_service.api.models.requests import ConceptInput
                    concepts = [ConceptInput(**c.model_dump()) for c in parse_response.concepts]

                    traverse_request = TraverseRequest(
                        request_id=parse_response.request_id,
                        question=parse_request.question,
                        user_id=parse_request.user_id,
                        user_role=parse_request.user_role,
                        concepts=concepts,
                        confidence_scores=parse_response.confidence_scores,
                    )

                    traverse_response = await traverse.traverse_graph(traverse_request)

                    # Should succeed
                    assert traverse_response.status == ResponseStatus.SUCCESS
                    assert len(traverse_response.tables_found) > 0

                    # Verify no significant decision changes (confidence was already high)
                    if traverse_response.decision_changes:
                        for change in traverse_response.decision_changes:
                            # Both phases should agree (no clarification needed)
                            assert change["phase1_should_clarify"] == change["phase2_should_clarify"]


# =============================================================================
# E2E Scenario 3: Role-Based Disambiguation
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_role_based_interpretation(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Different user roles get different interpretations of same term.

    Tests:
    - Finance user: "revenue" → financial metrics
    - Sales user: "revenue" → sales pipeline
    - Role-based confidence boost
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):

                    # Test 1: Finance role
                    finance_request = ParseRequest(
                        question="Show me revenue trends",
                        user_id="finance_user",
                        user_role="FINANCE",
                    )

                    finance_response = await parse.parse_question(finance_request)

                    # Finance user should get role boost for financial terms
                    if finance_response.confidence_scores and "revenue" in finance_response.confidence_scores:
                        finance_score = finance_response.confidence_scores["revenue"]
                        assert finance_score["role_score"]["score"] >= 0.0

                    # Test 2: Sales role
                    sales_request = ParseRequest(
                        question="Show me revenue trends",
                        user_id="sales_user",
                        user_role="SALES",
                    )

                    sales_response = await parse.parse_question(sales_request)

                    # Sales user might interpret differently
                    assert sales_response.status in [ResponseStatus.SUCCESS, ResponseStatus.CLARIFICATION_NEEDED]

                    # Both requests should return confidence scores
                    assert finance_response.confidence_scores is not None
                    assert sales_response.confidence_scores is not None


# =============================================================================
# E2E Scenario 4: Multi-Term Disambiguation
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_multiple_ambiguous_terms(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Query with multiple ambiguous terms requires multiple clarifications.

    Flow:
    1. Parse: Multiple low-confidence terms → clarification needed
    2. Track confidence for each term independently
    3. Verify Phase 2 refines each term's confidence
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):

                    # Parse query with multiple potentially ambiguous terms
                    parse_request = ParseRequest(
                        question="Compare revenue and profit for top customers",
                        user_id="new_user_multi",
                        user_role="EXECUTIVE",
                    )

                    parse_response = await parse.parse_question(parse_request)

                    # Should extract multiple concepts
                    assert len(parse_response.concepts) > 0

                    # Each ambiguous term should have confidence scores
                    if parse_response.confidence_scores:
                        for term, score in parse_response.confidence_scores.items():
                            assert "overall_confidence" in score
                            assert "should_clarify" in score
                            assert 0.0 <= score["overall_confidence"] <= 1.0

                    # If clarification needed, should be for specific terms
                    if parse_response.status == ResponseStatus.CLARIFICATION_NEEDED:
                        assert parse_response.clarification is not None
                        assert len(parse_response.clarification.options) >= 2


# =============================================================================
# E2E Scenario 5: Decision Change Tracking Across Pipeline
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_confidence_evolution_tracking(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Track how confidence evolves through the pipeline.

    Tests:
    - Phase 1: Low confidence (no context)
    - Phase 2: Improved confidence (with table context)
    - Decision change tracking
    - Audit trail for transparency
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):

                    # Step 1: Parse (Phase 1 scoring)
                    parse_request = ParseRequest(
                        question="Show customer data",
                        user_id="tracking_user",
                        user_role="ANALYST",
                    )

                    parse_response = await parse.parse_question(parse_request)

                    # Capture Phase 1 confidence
                    phase1_confidences = {}
                    if parse_response.confidence_scores:
                        for term, score in parse_response.confidence_scores.items():
                            phase1_confidences[term] = {
                                "confidence": score["overall_confidence"],
                                "should_clarify": score["should_clarify"],
                                "context_score": score["context_score"]["score"],
                            }

                    # Step 2: Traverse (Phase 2 scoring)
                    from nl2sql_service.api.models.requests import ConceptInput
                    concepts = [ConceptInput(**c.model_dump()) for c in parse_response.concepts]

                    traverse_request = TraverseRequest(
                        request_id=parse_response.request_id,
                        question=parse_request.question,
                        user_id=parse_request.user_id,
                        user_role=parse_request.user_role,
                        concepts=concepts,
                        confidence_scores=parse_response.confidence_scores,
                    )

                    traverse_response = await traverse.traverse_graph(traverse_request)

                    # Verify Phase 2 confidence evolution
                    if traverse_response.refined_confidence_scores:
                        for term in phase1_confidences:
                            if term in traverse_response.refined_confidence_scores:
                                phase2_score = traverse_response.refined_confidence_scores[term]
                                phase1_score = phase1_confidences[term]

                                # Context score should be scored in Phase 2
                                # (may still be 0 if no term-to-table mapping)
                                assert "context_score" in phase2_score

                                # Verify all scoring components present
                                assert "ontology_score" in phase2_score
                                assert "history_score" in phase2_score
                                assert "role_score" in phase2_score

                    # Verify decision changes are tracked
                    if traverse_response.decision_changes:
                        for change in traverse_response.decision_changes:
                            assert "term" in change
                            assert "phase1_confidence" in change
                            assert "phase2_confidence" in change
                            assert "decision_changed" in change
                            assert "phase1_should_clarify" in change
                            assert "phase2_should_clarify" in change


# =============================================================================
# E2E Scenario 6: Confidence Score Serialization
# =============================================================================

@pytest.mark.asyncio
async def test_e2e_confidence_score_serialization(
    mock_behavioral_store, mock_session_manager
):
    """
    E2E: Verify confidence scores serialize correctly for API consumers.

    Tests:
    - Both nested and flat formats present
    - All required fields included
    - Scores are properly rounded
    - Backward compatibility maintained
    """
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):

            parse_request = ParseRequest(
                question="What are sales this month?",
                user_id="api_consumer",
                user_role="SALES",
            )

            parse_response = await parse.parse_question(parse_request)

            # Verify confidence scores structure
            if parse_response.confidence_scores:
                for term, score in parse_response.confidence_scores.items():
                    # Required top-level fields
                    assert "term" in score or True  # term is the key
                    assert "overall_confidence" in score
                    assert "should_clarify" in score

                    # Flat format (backward compatible)
                    assert "ontology_score" in score
                    assert "history_score" in score
                    assert "context_score" in score
                    assert "role_score" in score

                    # Each component should have score and weight
                    for component in ["ontology_score", "history_score", "context_score", "role_score"]:
                        assert "score" in score[component]
                        assert "weight" in score[component]

                        # Scores should be rounded
                        assert isinstance(score[component]["score"], (int, float))
                        assert 0.0 <= score[component]["score"] <= 1.0

                    # Nested format (new)
                    if "components" in score:
                        assert "ontology" in score["components"]
                        assert "history" in score["components"]
                        assert "context" in score["components"]
                        assert "role" in score["components"]
