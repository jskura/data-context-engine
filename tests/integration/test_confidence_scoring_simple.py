"""
Simple Integration Tests for Confidence Scoring

Tests the confidence scoring system with a simplified ontology structure
to avoid incomplete ontology imports.
"""

import pytest
from datetime import datetime, timedelta
from tests.fixtures.confidence_scoring import (
    ConfidenceScorer,
    QueryContext,
    UserPreference,
)


# Fixtures


@pytest.fixture
def simple_ontology():
    """
    Create a simplified ontology for testing.

    Mimics the structure from Phase 16.1 but with simplified data.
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
                "synonyms": ["client", "account"],
                "interpretations": [
                    "dim_customers.customer_id",
                    "dim_accounts.account_id",
                ],
                "role_defaults": {
                    "SALES": "dim_accounts.account_id",
                    "OPERATIONS": "dim_customers.customer_id",
                },
            },
            "active": {
                "term": "active",
                "definition": "Currently engaged or operational",
                "synonyms": ["engaged", "current"],
                "interpretations": [
                    "last_30_days",
                    "has_subscription",
                    "last_90_days",
                ],
                "role_defaults": {
                    "PRODUCT": "last_30_days",
                    "SALES": "has_subscription",
                },
            },
            "quarter": {
                "term": "quarter",
                "definition": "3-month period",
                "synonyms": ["q", "qtr"],
                "interpretations": [
                    "fiscal_quarter",
                    "calendar_quarter",
                ],
                "role_defaults": {
                    "FINANCE": "fiscal_quarter",
                    "SALES": "calendar_quarter",
                },
            },
        }
    }


@pytest.fixture
def scorer(simple_ontology):
    """Create a ConfidenceScorer with simplified ontology."""
    return ConfidenceScorer(
        ontology=simple_ontology,
        preferences={},
        llm_client=None,
    )


# Test Cases - Revenue Disambiguation


def test_revenue_no_context_low_confidence(scorer):
    """
    Integration Test: User asks 'What was revenue?' with no context.
    Expected: Low confidence (0.40), should clarify.
    """
    context = QueryContext(
        query="What was revenue?",
        user_id="new_user",
    )

    result = scorer.score_term("revenue", context, threshold=0.60)

    # Only ontology signal (1.0 × 0.4 = 0.40)
    assert result.overall_confidence == 0.40
    assert result.should_clarify is True
    assert result.best_interpretation is None


def test_revenue_finance_role(scorer):
    """
    Integration Test: Finance user asks 'What was revenue?'
    Expected: Role adds signal but still below threshold.
    """
    context = QueryContext(
        query="What was revenue?",
        user_id="finance_user",
        user_role="FINANCE",
    )

    result = scorer.score_term("revenue", context)

    # Ontology: 1.0 × 0.4 = 0.40
    # Role: 0.75 × 0.1 = 0.075
    # Total: 0.48 (rounded)
    assert result.overall_confidence == 0.48
    assert result.should_clarify is True
    assert result.role_score.score == 0.75


def test_revenue_with_user_preference_high_confidence(scorer):
    """
    Integration Test: User has preference, high confidence.
    Expected: Proceed with user's preferred interpretation.
    """
    # Store preference
    scorer.history_scorer.store_preference(
        user_id="analyst_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
        user_role="FINANCE",
    )

    context = QueryContext(
        query="What was revenue?",
        user_id="analyst_001",
        user_role="FINANCE",
    )

    result = scorer.score_term("revenue", context)

    # Should exceed 0.60 threshold
    assert result.overall_confidence >= 0.60
    assert result.should_clarify is False
    assert result.best_interpretation == "fct_net_revenue.net_amount"
    assert "preference" in result.explanation.lower()


def test_revenue_with_table_context(scorer):
    """
    Integration Test: Query references specific table.
    Expected: Context signal helps (0.48 total).
    """
    context = QueryContext(
        query="Show revenue from fct_mrr",
        user_id="user_001",
        referenced_tables=["fct_mrr"],
    )

    result = scorer.score_term("revenue", context)

    # Ontology: 0.40, Context: 0.08
    assert result.overall_confidence == 0.48
    assert result.should_clarify is True
    assert result.context_score.score == 0.40  # Table signal


def test_revenue_all_signals_very_high_confidence(scorer):
    """
    Integration Test: All signals present.
    Expected: Very high confidence (>0.80), proceed.
    """
    # Setup: frequent user preference
    for _ in range(6):
        scorer.history_scorer.store_preference(
            user_id="power_user",
            term="revenue",
            resolved_to="fct_revenue_recognition.recognized_amount",
            user_role="FINANCE",
        )

    context = QueryContext(
        query="What was revenue last quarter?",
        user_id="power_user",
        user_role="FINANCE",
        referenced_tables=["fct_revenue_recognition"],
        previous_queries=["Show recognized revenue trends"],
    )

    result = scorer.score_term("revenue", context)

    # Should have very high confidence
    assert result.overall_confidence >= 0.80
    assert result.should_clarify is False
    assert result.best_interpretation == "fct_revenue_recognition.recognized_amount"


# Test Cases - Synonym Resolution


def test_synonym_sales_to_revenue(scorer):
    """
    Integration Test: 'sales' is synonym of 'revenue'.
    Expected: Synonym match (0.95 × 0.4 = 0.38).
    """
    context = QueryContext(
        query="Show me sales",
        user_id="user_001",
    )

    result = scorer.score_term("sales", context)

    assert result.ontology_score.score == 0.95  # Synonym match
    assert result.ontology_score.details["best_match"] == "revenue"
    assert result.overall_confidence == 0.38  # 0.95 × 0.4


# Test Cases - Multiple Terms


def test_multiple_ambiguous_terms(scorer):
    """
    Integration Test: Query with multiple terms.
    Expected: All terms scored independently.
    """
    context = QueryContext(
        query="Show revenue and customers by quarter",
        user_id="user_001",
    )

    results = scorer.score_multiple_terms(["revenue", "customer", "quarter"], context)

    assert len(results) == 3
    assert all(r.should_clarify for r in results.values())  # All need clarification
    # All should have at least ontology signal (0.40)
    assert all(r.overall_confidence >= 0.40 for r in results.values())


# Test Cases - Preference Memory


def test_preference_invalidation(scorer):
    """
    Integration Test: Preference invalidation after correction.
    Expected: History score drops to 0.
    """
    # Store and then invalidate
    scorer.history_scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_revenue.gross_amount",
    )

    scorer.history_scorer.invalidate_preference("user_001", "revenue")

    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
    )

    result = scorer.score_term("revenue", context)

    assert result.history_score.score == 0.0
    assert result.history_score.details["is_valid"] is False


def test_preference_usage_boost(scorer):
    """
    Integration Test: Repeated usage increases confidence.
    Expected: History score increases with usage.
    """
    # Use once
    scorer.history_scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
    )

    context = QueryContext(query="Show revenue", user_id="user_001")
    result1 = scorer.score_term("revenue", context)

    # Use 5 more times
    for _ in range(5):
        scorer.history_scorer.store_preference(
            user_id="user_001",
            term="revenue",
            resolved_to="fct_net_revenue.net_amount",
        )

    result2 = scorer.score_term("revenue", context)

    assert result2.history_score.score > result1.history_score.score
    assert result2.history_score.details["usage_count"] == 6


# Test Cases - Role Conflicts


def test_role_conflicts_finance_vs_sales(scorer):
    """
    Integration Test: Different roles want different interpretations.
    Expected: Role scorer provides different signals.
    """
    # Finance user
    finance_context = QueryContext(
        query="Show revenue",
        user_role="FINANCE",
    )
    finance_result = scorer.score_term("revenue", finance_context)

    # Sales user
    sales_context = QueryContext(
        query="Show revenue",
        user_role="SALES",
    )
    sales_result = scorer.score_term("revenue", sales_context)

    # Both should have role signals but different interpretations
    assert finance_result.role_score.score == 0.75
    assert sales_result.role_score.score == 0.75

    # Different default interpretations
    assert "recognized" in finance_result.role_score.explanation.lower()
    assert "arr" in sales_result.role_score.explanation.lower()


# Test Cases - Threshold Variations


@pytest.mark.parametrize("threshold,expected_clarify", [
    (0.80, True),   # Strict: 0.40 < 0.80
    (0.60, True),   # Balanced: 0.40 < 0.60
    (0.40, False),  # Relaxed: 0.40 == 0.40 (at threshold, proceed)
    (0.30, False),  # Very relaxed: 0.40 > 0.30
])
def test_threshold_variations(scorer, threshold, expected_clarify):
    """
    Integration Test: Different thresholds change clarification decision.
    Expected: Same confidence, different should_clarify based on threshold.
    """
    context = QueryContext(query="Show revenue")
    result = scorer.score_term("revenue", context, threshold=threshold)

    assert result.overall_confidence == 0.40  # Always the same
    assert result.should_clarify == expected_clarify


# Test Cases - Component Breakdown


def test_component_weights_sum_correctly(scorer):
    """
    Integration Test: Component weighted scores sum to overall confidence.
    Expected: No floating point errors, correct weighted sum.
    """
    # Setup with all signals
    scorer.history_scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
    )

    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
        user_role="FINANCE",
        referenced_tables=["fct_net_revenue"],
    )

    result = scorer.score_term("revenue", context)

    # Verify weights
    assert result.ontology_score.weight == 0.4
    assert result.history_score.weight == 0.3
    assert result.context_score.weight == 0.2
    assert result.role_score.weight == 0.1

    # Verify weighted sum
    weighted_sum = (
        result.ontology_score.weighted_score +
        result.history_score.weighted_score +
        result.context_score.weighted_score +
        result.role_score.weighted_score
    )

    assert abs(weighted_sum - result.overall_confidence) < 0.01  # Allow small FP error


# Test Cases - Serialization


def test_to_dict_serialization(scorer):
    """
    Integration Test: ConfidenceScore can be serialized to dict.
    Expected: All fields present and properly formatted.
    """
    context = QueryContext(query="Show revenue", user_role="FINANCE")
    result = scorer.score_term("revenue", context)

    result_dict = result.to_dict()

    # Verify structure
    assert "term" in result_dict
    assert "overall_confidence" in result_dict
    assert "should_clarify" in result_dict
    assert "components" in result_dict
    assert "ontology" in result_dict["components"]
    assert "history" in result_dict["components"]
    assert "context" in result_dict["components"]
    assert "role" in result_dict["components"]

    # Verify types
    assert isinstance(result_dict["overall_confidence"], (int, float))
    assert isinstance(result_dict["should_clarify"], bool)


# Summary Test


def test_integration_summary(scorer):
    """
    Integration Test: Generate summary statistics.
    Expected: Comprehensive test of system behavior.
    """
    test_cases = [
        # (term, user_role, expected_confidence_range)
        ("revenue", None, (0.40, 0.40)),  # Only ontology
        ("revenue", "FINANCE", (0.48, 0.48)),  # + role (rounded)
        ("customer", "SALES", (0.48, 0.48)),  # + role (rounded)
        ("quarter", None, (0.40, 0.40)),  # Only ontology
    ]

    results = {}
    for term, role, expected_range in test_cases:
        context = QueryContext(query=f"Show {term}", user_role=role)
        result = scorer.score_term(term, context)
        results[f"{term}_{role}"] = result

        # Verify expected range
        assert expected_range[0] <= result.overall_confidence <= expected_range[1]

    # All should need clarification without user preferences
    assert all(r.should_clarify for r in results.values())
