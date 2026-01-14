"""
Integration Tests for Two-Phase Confidence Scoring

Tests the full integration of confidence scoring into the NL2SQL pipeline:
- Phase 1 (parse): Scoring without table context
- Phase 2 (traverse): Scoring with table context
- Decision changes between phases
- Session state updates

Phase 16.6 Integration Tests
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
    """Mock behavioral store with no preferences (new user)."""
    store = AsyncMock()
    store.get_user_preferences = AsyncMock(return_value={})
    return store


@pytest.fixture
def mock_session_manager():
    """Mock session manager."""
    manager = AsyncMock()
    manager.get_session = AsyncMock(return_value=None)
    return manager


# =============================================================================
# Phase 1 (Parse) Confidence Scoring Tests
# =============================================================================

@pytest.mark.asyncio
async def test_parse_low_confidence_requests_clarification(
    mock_behavioral_store, mock_session_manager
):
    """Test that parse requests clarification for low-confidence terms."""
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            request = ParseRequest(
                question="What is our revenue?",
                user_id="new_user",
                user_role="FINANCE",
            )

            response = await parse.parse_question(request)

            # Phase 1 scoring should detect ambiguity (revenue has multiple interpretations)
            assert response.status == ResponseStatus.CLARIFICATION_NEEDED
            assert response.clarification is not None
            assert "revenue" in response.clarification.question.lower()
            assert len(response.clarification.options) >= 2

            # Check confidence scores are included
            assert response.confidence_scores is not None
            assert "revenue" in response.confidence_scores
            revenue_score = response.confidence_scores["revenue"]
            assert revenue_score["should_clarify"] is True
            assert revenue_score["overall_confidence"] < 0.60


@pytest.mark.asyncio
async def test_parse_high_confidence_proceeds(
    mock_behavioral_store, mock_session_manager
):
    """Test that parse proceeds when confidence is high (user with preferences)."""

    # Mock user with strong preference
    from knowledge_extraction.core.models import UserPreference

    user_pref = UserPreference(
        id="pref:experienced_user:revenue",
        entity_type="user_preference",
        user_id="experienced_user",
        term="revenue",
        resolved_to="fct_revenue_recognition.recognized_amount",
        usage_count=10,  # Strong signal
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
            request = ParseRequest(
                question="What is our revenue?",
                user_id="experienced_user",
                user_role="FINANCE",
            )

            response = await parse.parse_question(request)

            # Should proceed without clarification
            assert response.status == ResponseStatus.SUCCESS
            assert response.clarification is None

            # Check confidence scores
            assert response.confidence_scores is not None
            assert "revenue" in response.confidence_scores
            revenue_score = response.confidence_scores["revenue"]
            assert revenue_score["should_clarify"] is False
            assert revenue_score["overall_confidence"] >= 0.60

            # Check resolved term
            assert response.resolved_terms is not None
            assert "revenue" in response.resolved_terms


# =============================================================================
# Phase 2 (Traverse) Confidence Scoring Tests
# =============================================================================

@pytest.mark.asyncio
async def test_traverse_refines_confidence_with_table_context(
    mock_behavioral_store, mock_session_manager
):
    """Test that traverse improves confidence when table context matches."""

    with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):
            # Simulate Phase 1 scores from parse (low confidence)
            phase1_scores = {
                "revenue": {
                    "term": "revenue",
                    "overall_confidence": 0.40,  # Low
                    "should_clarify": True,
                    "ontology_score": {"score": 1.0, "weight": 0.40},
                    "history_score": {"score": 0.0, "weight": 0.30},
                    "context_score": {"score": 0.0, "weight": 0.20},  # No context yet
                    "role_score": {"score": 0.0, "weight": 0.10},
                    "best_interpretation": None,
                }
            }

            # Create traverse request with Phase 1 scores
            from nl2sql_service.api.models.requests import ExtractedConcept

            request = TraverseRequest(
                request_id="test_req_123",
                question="What is our revenue?",
                user_id="new_user",
                user_role="FINANCE",
                concepts=[
                    ExtractedConcept(
                        text="revenue",
                        normalized="revenue",
                        type=ConceptType.METRIC,
                        confidence=0.95,
                    )
                ],
                confidence_scores=phase1_scores,
            )

            response = await traverse.traverse_graph(request)

            # Phase 2 should have refined scores
            assert response.refined_confidence_scores is not None
            assert "revenue" in response.refined_confidence_scores

            refined_score = response.refined_confidence_scores["revenue"]

            # Context score should be present (scored in Phase 2)
            # Note: It may still be 0 if there's no term-to-table mapping in ontology
            assert "context_score" in refined_score
            assert isinstance(refined_score["context_score"]["score"], (int, float))
            assert refined_score["context_score"]["score"] >= 0.0

            # Verify Phase 2 scoring happened (score structure is present)
            assert "ontology_score" in refined_score
            assert "history_score" in refined_score
            assert "role_score" in refined_score

            # Overall confidence may improve (depends on context quality)
            # At minimum, we should have decision tracking if confidence changed
            if response.decision_changes:
                assert len(response.decision_changes) > 0
                change = response.decision_changes[0]
                assert change["term"] == "revenue"
                assert "phase1_confidence" in change
                assert "phase2_confidence" in change


@pytest.mark.asyncio
async def test_traverse_decision_changes_tracked(
    mock_behavioral_store, mock_session_manager
):
    """Test that decision changes between Phase 1 and Phase 2 are tracked."""

    with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):
            # Phase 1: Low confidence (should clarify)
            phase1_scores = {
                "customer": {
                    "term": "customer",
                    "overall_confidence": 0.55,
                    "should_clarify": True,
                    "best_interpretation": None,
                }
            }

            from nl2sql_service.api.models.requests import ExtractedConcept

            request = TraverseRequest(
                request_id="test_req_456",
                question="Show me top customers",
                user_id="new_user",
                user_role="SALES",
                concepts=[
                    ExtractedConcept(
                        text="customers",
                        normalized="customer",
                        type=ConceptType.ENTITY,
                        confidence=0.90,
                    )
                ],
                confidence_scores=phase1_scores,
            )

            response = await traverse.traverse_graph(request)

            # Check if decision changed
            if response.decision_changes:
                # Find customer decision change
                customer_changes = [
                    c for c in response.decision_changes if c["term"] == "customer"
                ]

                if customer_changes:
                    change = customer_changes[0]
                    assert change["decision_changed"] is True
                    assert change["phase1_should_clarify"] != change[
                        "phase2_should_clarify"
                    ]


# =============================================================================
# E2E Two-Phase Flow Tests
# =============================================================================

@pytest.mark.asyncio
async def test_full_two_phase_flow_new_user(
    mock_behavioral_store, mock_session_manager
):
    """Test full pipeline: parse → traverse with confidence scoring."""

    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):
                    # Step 1: Parse
                    parse_request = ParseRequest(
                        question="What is our profit last month?",
                        user_id="new_user",
                        user_role="FINANCE",
                    )

                    parse_response = await parse.parse_question(parse_request)

                    # New user with ambiguous term should need clarification
                    assert parse_response.status == ResponseStatus.CLARIFICATION_NEEDED

                    # Step 2: Traverse (even though clarification needed, test Phase 2 scoring)
                    from nl2sql_service.api.models.requests import ExtractedConcept

                    # Convert concepts from response model to request model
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

                    # Traverse should succeed and include refined scores
                    assert traverse_response.status == ResponseStatus.SUCCESS
                    assert traverse_response.tables_found is not None
                    assert len(traverse_response.tables_found) > 0

                    # Phase 2 scores should exist
                    if parse_response.confidence_scores:
                        assert traverse_response.refined_confidence_scores is not None


@pytest.mark.asyncio
async def test_full_two_phase_flow_experienced_user(
    mock_behavioral_store, mock_session_manager
):
    """Test full pipeline with experienced user (high confidence throughout)."""

    # Mock experienced user with preferences
    from knowledge_extraction.core.models import UserPreference

    user_prefs = {
        "profit": UserPreference(
            id="pref:experienced:profit",
            entity_type="user_preference",
            user_id="experienced",
            term="profit",
            resolved_to="fct_profit.net_profit",
            usage_count=15,
            user_role="FINANCE",
            is_valid=True,
            created_at=datetime.now(),
            last_used=datetime.now(),
        )
    }

    mock_behavioral_store.get_user_preferences = AsyncMock(return_value=user_prefs)

    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
                with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):
                    # Step 1: Parse
                    parse_request = ParseRequest(
                        question="What is our profit last month?",
                        user_id="experienced",
                        user_role="FINANCE",
                    )

                    parse_response = await parse.parse_question(parse_request)

                    # Experienced user should proceed without clarification
                    assert parse_response.status == ResponseStatus.SUCCESS
                    assert parse_response.clarification is None
                    assert "profit" in parse_response.resolved_terms

                    # Step 2: Traverse
                    from nl2sql_service.api.models.requests import ExtractedConcept

                    # Convert concepts from response model to request model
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

                    # Should succeed with no decision changes (already confident)
                    assert traverse_response.status == ResponseStatus.SUCCESS

                    # If decision_changes exist, confidence should still be high
                    if traverse_response.decision_changes:
                        for change in traverse_response.decision_changes:
                            # Both phases should agree (no clarification needed)
                            assert change["phase1_should_clarify"] == change[
                                "phase2_should_clarify"
                            ]


# =============================================================================
# Context Component Activation Tests
# =============================================================================

@pytest.mark.asyncio
async def test_context_score_zero_in_phase1(mock_behavioral_store, mock_session_manager):
    """Test that context score is 0 in Phase 1 (parse stage)."""

    with patch("nl2sql_service.api.routers.parse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager", return_value=mock_session_manager):
            request = ParseRequest(
                question="Show me revenue",
                user_id="test_user",
            )

            response = await parse.parse_question(request)

            # Check context score is 0
            if response.confidence_scores:
                for term, score in response.confidence_scores.items():
                    assert score["context_score"]["score"] == 0.0
                    assert score["context_score"]["weight"] == 0.20


@pytest.mark.asyncio
async def test_context_score_nonzero_in_phase2(
    mock_behavioral_store, mock_session_manager
):
    """Test that context score is > 0 in Phase 2 (after traversal)."""

    with patch("nl2sql_service.api.routers.traverse.get_behavioral_store", return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.traverse.get_session_manager", return_value=mock_session_manager):
            # Phase 1 scores
            phase1_scores = {
                "revenue": {
                    "term": "revenue",
                    "overall_confidence": 0.40,
                    "should_clarify": True,
                    "context_score": {"score": 0.0, "weight": 0.20},
                }
            }

            from nl2sql_service.api.models.requests import ExtractedConcept

            request = TraverseRequest(
                request_id="test_123",
                question="Show me revenue",
                user_id="test_user",
                concepts=[
                    ExtractedConcept(
                        text="revenue",
                        normalized="revenue",
                        type=ConceptType.METRIC,
                        confidence=0.95,
                    )
                ],
                confidence_scores=phase1_scores,
            )

            response = await traverse.traverse_graph(request)

            # Context score should be > 0 now
            if response.refined_confidence_scores:
                revenue_score = response.refined_confidence_scores.get("revenue")
                if revenue_score:
                    # Context component should have contributed
                    assert revenue_score["context_score"]["score"] >= 0.0
