"""
E2E tests for role-based context personalization (Phase 21.5).

These tests verify the end-to-end flow of role-based personalization
from API parameters through to context generation.

Note: These tests use mocked storage since they don't require a live Neo4j instance.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from knowledge_extraction.personalization import (
    RoleType,
    RoleScorer,
    UserPreferenceStore,
    UserProfile,
    RoleRelevanceScore,
)


@pytest.fixture
def mock_storage():
    """Create a mock Neo4j storage adapter."""
    return MagicMock()


class TestRoleContextE2E:
    """E2E tests for role-based context personalization."""

    def test_sales_role_boosts_revenue_tables(self, mock_storage):
        """Sales role boosts revenue/customer/order entities."""
        scorer = RoleScorer(mock_storage)

        mock_storage.query.return_value = [
            {"id": "t1", "name": "customer_orders", "dataset_id": "sales_db", "domain": "", "schema": "", "description": ""},
            {"id": "t2", "name": "error_logs", "dataset_id": "platform", "domain": "", "schema": "", "description": ""},
            {"id": "t3", "name": "campaign_data", "dataset_id": "marketing", "domain": "", "schema": "", "description": ""},
        ]

        scores = scorer.score_entities(
            ["t1", "t2", "t3"], RoleType.SALES
        )

        t1 = next(s for s in scores if s.entity_id == "t1")
        t2 = next(s for s in scores if s.entity_id == "t2")
        t3 = next(s for s in scores if s.entity_id == "t3")

        # customer_orders in sales_db should score highest for sales
        assert t1.total_score > t2.total_score
        assert t1.total_score > t3.total_score

    def test_engineering_role_boosts_logs_and_metrics(self, mock_storage):
        """Engineering role boosts log/event/metric entities."""
        scorer = RoleScorer(mock_storage)

        mock_storage.query.return_value = [
            {"id": "t1", "name": "customer_orders", "dataset_id": "sales_db", "domain": "", "schema": "", "description": ""},
            {"id": "t2", "name": "service_error_logs", "dataset_id": "platform", "domain": "", "schema": "", "description": ""},
        ]

        scores = scorer.score_entities(
            ["t1", "t2"], RoleType.ENGINEERING
        )

        t1 = next(s for s in scores if s.entity_id == "t1")
        t2 = next(s for s in scores if s.entity_id == "t2")

        # error_logs should score higher for engineering
        assert t2.total_score > t1.total_score

    def test_user_preference_tracking_flow(self, mock_storage):
        """Full flow: create user -> record interaction -> read preferences."""
        store = UserPreferenceStore(mock_storage)

        # Step 1: Create user
        mock_storage.query.return_value = [{
            "user_id": "alice@example.com",
            "role": "sales",
            "department": "Sales",
            "query_count": 0,
        }]
        profile = store.get_or_create_user("alice@example.com", role="sales")
        assert profile.role == RoleType.SALES

        # Step 2: Record interaction
        mock_storage.query.return_value = []
        store.record_interaction("alice@example.com", ["t1", "t2"])

        # Step 3: Read preferences
        mock_storage.query.return_value = [
            {"entity_id": "t1", "name": "orders", "preference_score": 0.75, "usage_count": 3},
        ]
        prefs = store.get_user_preferences("alice@example.com")
        assert len(prefs) == 1

    def test_relevance_boost_preserves_original_order(self, mock_storage):
        """Role scoring preserves relative order of equally-relevant entities."""
        scorer = RoleScorer(mock_storage)

        # Both entities match Sales name patterns
        mock_storage.query.return_value = [
            {"id": "t1", "name": "customer_revenue", "dataset_id": "", "domain": "", "schema": "", "description": ""},
            {"id": "t2", "name": "sales_pipeline", "dataset_id": "", "domain": "", "schema": "", "description": ""},
        ]

        scores = scorer.score_entities(["t1", "t2"], RoleType.SALES)

        t1 = next(s for s in scores if s.entity_id == "t1")
        t2 = next(s for s in scores if s.entity_id == "t2")

        # Both should have the same name pattern score
        assert t1.name_pattern_score == t2.name_pattern_score == 1.0

        # Adjust relevance with equal base
        adj1 = scorer.adjust_relevance("t1", 0.8, t1.total_score)
        adj2 = scorer.adjust_relevance("t2", 0.8, t2.total_score)
        assert adj1 == adj2  # Equal boost for equal base

    def test_unknown_role_graceful_degradation(self, mock_storage):
        """Unknown roles don't crash - they just don't boost."""
        role = RoleType.from_string("ceo")
        assert role is None  # Unknown role returns None

    def test_four_roles_have_distinct_patterns(self):
        """Each of the 4 roles has distinct name and domain patterns."""
        from knowledge_extraction.personalization.role_scorer import (
            ROLE_NAME_PATTERNS,
            ROLE_DOMAIN_PATTERNS,
        )

        assert len(ROLE_NAME_PATTERNS) == 4
        assert len(ROLE_DOMAIN_PATTERNS) == 4

        for role in RoleType:
            assert role in ROLE_NAME_PATTERNS
            assert role in ROLE_DOMAIN_PATTERNS
