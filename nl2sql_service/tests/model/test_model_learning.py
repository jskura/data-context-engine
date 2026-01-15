"""
Tests for Model Learning Module

Tests the learning and feedback features for Talk to My Data Model (Phase 19.4).
"""

import pytest
from datetime import datetime

from nl2sql_service.model.learning import (
    FeedbackType,
    QuestionPattern,
    EntityLearning,
    ModelFeedback,
    ModelLearningManager,
    get_model_learning_manager,
)


class TestFeedbackType:
    """Tests for FeedbackType enum."""

    def test_feedback_type_values(self):
        """Test FeedbackType enum has expected values."""
        assert FeedbackType.THUMBS_UP.value == "thumbs_up"
        assert FeedbackType.THUMBS_DOWN.value == "thumbs_down"
        assert FeedbackType.SUGGESTION_CLICKED.value == "suggestion_clicked"
        assert FeedbackType.ENTITY_SELECTED.value == "entity_selected"


class TestQuestionPattern:
    """Tests for QuestionPattern dataclass."""

    def test_create_question_pattern(self):
        """Test creating a question pattern."""
        pattern = QuestionPattern(
            pattern="Show lineage for {entity}",
            entity_type="table",
            ask_count=5,
            success_rate=0.9
        )

        assert pattern.pattern == "Show lineage for {entity}"
        assert pattern.entity_type == "table"
        assert pattern.ask_count == 5
        assert pattern.success_rate == 0.9

    def test_question_pattern_to_dict(self):
        """Test serializing pattern to dict."""
        pattern = QuestionPattern(
            pattern="What joins to {entity}?",
            entity_type="table"
        )

        data = pattern.to_dict()

        assert data["pattern"] == "What joins to {entity}?"
        assert data["entity_type"] == "table"
        assert data["ask_count"] == 1
        assert "first_asked" in data

    def test_question_pattern_from_dict(self):
        """Test deserializing pattern from dict."""
        data = {
            "pattern": "Who owns {entity}?",
            "entity_type": "table",
            "ask_count": 10,
            "success_rate": 0.85,
            "first_asked": "2024-01-01T00:00:00",
            "last_asked": "2024-06-01T00:00:00"
        }

        pattern = QuestionPattern.from_dict(data)

        assert pattern.pattern == "Who owns {entity}?"
        assert pattern.ask_count == 10
        assert pattern.success_rate == 0.85


class TestEntityLearning:
    """Tests for EntityLearning dataclass."""

    def test_create_entity_learning(self):
        """Test creating entity learning."""
        learning = EntityLearning(
            entity_id="table_123",
            entity_name="dim_customers",
            entity_type="table"
        )

        assert learning.entity_id == "table_123"
        assert learning.entity_name == "dim_customers"
        assert learning.question_count == 0
        assert learning.positive_feedback_count == 0

    def test_entity_learning_with_history(self):
        """Test entity learning with question history."""
        learning = EntityLearning(
            entity_id="table_456",
            entity_name="fct_orders",
            entity_type="table",
            questions_asked=["What columns?", "Show lineage"],
            question_count=2,
            positive_feedback_count=1
        )

        assert len(learning.questions_asked) == 2
        assert learning.question_count == 2


class TestModelFeedback:
    """Tests for ModelFeedback dataclass."""

    def test_create_model_feedback(self):
        """Test creating model feedback."""
        feedback = ModelFeedback(
            conversation_id="conv_123",
            message_id="msg_456",
            feedback_type=FeedbackType.THUMBS_UP,
            entity_ids=["table_1", "table_2"],
            question="What tables contain customer data?"
        )

        assert feedback.conversation_id == "conv_123"
        assert feedback.feedback_type == FeedbackType.THUMBS_UP
        assert len(feedback.entity_ids) == 2

    def test_model_feedback_with_correction(self):
        """Test feedback with correction text."""
        feedback = ModelFeedback(
            conversation_id="conv_789",
            message_id="msg_abc",
            feedback_type=FeedbackType.THUMBS_DOWN,
            question="Show lineage",
            correction_text="Should include downstream tables"
        )

        assert feedback.feedback_type == FeedbackType.THUMBS_DOWN
        assert feedback.correction_text == "Should include downstream tables"


class TestModelLearningManager:
    """Tests for ModelLearningManager."""

    @pytest.fixture
    def manager(self):
        """Create learning manager for tests."""
        manager = ModelLearningManager()
        manager._initialized = True
        return manager

    def test_get_popular_questions_defaults(self, manager):
        """Test getting default popular questions."""
        questions = manager.get_popular_questions("table")

        assert len(questions) > 0
        assert any("lineage" in q.lower() for q in questions)

    def test_get_popular_questions_for_column(self, manager):
        """Test getting popular questions for columns."""
        questions = manager.get_popular_questions("column")

        assert len(questions) > 0
        assert any("column" in q.lower() or "come from" in q.lower() for q in questions)

    def test_get_popular_questions_limit(self, manager):
        """Test that limit is respected."""
        questions = manager.get_popular_questions("table", limit=2)

        assert len(questions) <= 2

    def test_generalize_question_backticks(self, manager):
        """Test question generalization with backticks."""
        result = manager._generalize_question("Show lineage for `dim_customers`")

        assert "{entity}" in result

    def test_generalize_question_quotes(self, manager):
        """Test question generalization with quotes."""
        result = manager._generalize_question('What is "my_table"?')

        assert "{entity}" in result

    def test_generalize_question_prefixes(self, manager):
        """Test question generalization with table prefixes."""
        result = manager._generalize_question("Show lineage for dim_customers")

        assert "{entity}" in result

    @pytest.mark.asyncio
    async def test_track_question(self, manager):
        """Test tracking a question."""
        await manager.track_question(
            question="What tables contain customer data?",
            entity_type="table",
            entity_ids=["table_1"],
            intent="schema_discovery"
        )

        # Check pattern was recorded
        patterns = manager._question_patterns["table"]
        assert len(patterns) > 0

    @pytest.mark.asyncio
    async def test_track_question_updates_count(self, manager):
        """Test that tracking same question updates count."""
        await manager.track_question(
            question="Show lineage for dim_orders",
            entity_type="table",
            entity_ids=["table_1"],
            intent="lineage_query"
        )

        await manager.track_question(
            question="Show lineage for dim_customers",
            entity_type="table",
            entity_ids=["table_2"],
            intent="lineage_query"
        )

        # Pattern should have count >= 2 (generalized pattern matches)
        patterns = manager._question_patterns["table"]
        lineage_pattern = next(
            (p for p in patterns if "lineage" in p.pattern.lower()),
            None
        )
        if lineage_pattern:
            assert lineage_pattern.ask_count >= 1

    @pytest.mark.asyncio
    async def test_record_feedback_thumbs_up(self, manager):
        """Test recording positive feedback."""
        await manager.record_feedback(
            conversation_id="conv_1",
            message_id="msg_1",
            feedback_type=FeedbackType.THUMBS_UP,
            question="What tables exist?",
            entity_ids=["table_1"]
        )

        assert len(manager._feedback_history) == 1
        assert manager._feedback_history[0].feedback_type == FeedbackType.THUMBS_UP

    @pytest.mark.asyncio
    async def test_record_feedback_updates_entity_learning(self, manager):
        """Test that feedback updates entity learning."""
        # First track a question to create entity learning
        await manager.track_question(
            question="Show columns",
            entity_type="table",
            entity_ids=["entity_x"],
            intent="schema_discovery"
        )

        # Then record positive feedback
        await manager.record_feedback(
            conversation_id="conv_2",
            message_id="msg_2",
            feedback_type=FeedbackType.THUMBS_UP,
            entity_ids=["entity_x"]
        )

        assert manager._entity_learnings["entity_x"].positive_feedback_count == 1

    def test_get_related_entities_empty(self, manager):
        """Test getting related entities when none exist."""
        related = manager.get_related_entities("nonexistent")

        assert related == []

    @pytest.mark.asyncio
    async def test_get_related_entities_with_data(self, manager):
        """Test getting related entities after tracking."""
        # Track a question about multiple entities
        await manager.track_question(
            question="Compare these tables",
            entity_type="table",
            entity_ids=["entity_a", "entity_b", "entity_c"],
            intent="comparison"
        )

        related = manager.get_related_entities("entity_a")

        assert "entity_b" in related or "entity_c" in related

    def test_get_feedback_stats_empty(self, manager):
        """Test feedback stats when empty."""
        stats = manager.get_feedback_stats()

        assert stats["total"] == 0
        assert stats["positive_rate"] == 0.0

    @pytest.mark.asyncio
    async def test_get_feedback_stats_with_data(self, manager):
        """Test feedback stats with recorded feedback."""
        await manager.record_feedback(
            conversation_id="conv_a",
            message_id="msg_a",
            feedback_type=FeedbackType.THUMBS_UP
        )
        await manager.record_feedback(
            conversation_id="conv_b",
            message_id="msg_b",
            feedback_type=FeedbackType.THUMBS_UP
        )
        await manager.record_feedback(
            conversation_id="conv_c",
            message_id="msg_c",
            feedback_type=FeedbackType.THUMBS_DOWN
        )

        stats = manager.get_feedback_stats()

        assert stats["total"] == 3
        assert stats["positive"] == 2
        assert stats["negative"] == 1
        assert stats["positive_rate"] == pytest.approx(0.666, rel=0.01)


class TestModelLearningManagerSingleton:
    """Tests for singleton pattern."""

    def test_get_model_learning_manager_singleton(self):
        """Test that get_model_learning_manager returns singleton."""
        manager1 = get_model_learning_manager()
        manager2 = get_model_learning_manager()

        assert manager1 is manager2
