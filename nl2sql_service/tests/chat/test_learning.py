"""
Tests for Learning Manager - Phase 17.3

Tests role-based learning and personalization:
- Role-based learning propagation
- Learning result checking
- Token budget tracking
- Feedback integration
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.chat.learning import (
    LearningSource,
    RoleLearning,
    LearningResult,
    TokenBudget,
    LearningManager,
    get_learning_manager,
)


class TestRoleLearning:
    """Tests for role learning model."""

    def test_create_role_learning(self):
        """Test creating role learning."""
        learning = RoleLearning(
            role="sales_manager",
            term="revenue",
            preferred_meaning="net_revenue"
        )

        assert learning.role == "sales_manager"
        assert learning.term == "revenue"
        assert learning.preferred_meaning == "net_revenue"
        assert learning.confidence == 0.7

    def test_role_learning_to_dict(self):
        """Test serialization to dictionary."""
        learning = RoleLearning(
            role="sales_manager",
            term="revenue",
            preferred_meaning="net_revenue",
            learned_from_user="user_123"
        )

        data = learning.to_dict()

        assert data["role"] == "sales_manager"
        assert data["learned_from_user"] == "user_123"

    def test_role_learning_from_dict(self):
        """Test deserialization from dictionary."""
        data = {
            "role": "finance",
            "term": "profit",
            "preferred_meaning": "gross_profit",
            "confidence": 0.85,
            "learned_from_user": "user_456",
            "confirmed_by_count": 3,
            "confirmed_by_users": ["user_456", "user_789", "user_abc"],
            "created_at": "2026-01-15T10:00:00",
            "last_confirmed": "2026-01-15T12:00:00"
        }

        learning = RoleLearning.from_dict(data)

        assert learning.role == "finance"
        assert learning.confidence == 0.85
        assert learning.confirmed_by_count == 3


class TestLearningResult:
    """Tests for learning result model."""

    def test_create_learning_result_not_learned(self):
        """Test creating result when not learned."""
        result = LearningResult()

        assert result.is_learned is False
        assert result.preferred_meaning is None
        assert result.should_show_note is False

    def test_create_learning_result_learned(self):
        """Test creating result when learned."""
        result = LearningResult(
            is_learned=True,
            preferred_meaning="net_revenue",
            confidence=0.95,
            source=LearningSource.USER_CLARIFICATION,
            should_show_note=True,
            note_text="Using your preferred definition: net_revenue"
        )

        assert result.is_learned is True
        assert result.preferred_meaning == "net_revenue"
        assert result.source == LearningSource.USER_CLARIFICATION
        assert "preferred definition" in result.note_text


class TestTokenBudget:
    """Tests for token budget tracking."""

    def test_create_token_budget(self):
        """Test creating token budget."""
        budget = TokenBudget()

        assert budget.max_tokens == 8000
        assert budget.warning_threshold == 0.8
        assert budget.current_tokens == 0
        assert budget.is_warning is False

    def test_update_below_threshold(self):
        """Test updating below warning threshold."""
        budget = TokenBudget()
        budget.update(tokens=4000, messages=10, tables=3)

        assert budget.current_tokens == 4000
        assert budget.messages_included == 10
        assert budget.tables_included == 3
        assert budget.is_warning is False
        assert budget.usage_percentage == 0.5

    def test_update_above_threshold(self):
        """Test updating above warning threshold."""
        budget = TokenBudget()
        budget.update(tokens=7000, messages=20, tables=5)

        assert budget.current_tokens == 7000
        assert budget.is_warning is True
        assert budget.warning_message is not None
        assert "87%" in budget.warning_message or "88%" in budget.warning_message

    def test_usage_percentage(self):
        """Test usage percentage calculation."""
        budget = TokenBudget(max_tokens=10000)
        budget.update(tokens=2500)

        assert budget.usage_percentage == 0.25


class TestLearningManager:
    """Tests for learning manager."""

    @pytest.fixture
    def learning_manager(self):
        """Create a fresh learning manager for testing."""
        manager = LearningManager()
        manager._initialized = True
        return manager

    @pytest.mark.asyncio
    async def test_check_term_not_learned(self, learning_manager):
        """Test checking term that hasn't been learned."""
        result = await learning_manager.check_term_learned(
            term="revenue",
            user_id="user_123",
            user_role="sales"
        )

        assert result.is_learned is False
        assert result.preferred_meaning is None

    @pytest.mark.asyncio
    async def test_check_term_learned_from_role(self, learning_manager):
        """Test checking term learned from role."""
        # Add role learning
        learning_manager._role_learnings["sales_manager"] = {
            "revenue": RoleLearning(
                role="sales_manager",
                term="revenue",
                preferred_meaning="net_revenue",
                confidence=0.85
            )
        }

        result = await learning_manager.check_term_learned(
            term="revenue",
            user_id="user_123",
            user_role="sales_manager"
        )

        assert result.is_learned is True
        assert result.preferred_meaning == "net_revenue"
        assert result.source == LearningSource.ROLE_LEARNING

    @pytest.mark.asyncio
    async def test_record_learning_creates_role_learning(self, learning_manager):
        """Test that recording learning creates role learning."""
        await learning_manager.record_learning(
            term="profit",
            preferred_meaning="gross_profit",
            user_id="user_123",
            user_role="finance"
        )

        assert "finance" in learning_manager._role_learnings
        assert "profit" in learning_manager._role_learnings["finance"]
        learning = learning_manager._role_learnings["finance"]["profit"]
        assert learning.preferred_meaning == "gross_profit"
        assert learning.learned_from_user == "user_123"

    @pytest.mark.asyncio
    async def test_record_learning_increases_confidence(self, learning_manager):
        """Test that multiple confirmations increase confidence."""
        # First user
        await learning_manager.record_learning(
            term="revenue",
            preferred_meaning="net_revenue",
            user_id="user_1",
            user_role="sales"
        )

        initial_confidence = learning_manager._role_learnings["sales"]["revenue"].confidence

        # Second user confirms same
        await learning_manager.record_learning(
            term="revenue",
            preferred_meaning="net_revenue",
            user_id="user_2",
            user_role="sales"
        )

        new_confidence = learning_manager._role_learnings["sales"]["revenue"].confidence

        assert new_confidence > initial_confidence
        assert learning_manager._role_learnings["sales"]["revenue"].confirmed_by_count == 2

    def test_get_token_budget_creates_new(self, learning_manager):
        """Test that get_token_budget creates new budget."""
        budget = learning_manager.get_token_budget("conv_1")

        assert budget is not None
        assert budget.max_tokens == 8000

    def test_get_token_budget_returns_existing(self, learning_manager):
        """Test that get_token_budget returns existing."""
        budget1 = learning_manager.get_token_budget("conv_1")
        budget1.update(tokens=1000)

        budget2 = learning_manager.get_token_budget("conv_1")

        assert budget2.current_tokens == 1000
        assert budget1 is budget2

    def test_update_token_budget(self, learning_manager):
        """Test updating token budget."""
        budget = learning_manager.update_token_budget(
            conversation_id="conv_1",
            tokens=5000,
            messages=15,
            tables=4
        )

        assert budget.current_tokens == 5000
        assert budget.messages_included == 15
        assert budget.is_warning is False

    def test_estimate_tokens(self, learning_manager):
        """Test token estimation."""
        text = "This is a test sentence for token estimation."
        tokens = learning_manager.estimate_tokens(text)

        # ~4 chars per token
        assert tokens > 0
        assert tokens < len(text)

    @pytest.mark.asyncio
    async def test_get_personalized_defaults_no_user(self, learning_manager):
        """Test getting defaults without user."""
        defaults = await learning_manager.get_personalized_defaults(
            user_id=None,
            user_role=None
        )

        assert "time_period" in defaults
        assert defaults["time_period"] == "calendar"

    @pytest.mark.asyncio
    async def test_get_personalized_defaults_with_role(self, learning_manager):
        """Test getting defaults with role."""
        defaults = await learning_manager.get_personalized_defaults(
            user_id=None,
            user_role="finance"
        )

        assert "metrics" in defaults
        assert "revenue" in defaults["metrics"]
        assert defaults["time_period"] == "fiscal"

    @pytest.mark.asyncio
    async def test_get_personalized_defaults_includes_role_learning(self, learning_manager):
        """Test that defaults include role learnings."""
        # Add role learning
        learning_manager._role_learnings["sales"] = {
            "revenue": RoleLearning(
                role="sales",
                term="revenue",
                preferred_meaning="gross_revenue",
                confidence=0.85
            )
        }

        defaults = await learning_manager.get_personalized_defaults(
            user_id=None,
            user_role="sales"
        )

        assert "term_preferences" in defaults
        assert defaults["term_preferences"].get("revenue") == "gross_revenue"

    def test_get_role_defaults_sales(self, learning_manager):
        """Test role defaults for sales."""
        defaults = learning_manager._get_role_defaults("sales")

        assert "revenue" in defaults["metrics"]
        assert "deals" in defaults["metrics"]
        assert defaults["time_period"] == "calendar"

    def test_get_role_defaults_finance(self, learning_manager):
        """Test role defaults for finance."""
        defaults = learning_manager._get_role_defaults("finance")

        assert "mrr" in defaults["metrics"]
        assert "arr" in defaults["metrics"]
        assert defaults["time_period"] == "fiscal"

    def test_get_role_defaults_unknown(self, learning_manager):
        """Test role defaults for unknown role."""
        defaults = learning_manager._get_role_defaults("unknown_role")

        assert defaults["metrics"] == []
        assert defaults["time_period"] == "calendar"


class TestLearningSource:
    """Tests for learning source enum."""

    def test_learning_sources(self):
        """Test learning source values."""
        assert LearningSource.USER_CLARIFICATION.value == "user_clarification"
        assert LearningSource.USER_CORRECTION.value == "user_correction"
        assert LearningSource.ROLE_LEARNING.value == "role_learning"
        assert LearningSource.ADMIN_DEFAULT.value == "admin_default"


class TestLearningManagerSingleton:
    """Tests for singleton pattern."""

    def test_get_learning_manager_returns_same_instance(self):
        """Test that get_learning_manager returns singleton."""
        manager1 = get_learning_manager()
        manager2 = get_learning_manager()

        assert manager1 is manager2


class TestRoleLearningConfidence:
    """Tests for role learning confidence progression."""

    @pytest.fixture
    def learning_manager(self):
        """Create a fresh learning manager for testing."""
        manager = LearningManager()
        manager._initialized = True
        return manager

    @pytest.mark.asyncio
    async def test_confidence_progression(self, learning_manager):
        """Test that confidence increases with confirmations."""
        # First user: base confidence
        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_1",
            user_role="product"
        )

        conf_1 = learning_manager._role_learnings["product"]["churn"].confidence
        assert conf_1 == pytest.approx(0.7, rel=0.01)  # Initial

        # Second user confirms
        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_2",
            user_role="product"
        )

        conf_2 = learning_manager._role_learnings["product"]["churn"].confidence
        assert conf_2 == pytest.approx(0.75, rel=0.01)  # +0.05

        # Third user confirms
        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_3",
            user_role="product"
        )

        conf_3 = learning_manager._role_learnings["product"]["churn"].confidence
        assert conf_3 == pytest.approx(0.80, rel=0.01)  # +0.05

        # Fourth user confirms
        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_4",
            user_role="product"
        )

        conf_4 = learning_manager._role_learnings["product"]["churn"].confidence
        assert conf_4 == pytest.approx(0.85, rel=0.01)  # +0.05

        # Fifth user - should cap at 0.95
        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_5",
            user_role="product"
        )

        await learning_manager.record_learning(
            term="churn",
            preferred_meaning="monthly_churn",
            user_id="user_6",
            user_role="product"
        )

        conf_6 = learning_manager._role_learnings["product"]["churn"].confidence
        assert conf_6 <= 0.95  # Capped

    @pytest.mark.asyncio
    async def test_same_user_doesnt_increase_count(self, learning_manager):
        """Test that same user confirming doesn't increase count."""
        # First confirmation
        await learning_manager.record_learning(
            term="revenue",
            preferred_meaning="net_revenue",
            user_id="user_1",
            user_role="sales"
        )

        count_1 = learning_manager._role_learnings["sales"]["revenue"].confirmed_by_count

        # Same user again
        await learning_manager.record_learning(
            term="revenue",
            preferred_meaning="net_revenue",
            user_id="user_1",
            user_role="sales"
        )

        count_2 = learning_manager._role_learnings["sales"]["revenue"].confirmed_by_count

        assert count_1 == count_2  # No increase
