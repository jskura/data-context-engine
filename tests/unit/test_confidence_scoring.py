"""
Unit Tests for Confidence Scoring System

Tests all 4 component scorers and the main confidence scorer.
"""

import pytest
from datetime import datetime, timedelta
from tests.fixtures.confidence_scoring import (
    ConfidenceScorer,
    OntologyMatchScorer,
    UserHistoryScorer,
    ContextualFitScorer,
    RoleDefaultScorer,
    QueryContext,
    UserPreference,
    MatchType,
)


# Fixtures

@pytest.fixture
def sample_ontology():
    """Sample ontology for testing."""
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
                "definition": "Business or individual who purchases products/services",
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
        }
    }


@pytest.fixture
def sample_preferences():
    """Sample user preferences for testing."""
    now = datetime.now().isoformat()
    month_ago = (datetime.now() - timedelta(days=30)).isoformat()

    return {
        "user_001": {
            "revenue": UserPreference(
                user_id="user_001",
                term="revenue",
                resolved_to="fct_net_revenue.net_amount",
                created_at=month_ago,
                last_used=now,
                usage_count=5,
                confidence=0.92,
                is_valid=True,
                role_at_creation="FINANCE",
            ),
            "customer": UserPreference(
                user_id="user_001",
                term="customer",
                resolved_to="dim_customers.customer_id",
                created_at=month_ago,
                last_used=month_ago,
                usage_count=1,
                confidence=0.85,
                is_valid=True,
            ),
        },
        "user_002": {
            "revenue": UserPreference(
                user_id="user_002",
                term="revenue",
                resolved_to="fct_arr.arr_value",
                created_at=month_ago,
                last_used=month_ago,
                usage_count=10,
                confidence=0.95,
                is_valid=False,  # Invalidated
                role_at_creation="SALES",
            ),
        },
    }


# Ontology Scorer Tests


def test_ontology_exact_match(sample_ontology):
    """Test exact term match in ontology."""
    scorer = OntologyMatchScorer(sample_ontology)
    context = QueryContext(query="What is revenue?")

    result = scorer.score("revenue", context)

    assert result.score == 1.0
    assert result.details["match_type"] == MatchType.EXACT.value
    assert result.details["best_match"] == "revenue"
    assert len(result.details["interpretations"]) == 5


def test_ontology_synonym_match(sample_ontology):
    """Test synonym matching."""
    scorer = OntologyMatchScorer(sample_ontology)
    context = QueryContext(query="What are sales?")

    result = scorer.score("sales", context)  # Synonym of "revenue"

    assert result.score == 0.95
    assert result.details["match_type"] == MatchType.SYNONYM.value
    assert result.details["best_match"] == "revenue"


def test_ontology_stemmed_match(sample_ontology):
    """Test stemming/lemmatization."""
    scorer = OntologyMatchScorer(sample_ontology)
    context = QueryContext(query="Who are our customers?")

    result = scorer.score("customers", context)  # Plural form

    # Should match via fuzzy/stemmed logic
    assert result.score >= 0.80  # High confidence match
    assert result.details["best_match"] == "customer"


def test_ontology_no_match(sample_ontology):
    """Test no match found."""
    scorer = OntologyMatchScorer(sample_ontology)
    context = QueryContext(query="What is foobar?")

    result = scorer.score("foobar", context)

    assert result.score == 0.0
    assert result.details["match_type"] == MatchType.NO_MATCH.value
    assert result.details["best_match"] is None


def test_ontology_find_all_matches(sample_ontology):
    """Test finding all possible matches."""
    scorer = OntologyMatchScorer(sample_ontology)
    context = QueryContext(query="revenue")

    matches = scorer.find_all_matches("revenue", context)

    assert len(matches) > 0
    assert matches[0].confidence == 1.0  # Exact match first
    assert matches[0].match_type == MatchType.EXACT


# History Scorer Tests


def test_history_with_preference(sample_preferences):
    """Test scoring with user preference."""
    scorer = UserHistoryScorer(sample_preferences)
    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
        user_role="FINANCE",
    )

    result = scorer.score("revenue", context)

    assert result.score > 0.80  # High confidence
    assert result.details["has_preference"] is True
    assert result.details["is_valid"] is True
    assert result.details["resolved_to"] == "fct_net_revenue.net_amount"
    assert result.details["usage_count"] == 5


def test_history_without_preference(sample_preferences):
    """Test scoring without user preference."""
    scorer = UserHistoryScorer(sample_preferences)
    context = QueryContext(
        query="Show revenue",
        user_id="user_003",  # No preferences
    )

    result = scorer.score("revenue", context)

    assert result.score == 0.0
    assert result.details["has_preference"] is False


def test_history_invalidated_preference(sample_preferences):
    """Test scoring with invalidated preference."""
    scorer = UserHistoryScorer(sample_preferences)
    context = QueryContext(
        query="Show revenue",
        user_id="user_002",
    )

    result = scorer.score("revenue", context)

    assert result.score == 0.0
    assert result.details["has_preference"] is True
    assert result.details["is_valid"] is False


def test_history_store_preference():
    """Test storing a new preference."""
    scorer = UserHistoryScorer()

    scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
        user_role="FINANCE",
    )

    prefs = scorer.get_all_preferences("user_001")
    assert "revenue" in prefs
    assert prefs["revenue"].resolved_to == "fct_net_revenue.net_amount"
    assert prefs["revenue"].usage_count == 1


def test_history_update_preference():
    """Test updating existing preference (increment usage)."""
    scorer = UserHistoryScorer()

    # Store initial preference
    scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
    )

    # Use same preference again
    scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
    )

    prefs = scorer.get_all_preferences("user_001")
    assert prefs["revenue"].usage_count == 2


def test_history_invalidate_preference():
    """Test invalidating a preference."""
    scorer = UserHistoryScorer()

    scorer.store_preference(
        user_id="user_001",
        term="revenue",
        resolved_to="fct_net_revenue.net_amount",
    )

    scorer.invalidate_preference("user_001", "revenue")

    prefs = scorer.get_all_preferences("user_001")
    assert prefs["revenue"].is_valid is False


# Context Scorer Tests


def test_context_with_table_reference(sample_ontology):
    """Test context scoring with table reference."""
    scorer = ContextualFitScorer(sample_ontology)
    context = QueryContext(
        query="Show revenue from fct_mrr",
        referenced_tables=["fct_mrr"],
    )

    result = scorer.score("revenue", context)

    assert result.score > 0.0  # Should have some signal
    assert ("fct_mrr" in result.explanation or "table" in result.explanation.lower())


def test_context_without_clues(sample_ontology):
    """Test context scoring without clues."""
    scorer = ContextualFitScorer(sample_ontology)
    context = QueryContext(
        query="Show revenue",
        referenced_tables=[],
        active_filters={},
        previous_queries=[],
    )

    result = scorer.score("revenue", context)

    assert result.score == 0.0
    assert "no contextual clues" in result.explanation.lower()


def test_context_find_related_terms(sample_ontology):
    """Test finding related terms."""
    scorer = ContextualFitScorer(sample_ontology)
    context = QueryContext(query="revenue")

    related = scorer.find_related_terms("revenue", context)

    assert isinstance(related, list)


# Role Scorer Tests


def test_role_with_explicit_default(sample_ontology):
    """Test role scoring with explicit default."""
    scorer = RoleDefaultScorer(sample_ontology)
    context = QueryContext(
        query="Show revenue",
        user_role="FINANCE",
    )

    result = scorer.score("revenue", context)

    assert result.score == 0.75
    assert result.details["has_default"] is True
    assert result.details["default_interpretation"] == "fct_revenue_recognition.recognized_amount"
    assert "FINANCE" in result.explanation


def test_role_without_default(sample_ontology):
    """Test role scoring without default."""
    scorer = RoleDefaultScorer(sample_ontology)
    context = QueryContext(
        query="Show foobar",
        user_role="FINANCE",
    )

    result = scorer.score("foobar", context)

    assert result.score == 0.0
    assert result.details["has_default"] is False


def test_role_without_role_info(sample_ontology):
    """Test role scoring without role information."""
    scorer = RoleDefaultScorer(sample_ontology)
    context = QueryContext(
        query="Show revenue",
        user_role=None,
    )

    result = scorer.score("revenue", context)

    assert result.score == 0.0
    assert result.details["has_role"] is False


def test_role_get_defaults(sample_ontology):
    """Test getting all defaults for a role."""
    scorer = RoleDefaultScorer(sample_ontology)

    defaults = scorer.get_role_defaults("FINANCE")

    assert "revenue" in defaults
    assert defaults["revenue"] == "fct_revenue_recognition.recognized_amount"


def test_role_get_all_roles(sample_ontology):
    """Test getting all roles."""
    scorer = RoleDefaultScorer(sample_ontology)

    roles = scorer.get_all_roles()

    assert "FINANCE" in roles
    assert "SALES" in roles
    assert "PRODUCT" in roles


# Main Scorer Tests


def test_main_scorer_high_confidence(sample_ontology, sample_preferences):
    """Test main scorer with high confidence scenario."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="What was revenue last quarter?",
        user_id="user_001",
        user_role="FINANCE",
        referenced_tables=["fct_net_revenue"],
    )

    result = scorer.score_term("revenue", context, threshold=0.60)

    # Should have high confidence due to:
    # - Exact ontology match (1.0 × 0.4 = 0.40)
    # - User preference (>0.80 × 0.3 = >0.24)
    # - Table context (0.40 × 0.2 = 0.08)
    # - Role default (0.75 × 0.1 = 0.075)
    # Total: > 0.75

    assert result.overall_confidence >= 0.60
    assert result.should_clarify is False
    assert result.best_interpretation is not None


def test_main_scorer_low_confidence(sample_ontology):
    """Test main scorer with low confidence scenario."""
    scorer = ConfidenceScorer(sample_ontology, preferences={}, llm_client=None)

    context = QueryContext(
        query="Show revenue",
        user_id="new_user",
        user_role=None,
        referenced_tables=[],
    )

    result = scorer.score_term("revenue", context, threshold=0.60)

    # Should have low confidence due to:
    # - Exact ontology match (1.0 × 0.4 = 0.40)
    # - No user preference (0.0 × 0.3 = 0.0)
    # - No context (0.0 × 0.2 = 0.0)
    # - No role (0.0 × 0.1 = 0.0)
    # Total: 0.40

    assert result.overall_confidence < 0.60
    assert result.should_clarify is True
    assert result.best_interpretation is None


def test_main_scorer_multiple_terms(sample_ontology, sample_preferences):
    """Test scoring multiple terms."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="Show revenue and customers",
        user_id="user_001",
        user_role="FINANCE",
    )

    results = scorer.score_multiple_terms(["revenue", "customer"], context)

    assert "revenue" in results
    assert "customer" in results
    assert isinstance(results["revenue"].overall_confidence, float)
    assert isinstance(results["customer"].overall_confidence, float)


def test_main_scorer_component_breakdown(sample_ontology, sample_preferences):
    """Test component score breakdown."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
        user_role="FINANCE",
    )

    result = scorer.score_term("revenue", context)

    # Verify all components present
    assert result.ontology_score is not None
    assert result.history_score is not None
    assert result.context_score is not None
    assert result.role_score is not None

    # Verify weights are correct
    assert result.ontology_score.weight == 0.4
    assert result.history_score.weight == 0.3
    assert result.context_score.weight == 0.2
    assert result.role_score.weight == 0.1

    # Verify weighted scores sum to overall confidence
    weighted_sum = (
        result.ontology_score.weighted_score
        + result.history_score.weighted_score
        + result.context_score.weighted_score
        + result.role_score.weighted_score
    )

    assert abs(weighted_sum - result.overall_confidence) < 0.01  # Allow small floating point error


def test_main_scorer_to_dict(sample_ontology, sample_preferences):
    """Test serialization to dictionary."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
    )

    result = scorer.score_term("revenue", context)
    result_dict = result.to_dict()

    assert "term" in result_dict
    assert "overall_confidence" in result_dict
    assert "should_clarify" in result_dict
    assert "components" in result_dict
    assert "ontology" in result_dict["components"]
    assert "history" in result_dict["components"]
    assert "context" in result_dict["components"]
    assert "role" in result_dict["components"]


# Edge Cases


def test_empty_ontology():
    """Test with empty ontology."""
    scorer = ConfidenceScorer(ontology={}, preferences={}, llm_client=None)

    context = QueryContext(query="Show revenue")
    result = scorer.score_term("revenue", context)

    # Should handle gracefully
    assert result.overall_confidence >= 0.0
    assert result.should_clarify is True


def test_unknown_term(sample_ontology, sample_preferences):
    """Test with term not in ontology."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="Show foobar",
        user_id="user_001",
    )

    result = scorer.score_term("foobar", context)

    # Should return low confidence
    assert result.overall_confidence < 0.60
    assert result.should_clarify is True


def test_threshold_variations(sample_ontology, sample_preferences):
    """Test different threshold values."""
    scorer = ConfidenceScorer(sample_ontology, sample_preferences, llm_client=None)

    context = QueryContext(
        query="Show revenue",
        user_id="user_001",
        user_role="FINANCE",
    )

    # Strict threshold
    result_strict = scorer.score_term("revenue", context, threshold=0.80)

    # Balanced threshold
    result_balanced = scorer.score_term("revenue", context, threshold=0.60)

    # Relaxed threshold
    result_relaxed = scorer.score_term("revenue", context, threshold=0.40)

    # Same confidence, different clarification decisions
    assert result_strict.overall_confidence == result_balanced.overall_confidence
    assert result_balanced.overall_confidence == result_relaxed.overall_confidence

    # But clarification logic differs
    # (Actual results depend on confidence score)
