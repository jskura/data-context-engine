"""
Tests for Memory Manager - Phase 17.2

Tests the 3-layer memory architecture:
- Session Memory (ephemeral)
- User Memory (persistent)
- Organization Memory (shared)
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.chat.memory import (
    SessionMemory,
    UserMemory,
    OrganizationMemory,
    MemoryManager,
    FilterContext,
    TermPreference,
    QueryPattern,
    get_memory_manager,
)


class TestSessionMemory:
    """Tests for session-level memory."""

    def test_create_session_memory(self):
        """Test creating session memory."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        assert session.session_id == "session_1"
        assert session.conversation_id == "conv_1"
        assert session.turn_count == 0
        assert session.active_filters == []
        assert len(session.referenced_tables) == 0

    def test_add_turn(self):
        """Test adding conversation turns."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        session.add_turn("What is revenue?", "Total revenue is $1M")

        assert session.turn_count == 1
        assert len(session.recent_questions) == 1
        assert session.recent_questions[0] == "What is revenue?"
        assert session.recent_answers[0] == "Total revenue is $1M"

    def test_add_turn_limits_history(self):
        """Test that turn history is limited to 10."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        for i in range(15):
            session.add_turn(f"Question {i}", f"Answer {i}")

        assert session.turn_count == 15
        assert len(session.recent_questions) == 10
        assert session.recent_questions[0] == "Question 5"  # Oldest kept
        assert session.recent_questions[-1] == "Question 14"  # Newest

    def test_add_filter(self):
        """Test adding filters to session."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        filter_ctx = FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        )
        session.add_filter(filter_ctx)

        assert len(session.active_filters) == 1
        assert session.active_filters[0].field == "region"
        assert session.active_filters[0].value == "APAC"

    def test_add_filter_updates_existing(self):
        """Test that adding filter with same field updates existing."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        # Add first filter
        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        ))

        # Add second filter for same field
        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="EMEA",
            source="explicit"
        ))

        assert len(session.active_filters) == 1
        assert session.active_filters[0].value == "EMEA"

    def test_get_context_summary(self):
        """Test generating context summary."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )

        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        ))
        session.temporal_context = "this quarter"
        session.referenced_tables.add("fct_orders")
        session.add_turn("What is revenue?", "Total revenue is $1M")

        summary = session.get_context_summary()

        assert "region = APAC" in summary
        assert "this quarter" in summary
        assert "fct_orders" in summary
        assert "What is revenue?" in summary

    def test_to_dict(self):
        """Test serialization to dictionary."""
        session = SessionMemory(
            session_id="session_1",
            conversation_id="conv_1"
        )
        session.referenced_tables.add("fct_orders")
        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        ))

        data = session.to_dict()

        assert data["session_id"] == "session_1"
        assert "fct_orders" in data["referenced_tables"]
        assert len(data["active_filters"]) == 1


class TestUserMemory:
    """Tests for user-level memory."""

    def test_create_user_memory(self):
        """Test creating user memory."""
        user = UserMemory(user_id="user_123")

        assert user.user_id == "user_123"
        assert user.total_queries == 0
        assert user.default_time_period == "calendar"

    def test_learn_term_preference(self):
        """Test learning term preferences."""
        user = UserMemory(user_id="user_123")

        user.learn_term_preference("revenue", "net_revenue")

        assert "revenue" in user.term_preferences
        assert user.term_preferences["revenue"].preferred_meaning == "net_revenue"
        assert user.term_preferences["revenue"].usage_count == 1

    def test_learn_term_preference_repeated(self):
        """Test that repeated learning increases confidence."""
        user = UserMemory(user_id="user_123")

        user.learn_term_preference("revenue", "net_revenue")
        user.learn_term_preference("revenue", "net_revenue")
        user.learn_term_preference("revenue", "net_revenue")

        assert user.term_preferences["revenue"].usage_count == 3
        assert user.term_preferences["revenue"].confidence >= 1.0

    def test_learn_term_preference_changed(self):
        """Test that changing preference resets confidence."""
        user = UserMemory(user_id="user_123")

        user.learn_term_preference("revenue", "net_revenue")
        user.learn_term_preference("revenue", "net_revenue")
        old_confidence = user.term_preferences["revenue"].confidence

        user.learn_term_preference("revenue", "gross_revenue")  # Changed

        assert user.term_preferences["revenue"].preferred_meaning == "gross_revenue"
        assert user.term_preferences["revenue"].usage_count == 1
        assert user.term_preferences["revenue"].confidence < old_confidence

    def test_get_term_preference(self):
        """Test getting term preference."""
        user = UserMemory(user_id="user_123")
        user.learn_term_preference("revenue", "net_revenue")

        assert user.get_term_preference("revenue") == "net_revenue"
        assert user.get_term_preference("unknown") is None

    def test_record_query(self):
        """Test recording query patterns."""
        user = UserMemory(user_id="user_123")

        user.record_query("top {n} {entity} by revenue", 0.85, True)

        assert user.total_queries == 1
        assert user.successful_queries == 1
        assert len(user.frequently_asked) == 1
        assert user.frequently_asked[0].pattern == "top {n} {entity} by revenue"

    def test_record_query_repeated(self):
        """Test that repeated queries increase count."""
        user = UserMemory(user_id="user_123")

        user.record_query("top {n} {entity}", 0.80, True)
        user.record_query("top {n} {entity}", 0.90, True)
        user.record_query("top {n} {entity}", 0.85, True)

        assert user.total_queries == 3
        assert user.frequently_asked[0].count == 3
        assert abs(user.frequently_asked[0].avg_confidence - 0.85) < 0.01

    def test_frequently_asked_limited_to_20(self):
        """Test that frequently asked patterns are limited."""
        user = UserMemory(user_id="user_123")

        for i in range(25):
            user.record_query(f"pattern_{i}", 0.80, True)

        assert len(user.frequently_asked) == 20


class TestOrganizationMemory:
    """Tests for organization-level memory."""

    def test_create_org_memory(self):
        """Test creating organization memory."""
        org = OrganizationMemory(org_id="default")

        assert org.org_id == "default"
        assert len(org.popular_queries) == 0

    def test_to_dict(self):
        """Test serialization to dictionary."""
        org = OrganizationMemory(org_id="test_org")
        org.business_terms["revenue"] = "Total income from sales"

        data = org.to_dict()

        assert data["org_id"] == "test_org"
        assert "revenue" in data["business_terms"]


class TestMemoryManager:
    """Tests for the memory manager."""

    @pytest.fixture
    def memory_manager(self):
        """Create a fresh memory manager for testing."""
        manager = MemoryManager()
        manager._initialized = True
        manager._org_memory = OrganizationMemory()
        return manager

    def test_get_session_memory_creates_new(self, memory_manager):
        """Test that get_session_memory creates new if not exists."""
        session = memory_manager.get_session_memory("session_1", "conv_1")

        assert session.session_id == "session_1"
        assert session.conversation_id == "conv_1"

    def test_get_session_memory_returns_existing(self, memory_manager):
        """Test that get_session_memory returns existing."""
        session1 = memory_manager.get_session_memory("session_1", "conv_1")
        session1.turn_count = 5

        session2 = memory_manager.get_session_memory("session_1", "conv_1")

        assert session2.turn_count == 5
        assert session1 is session2

    def test_update_session_from_response(self, memory_manager):
        """Test updating session memory after response."""
        session = memory_manager.get_session_memory("session_1", "conv_1")

        memory_manager.update_session_from_response(
            session_memory=session,
            question="What is revenue?",
            answer="Total revenue is $1M",
            sql="SELECT SUM(revenue) FROM fct_orders",
            tables=["fct_orders"],
            filters=[{"field": "region", "operator": "=", "value": "APAC"}]
        )

        assert session.turn_count == 1
        assert session.last_sql == "SELECT SUM(revenue) FROM fct_orders"
        assert "fct_orders" in session.referenced_tables
        assert len(session.active_filters) == 1

    def test_extract_implicit_filters_carryover(self, memory_manager):
        """Test that carry-over phrases extract implicit filters."""
        session = memory_manager.get_session_memory("session_1", "conv_1")
        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        ))

        implicit = memory_manager.extract_implicit_filters(
            session, "show me more details"
        )

        assert len(implicit) == 1
        assert implicit[0].field == "region"
        assert implicit[0].source == "implicit"

    def test_extract_implicit_filters_no_carryover(self, memory_manager):
        """Test that non-carryover phrases don't extract filters."""
        session = memory_manager.get_session_memory("session_1", "conv_1")
        session.add_filter(FilterContext(
            field="region",
            operator="=",
            value="APAC",
            source="explicit"
        ))

        implicit = memory_manager.extract_implicit_filters(
            session, "what is revenue for EMEA?"
        )

        assert len(implicit) == 0

    @pytest.mark.asyncio
    async def test_get_user_memory_creates_new(self, memory_manager):
        """Test that get_user_memory creates new if not exists."""
        user = await memory_manager.get_user_memory("user_123")

        assert user.user_id == "user_123"

    @pytest.mark.asyncio
    async def test_get_user_memory_returns_cached(self, memory_manager):
        """Test that get_user_memory returns cached."""
        user1 = await memory_manager.get_user_memory("user_123")
        user1.total_queries = 10

        user2 = await memory_manager.get_user_memory("user_123")

        assert user2.total_queries == 10
        assert user1 is user2

    def test_add_popular_query(self, memory_manager):
        """Test adding popular queries to org memory."""
        memory_manager.add_popular_query("revenue by region", 0.85)

        org = memory_manager.get_org_memory()
        assert len(org.popular_queries) == 1
        assert org.popular_queries[0].pattern == "revenue by region"

    def test_add_popular_query_increments_count(self, memory_manager):
        """Test that repeated queries increment count."""
        memory_manager.add_popular_query("revenue by region", 0.85)
        memory_manager.add_popular_query("revenue by region", 0.90)

        org = memory_manager.get_org_memory()
        assert org.popular_queries[0].count == 2

    @pytest.mark.asyncio
    async def test_build_memory_context(self, memory_manager):
        """Test building unified memory context."""
        # Setup session
        session = memory_manager.get_session_memory("session_1", "conv_1")
        session.add_filter(FilterContext(
            field="region", operator="=", value="APAC", source="explicit"
        ))
        session.temporal_context = "this quarter"

        # Build context
        context = await memory_manager.build_memory_context(
            session_id="session_1",
            conversation_id="conv_1",
            user_id="user_123",
            question="show me more details"
        )

        assert "session" in context
        assert "user" in context
        assert "organization" in context
        assert "merged" in context
        assert context["session"]["temporal_context"] == "this quarter"


class TestMemoryManagerSingleton:
    """Tests for singleton pattern."""

    def test_get_memory_manager_returns_same_instance(self):
        """Test that get_memory_manager returns singleton."""
        manager1 = get_memory_manager()
        manager2 = get_memory_manager()

        assert manager1 is manager2
