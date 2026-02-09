"""
Unit tests for Personalization Engine (Phase 21.5).

Tests cover:
- RoleType: enum parsing and validation
- UserProfile: creation, serialization, deserialization
- RoleRelevanceScore: score calculation
- RoleScorer: entity scoring by role
- UserPreferenceStore: user CRUD and preference tracking
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from knowledge_extraction.personalization.models import (
    RoleType,
    UserProfile,
    RoleRelevanceScore,
)
from knowledge_extraction.personalization.role_scorer import (
    RoleScorer,
    ROLE_NAME_PATTERNS,
    ROLE_DOMAIN_PATTERNS,
)
from knowledge_extraction.personalization.preferences import UserPreferenceStore


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock Neo4j storage adapter."""
    return MagicMock()


@pytest.fixture
def role_scorer(mock_storage):
    """Create a RoleScorer with mocked storage."""
    return RoleScorer(mock_storage)


@pytest.fixture
def pref_store(mock_storage):
    """Create a UserPreferenceStore with mocked storage."""
    return UserPreferenceStore(mock_storage)


# =============================================================================
# RoleType Tests
# =============================================================================

class TestRoleType:
    """Tests for RoleType enum."""

    def test_from_string_valid(self):
        """Valid role strings are parsed correctly."""
        assert RoleType.from_string("sales") == RoleType.SALES
        assert RoleType.from_string("MARKETING") == RoleType.MARKETING
        assert RoleType.from_string("Finance") == RoleType.FINANCE
        assert RoleType.from_string("engineering") == RoleType.ENGINEERING
        assert RoleType.from_string("data") == RoleType.DATA
        assert RoleType.from_string("Executive") == RoleType.EXECUTIVE

    def test_from_string_invalid(self):
        """Invalid role strings return None."""
        assert RoleType.from_string("unknown") is None
        assert RoleType.from_string("") is None
        assert RoleType.from_string("ceo") is None

    def test_enum_values(self):
        """Enum values are lowercase."""
        assert RoleType.SALES.value == "sales"
        assert RoleType.MARKETING.value == "marketing"
        assert RoleType.FINANCE.value == "finance"
        assert RoleType.ENGINEERING.value == "engineering"
        assert RoleType.DATA.value == "data"
        assert RoleType.EXECUTIVE.value == "executive"


# =============================================================================
# UserProfile Tests
# =============================================================================

class TestUserProfile:
    """Tests for UserProfile dataclass."""

    def test_create_profile(self):
        """Profile can be created with minimal fields."""
        profile = UserProfile(user_id="alice@example.com")
        assert profile.user_id == "alice@example.com"
        assert profile.role is None
        assert profile.query_count == 0

    def test_create_with_role(self):
        """Profile can be created with a role."""
        profile = UserProfile(
            user_id="alice@example.com",
            role=RoleType.SALES,
            department="Sales",
        )
        assert profile.role == RoleType.SALES
        assert profile.department == "Sales"

    def test_to_dict(self):
        """to_dict serializes correctly."""
        profile = UserProfile(
            user_id="alice@example.com",
            role=RoleType.SALES,
        )
        d = profile.to_dict()

        assert d["id"] == "user:alice@example.com"
        assert d["user_id"] == "alice@example.com"
        assert d["role"] == "sales"

    def test_from_dict(self):
        """from_dict deserializes correctly."""
        data = {
            "user_id": "bob@example.com",
            "role": "finance",
            "department": "Finance",
            "query_count": 42,
        }
        profile = UserProfile.from_dict(data)

        assert profile.user_id == "bob@example.com"
        assert profile.role == RoleType.FINANCE
        assert profile.query_count == 42

    def test_from_dict_no_role(self):
        """from_dict handles missing role."""
        data = {"user_id": "bob@example.com"}
        profile = UserProfile.from_dict(data)

        assert profile.role is None

    def test_to_dict_none_role(self):
        """to_dict handles None role."""
        profile = UserProfile(user_id="test")
        d = profile.to_dict()
        assert d["role"] is None


# =============================================================================
# RoleRelevanceScore Tests
# =============================================================================

class TestRoleRelevanceScore:
    """Tests for RoleRelevanceScore."""

    def test_calculate_total(self):
        """Total score is weighted sum of components."""
        score = RoleRelevanceScore(
            entity_id="test",
            role=RoleType.SALES,
            name_pattern_score=1.0,
            domain_match_score=1.0,
            user_preference_score=1.0,
        )
        total = score.calculate_total()

        # 0.4*1.0 + 0.3*1.0 + 0.3*1.0 = 1.0
        assert total == 1.0
        assert score.total_score == 1.0

    def test_calculate_total_zeros(self):
        """Zero scores yield zero total."""
        score = RoleRelevanceScore(entity_id="test", role=RoleType.SALES)
        total = score.calculate_total()

        assert total == 0.0

    def test_calculate_total_partial(self):
        """Partial scores compute correctly."""
        score = RoleRelevanceScore(
            entity_id="test",
            role=RoleType.FINANCE,
            name_pattern_score=1.0,  # 0.4 * 1.0
            domain_match_score=0.0,  # 0.3 * 0.0
            user_preference_score=0.5,  # 0.3 * 0.5
        )
        total = score.calculate_total()

        assert abs(total - 0.55) < 0.001  # 0.4 + 0 + 0.15 = 0.55


# =============================================================================
# RoleScorer Tests
# =============================================================================

class TestRoleScorer:
    """Tests for RoleScorer."""

    def test_score_name_patterns_sales(self, role_scorer):
        """Sales patterns match SFDC entities: pipeline, deals, accounts."""
        assert role_scorer._score_name_patterns("opportunity_pipeline", RoleType.SALES) == 1.0
        assert role_scorer._score_name_patterns("dim_accounts", RoleType.SALES) == 1.0
        assert role_scorer._score_name_patterns("stg_sfdc__contacts", RoleType.SALES) == 1.0

    def test_score_name_patterns_marketing(self, role_scorer):
        """Marketing patterns match campaigns, leads, acquisition."""
        assert role_scorer._score_name_patterns("campaign_metrics", RoleType.MARKETING) == 1.0
        assert role_scorer._score_name_patterns("lead_conversion", RoleType.MARKETING) == 1.0

    def test_score_name_patterns_finance(self, role_scorer):
        """Finance patterns match Stripe billing: revenue, invoices, subscriptions."""
        assert role_scorer._score_name_patterns("fct_revenue", RoleType.FINANCE) == 1.0
        assert role_scorer._score_name_patterns("invoice_charges", RoleType.FINANCE) == 1.0
        assert role_scorer._score_name_patterns("fct_mrr", RoleType.FINANCE) == 1.0

    def test_score_name_patterns_engineering(self, role_scorer):
        """Engineering patterns match Segment product data: events, usage, features."""
        assert role_scorer._score_name_patterns("track_events", RoleType.ENGINEERING) == 1.0
        assert role_scorer._score_name_patterns("fct_feature_usage", RoleType.ENGINEERING) == 1.0
        assert role_scorer._score_name_patterns("rpt_product_engagement", RoleType.ENGINEERING) == 1.0

    def test_score_name_patterns_data(self, role_scorer):
        """Data patterns match schema, lineage, model entities."""
        assert role_scorer._score_name_patterns("dbt_model_lineage", RoleType.DATA) == 1.0
        assert role_scorer._score_name_patterns("bigquery_schema", RoleType.DATA) == 1.0

    def test_score_name_patterns_executive(self, role_scorer):
        """Executive patterns match high-level KPIs: ARR, NDR, health scores."""
        assert role_scorer._score_name_patterns("fct_customer_health", RoleType.EXECUTIVE) == 1.0
        assert role_scorer._score_name_patterns("rpt_revenue_waterfall", RoleType.EXECUTIVE) == 1.0

    def test_score_name_patterns_no_match(self, role_scorer):
        """Non-matching names return 0.0."""
        assert role_scorer._score_name_patterns("random_table", RoleType.SALES) == 0.0
        assert role_scorer._score_name_patterns("xyz_unknown", RoleType.MARKETING) == 0.0

    def test_score_domain_match(self, role_scorer):
        """Domain matching checks dataset, domain, schema, description."""
        entity_data = {"dataset_id": "salesforce", "domain": "", "schema": "", "description": ""}
        assert role_scorer._score_domain_match(entity_data, RoleType.SALES) == 1.0

        entity_data = {"dataset_id": "", "domain": "billing", "schema": "", "description": ""}
        assert role_scorer._score_domain_match(entity_data, RoleType.FINANCE) == 1.0

        entity_data = {"dataset_id": "", "domain": "", "schema": "segment", "description": ""}
        assert role_scorer._score_domain_match(entity_data, RoleType.ENGINEERING) == 1.0

    def test_score_domain_no_match(self, role_scorer):
        """Non-matching domain returns 0.0."""
        entity_data = {"dataset_id": "xyz", "domain": "abc", "schema": "def", "description": "ghi"}
        assert role_scorer._score_domain_match(entity_data, RoleType.SALES) == 0.0

    def test_score_entities_batch(self, role_scorer, mock_storage):
        """score_entities processes multiple entities."""
        mock_storage.query.side_effect = [
            # Entity data fetch
            [
                {"id": "t1", "name": "dim_accounts", "dataset_id": "salesforce", "domain": "", "schema": "", "description": ""},
                {"id": "t2", "name": "fct_usage", "dataset_id": "segment", "domain": "", "schema": "", "description": ""},
            ],
            # No preferences
            [],
        ]

        scores = role_scorer.score_entities(
            entity_ids=["t1", "t2"],
            role=RoleType.SALES,
            user_id="alice",
        )

        assert len(scores) == 2

        # t1 should have high score (name=dim_accounts matches SALES, domain=salesforce matches)
        t1_score = next(s for s in scores if s.entity_id == "t1")
        assert t1_score.name_pattern_score == 1.0
        assert t1_score.domain_match_score == 1.0
        assert t1_score.total_score > 0.5

        # t2 (fct_usage, segment) should have lower score for sales role
        t2_score = next(s for s in scores if s.entity_id == "t2")
        assert t2_score.name_pattern_score == 0.0

    def test_score_entities_empty_list(self, role_scorer):
        """Empty entity list returns empty scores."""
        scores = role_scorer.score_entities([], RoleType.SALES)
        assert scores == []

    def test_score_entities_with_preferences(self, role_scorer, mock_storage):
        """User preferences contribute to score."""
        mock_storage.query.side_effect = [
            [{"id": "t1", "name": "generic_table", "dataset_id": "", "domain": "", "schema": "", "description": ""}],
            [{"entity_id": "t1", "score": 0.85}],  # User prefers t1
        ]

        scores = role_scorer.score_entities(
            entity_ids=["t1"],
            role=RoleType.SALES,
            user_id="alice",
        )

        assert scores[0].user_preference_score == 0.85
        assert scores[0].total_score > 0.0

    def test_adjust_relevance(self, role_scorer):
        """adjust_relevance boosts but never reduces."""
        # With role_score=1.0, boost = 50%
        adjusted = role_scorer.adjust_relevance("t1", 0.8, 1.0)
        assert adjusted == 0.8 * 1.5  # 1.2

        # With role_score=0.0, no change
        adjusted = role_scorer.adjust_relevance("t1", 0.8, 0.0)
        assert adjusted == 0.8

        # With role_score=0.5, 25% boost
        adjusted = role_scorer.adjust_relevance("t1", 0.8, 0.5)
        assert abs(adjusted - 1.0) < 0.001  # 0.8 * 1.25 = 1.0


# =============================================================================
# UserPreferenceStore Tests
# =============================================================================

class TestUserPreferenceStore:
    """Tests for UserPreferenceStore."""

    def test_get_or_create_user_new(self, pref_store, mock_storage):
        """get_or_create_user creates a new user."""
        mock_storage.query.return_value = [{
            "user_id": "alice@example.com",
            "role": "sales",
            "department": "Sales",
            "created_at": "2026-02-06T10:00:00",
            "last_active": "2026-02-06T10:00:00",
            "query_count": 0,
        }]

        profile = pref_store.get_or_create_user(
            "alice@example.com", role="sales", department="Sales"
        )

        assert profile.user_id == "alice@example.com"
        assert profile.role == RoleType.SALES
        # Verify MERGE query was used
        call_args = mock_storage.query.call_args
        assert "MERGE" in call_args[0][0]

    def test_get_or_create_user_existing(self, pref_store, mock_storage):
        """get_or_create_user updates existing user."""
        mock_storage.query.return_value = [{
            "user_id": "alice@example.com",
            "role": "sales",
            "department": "Sales",
            "query_count": 42,
        }]

        profile = pref_store.get_or_create_user("alice@example.com")

        assert profile.query_count == 42

    def test_get_or_create_user_empty_result(self, pref_store, mock_storage):
        """get_or_create_user handles empty query result."""
        mock_storage.query.return_value = []

        profile = pref_store.get_or_create_user("new@example.com")

        assert profile.user_id == "new@example.com"

    def test_record_interaction(self, pref_store, mock_storage):
        """record_interaction creates PREFERS relationships."""
        mock_storage.query.return_value = []

        pref_store.record_interaction(
            "alice@example.com",
            ["t1", "t2", "t3"],
        )

        call_args = mock_storage.query.call_args
        query_str = call_args[0][0]
        params = call_args[0][1] if len(call_args[0]) > 1 else call_args[1]
        assert "MERGE (u)-[r:PREFERS]->(e)" in query_str
        assert params["user_id"] == "user:alice@example.com"
        assert params["entity_ids"] == ["t1", "t2", "t3"]

    def test_record_interaction_empty(self, pref_store, mock_storage):
        """record_interaction with empty list does nothing."""
        pref_store.record_interaction("alice@example.com", [])

        mock_storage.query.assert_not_called()

    def test_get_user_preferences(self, pref_store, mock_storage):
        """get_user_preferences returns ranked entities."""
        mock_storage.query.return_value = [
            {"entity_id": "t1", "name": "orders", "preference_score": 0.95, "usage_count": 25},
            {"entity_id": "t2", "name": "customers", "preference_score": 0.75, "usage_count": 8},
        ]

        prefs = pref_store.get_user_preferences("alice@example.com")

        assert len(prefs) == 2
        assert prefs[0]["preference_score"] == 0.95

    def test_get_user_found(self, pref_store, mock_storage):
        """get_user returns profile when found."""
        mock_storage.query.return_value = [{
            "user_id": "alice@example.com",
            "role": "sales",
            "query_count": 10,
        }]

        user = pref_store.get_user("alice@example.com")

        assert user is not None
        assert user.user_id == "alice@example.com"

    def test_get_user_not_found(self, pref_store, mock_storage):
        """get_user returns None when not found."""
        mock_storage.query.return_value = []

        user = pref_store.get_user("nonexistent@example.com")

        assert user is None


# =============================================================================
# Integration-style Tests (all components together)
# =============================================================================

class TestPersonalizationIntegration:
    """Integration tests for the personalization flow."""

    def test_role_scoring_affects_relevance(self, mock_storage):
        """Role scoring adjusts entity relevance for different roles."""
        scorer = RoleScorer(mock_storage)

        # SFDC account entity (Sales) vs Segment usage entity (Engineering)
        mock_storage.query.side_effect = [
            [
                {"id": "accounts", "name": "dim_accounts", "dataset_id": "salesforce", "domain": "", "schema": "", "description": ""},
                {"id": "usage", "name": "fct_usage", "dataset_id": "segment", "domain": "", "schema": "", "description": ""},
            ],
        ]

        sales_scores = scorer.score_entities(["accounts", "usage"], RoleType.SALES)

        accounts_score = next(s for s in sales_scores if s.entity_id == "accounts")
        usage_score = next(s for s in sales_scores if s.entity_id == "usage")

        assert accounts_score.total_score > usage_score.total_score

    def test_different_roles_different_rankings(self, mock_storage):
        """Same entities get different scores for different roles."""
        scorer = RoleScorer(mock_storage)

        # Use "dim_accounts" which matches Sales (SFDC) but not Engineering
        entity_data = [
            {"id": "accounts", "name": "dim_accounts", "dataset_id": "salesforce", "domain": "", "schema": "", "description": ""},
        ]

        # Score for Sales
        mock_storage.query.return_value = entity_data
        sales_scores = scorer.score_entities(["accounts"], RoleType.SALES)

        # Score for Engineering
        mock_storage.query.return_value = entity_data
        eng_scores = scorer.score_entities(["accounts"], RoleType.ENGINEERING)

        # dim_accounts should be more relevant to Sales than Engineering
        assert sales_scores[0].total_score > eng_scores[0].total_score
