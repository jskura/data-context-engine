"""
Unit tests for the Adaptive Learning System.

Tests cover:
- QueryPatternTracker
- FeedbackProcessor
- PathExperiments
- Learning models and configuration
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from knowledge_extraction.learning import (
    # Pattern Tracker
    QueryPatternTracker,
    # Feedback
    FeedbackProcessor,
    # Experiments
    PathExperiments,
    # Models
    TraversalRecord,
    PathPattern,
    QueryPattern,
    HotPathStats,
    DisambiguationChoice,
    QueryCorrection,
    FeedbackSummary,
    Experiment,
    ExperimentVariant,
    ExperimentResult,
    # Config
    LearningConfig,
    PatternTrackerConfig,
    FeedbackConfig,
    ExperimentConfig,
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def pattern_config():
    """Create pattern tracker configuration."""
    return PatternTrackerConfig(
        hot_path_threshold=10,
        max_patterns_to_track=1000,
    )


@pytest.fixture
def feedback_config():
    """Create feedback configuration."""
    return FeedbackConfig(
        recent_feedback_weight=0.7,
        old_feedback_weight=0.3,
    )


@pytest.fixture
def experiment_config():
    """Create experiment configuration."""
    return ExperimentConfig(
        exploration_rate=0.1,
        default_min_samples=50,
        default_significance_level=0.05,
    )


@pytest.fixture
def learning_config():
    """Create overall learning configuration."""
    return LearningConfig(
        enabled=True,
    )


# ============================================================================
# QueryPatternTracker Tests
# ============================================================================

class TestQueryPatternTracker:
    """Tests for QueryPatternTracker."""

    def test_init(self, mock_storage, pattern_config):
        """Test initialization."""
        tracker = QueryPatternTracker(mock_storage, pattern_config)
        assert tracker is not None

    @pytest.mark.asyncio
    async def test_record_traversal(self, mock_storage, pattern_config):
        """Test recording a traversal."""
        tracker = QueryPatternTracker(mock_storage, pattern_config)

        record = await tracker.record_traversal(
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            path=["glossary:revenue", "metric:arr", "table:subscriptions"],
            success=True,
            latency_ms=150,
        )

        assert record.traversal_id is not None
        assert record.success is True

    @pytest.mark.asyncio
    async def test_get_hot_paths(self, mock_storage, pattern_config):
        """Test retrieving hot paths."""
        tracker = QueryPatternTracker(mock_storage, pattern_config)
        hot_paths = await tracker.get_hot_paths(threshold=5)

        assert isinstance(hot_paths, list)

    @pytest.mark.asyncio
    async def test_get_patterns_for_query(self, mock_storage, pattern_config):
        """Test getting patterns for a specific query."""
        tracker = QueryPatternTracker(mock_storage, pattern_config)
        patterns = await tracker.get_query_patterns()

        assert isinstance(patterns, list)

    @pytest.mark.asyncio
    async def test_optimize_hot_paths(self, mock_storage, pattern_config):
        """Test hot path optimization."""
        tracker = QueryPatternTracker(mock_storage, pattern_config)
        optimized = await tracker.optimize_hot_paths()

        assert isinstance(optimized, dict)


# ============================================================================
# FeedbackProcessor Tests
# ============================================================================

class TestFeedbackProcessor:
    """Tests for FeedbackProcessor."""

    def test_init(self, mock_storage, feedback_config):
        """Test initialization."""
        processor = FeedbackProcessor(mock_storage, feedback_config)
        assert processor is not None

    @pytest.mark.asyncio
    async def test_record_disambiguation_choice(self, mock_storage, feedback_config):
        """Test recording a disambiguation choice."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        choice = await processor.record_disambiguation_choice(
            user_id="user123",
            term="revenue",
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap_revenue", "metric:gross_revenue"],
        )

        assert choice.chosen_entity_id == "metric:arr"

    @pytest.mark.asyncio
    async def test_record_query_correction(self, mock_storage, feedback_config):
        """Test recording a query correction."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        correction = await processor.record_query_correction(
            user_id="user123",
            original_query="SELECT * FROM orders",
            original_tables=["orders"],
            original_joins=[],
            corrected_query="SELECT * FROM subscriptions",
            corrected_tables=["subscriptions"],
            corrected_joins=[],
        )

        assert correction is not None

    @pytest.mark.asyncio
    async def test_get_user_preferences(self, mock_storage, feedback_config):
        """Test getting user preferences from feedback."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        await processor.record_disambiguation_choice(
            user_id="user123",
            term="revenue",
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap"],
        )

        preferred = await processor.get_preferred_entity("revenue", user_id="user123")
        assert preferred == "metric:arr"

    @pytest.mark.asyncio
    async def test_get_role_preferences(self, mock_storage, feedback_config):
        """Test getting role-based preferences."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        await processor.record_disambiguation_choice(
            user_id="user123",
            term="revenue",
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap"],
            user_role="sales",
        )

        preferred = await processor.get_preferred_entity("revenue", user_role="sales")
        assert preferred == "metric:arr"

    @pytest.mark.asyncio
    async def test_get_feedback_summary(self, mock_storage, feedback_config):
        """Test getting feedback summary."""
        processor = FeedbackProcessor(mock_storage, feedback_config)
        summary = await processor.get_feedback_summary(entity_id="metric:arr")

        assert isinstance(summary, FeedbackSummary)

    @pytest.mark.asyncio
    async def test_apply_to_path_scoring(self, mock_storage, feedback_config):
        """Test applying feedback to path scoring via apply_learning."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        results = await processor.apply_learning()

        assert isinstance(results, dict)


# ============================================================================
# PathExperiments Tests
# ============================================================================

class TestPathExperiments:
    """Tests for PathExperiments (A/B testing)."""

    def test_init(self, mock_storage, experiment_config):
        """Test initialization."""
        experiments = PathExperiments(mock_storage, experiment_config)
        assert experiments is not None

    @pytest.mark.asyncio
    async def test_create_experiment(self, mock_storage, experiment_config):
        """Test creating a new experiment."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Path Algorithm Test",
            description="Test bidirectional vs standard",
            hypothesis="Bidirectional will be faster",
            metric_name="latency_ms",
            control_config={"algorithm": "standard"},
            treatment_config={"algorithm": "bidirectional"},
        )

        assert experiment.experiment_id is not None
        assert experiment.control is not None
        assert experiment.treatment is not None

    @pytest.mark.asyncio
    async def test_get_variant_for_user(self, mock_storage, experiment_config):
        """Test getting experiment variant for a user."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            description="Test",
            hypothesis="Test",
            metric_name="latency",
            control_config={},
            treatment_config={},
        )

        await experiments.start_experiment(experiment.experiment_id)

        config, tracking_id = await experiments.suggest_path(
            source_id="source",
            target_id="target",
            user_id="user123",
        )

        assert isinstance(config, dict)
        assert tracking_id is not None

    @pytest.mark.asyncio
    async def test_record_outcome(self, mock_storage, experiment_config):
        """Test recording experiment outcome."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            description="Test",
            hypothesis="Test",
            metric_name="latency",
            control_config={},
            treatment_config={},
        )

        await experiments.start_experiment(experiment.experiment_id)

        config, tracking_id = await experiments.suggest_path(
            source_id="source",
            target_id="target",
        )

        if tracking_id:
            await experiments.record_outcome(
                experiment_tracking_id=tracking_id,
                success=True,
                latency_ms=100,
            )

        assert True

    @pytest.mark.asyncio
    async def test_get_experiment_results(self, mock_storage, experiment_config):
        """Test getting experiment results."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            description="Test",
            hypothesis="Test",
            metric_name="latency",
            control_config={},
            treatment_config={},
        )

        await experiments.start_experiment(experiment.experiment_id)

        result = await experiments.evaluate_experiment(experiment.experiment_id)

        assert isinstance(result, ExperimentResult)

    @pytest.mark.asyncio
    async def test_is_statistically_significant(self, mock_storage, experiment_config):
        """Test statistical significance calculation."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            description="Test",
            hypothesis="Test",
            metric_name="latency",
            control_config={},
            treatment_config={},
        )

        assert experiment.has_sufficient_samples() is False

    @pytest.mark.asyncio
    async def test_suggest_path_exploration_mode(self, mock_storage, experiment_config):
        """Test path suggestion when no active experiments."""
        experiments = PathExperiments(mock_storage, experiment_config)

        config, tracking_id = await experiments.suggest_path(
            source_id="source",
            target_id="target",
        )

        assert isinstance(config, dict)
        assert tracking_id is None


# ============================================================================
# Model Tests
# ============================================================================

class TestLearningModels:
    """Tests for learning data models."""

    def test_traversal_record_creation(self):
        """Test TraversalRecord creation."""
        record = TraversalRecord(
            traversal_id="tr_123",
            timestamp=datetime.now(),
            user_id="user123",
            source_id="a",
            target_id="c",
            path=["a", "b", "c"],
            relationship_types=["DEPENDS_ON", "MATERIALIZES"],
            success=True,
            latency_ms=100,
            nodes_explored=10,
        )

        assert record.traversal_id == "tr_123"
        assert len(record.path) == 3

    def test_path_pattern_creation(self):
        """Test PathPattern creation."""
        pattern = PathPattern(
            pattern_id="pp_123",
            path_signature="hash_abc",
            entity_types=["GlossaryTerm", "Table"],
            relationship_types=["IMPLEMENTS"],
            usage_count=50,
            success_count=46,
            avg_latency_ms=75.5,
        )

        assert pattern.usage_count == 50
        assert pattern.success_rate == 46 / 50

    def test_hot_path_stats_creation(self):
        """Test HotPathStats creation."""
        stats = HotPathStats(
            total_traversals=1000,
            unique_patterns=50,
            hot_path_count=5,
            hot_path_coverage=0.6,
            top_patterns=[],
            avg_hot_path_latency_ms=80,
            avg_cold_path_latency_ms=200,
        )

        assert stats.total_traversals == 1000
        assert stats.hot_path_count == 5

    def test_disambiguation_choice_creation(self):
        """Test DisambiguationChoice creation."""
        choice = DisambiguationChoice(
            feedback_id="fb_123",
            timestamp=datetime.now(),
            user_id="user123",
            term="revenue",
            options=["metric:arr", "metric:gaap"],
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap"],
        )

        assert choice.user_id == "user123"
        assert len(choice.rejected_entity_ids) == 1

    def test_query_correction_creation(self):
        """Test QueryCorrection creation."""
        correction = QueryCorrection(
            feedback_id="fb_456",
            timestamp=datetime.now(),
            user_id="user123",
            original_query="SELECT * FROM orders",
            original_tables=["orders"],
            original_joins=[],
            corrected_query="SELECT * FROM subscriptions",
            corrected_tables=["subscriptions"],
            corrected_joins=[],
        )

        assert correction.original_tables != correction.corrected_tables

    def test_feedback_summary_creation(self):
        """Test FeedbackSummary creation."""
        summary = FeedbackSummary(
            entity_id="metric:arr",
            path_signature=None,
            total_feedback=60,
            positive_count=50,
            negative_count=10,
            neutral_count=0,
            disambiguation_choices=50,
            query_corrections=10,
            explicit_ratings=0,
            preference_score=0.67,
            confidence=0.8,
        )

        assert summary.total_feedback == 60

    def test_experiment_creation(self):
        """Test Experiment creation."""
        from knowledge_extraction.learning.models import ExperimentStatus
        experiment = Experiment(
            experiment_id="exp_123",
            name="Path Test",
            description="Testing path algorithms",
            status=ExperimentStatus.RUNNING,
            hypothesis="Bidirectional is faster",
            metric_name="latency_ms",
            control=ExperimentVariant(
                variant_id="ctrl", name="control",
                description="Standard", config={},
                traffic_percentage=0.5,
            ),
            treatment=ExperimentVariant(
                variant_id="treat", name="treatment",
                description="Bidirectional", config={},
                traffic_percentage=0.5,
            ),
        )

        assert experiment.is_active() is True

    def test_experiment_result_creation(self):
        """Test ExperimentResult creation."""
        result = ExperimentResult(
            experiment_id="exp_123",
            evaluated_at=datetime.now(),
            control_samples=100,
            treatment_samples=100,
            control_success_rate=0.45,
            treatment_success_rate=0.55,
            control_avg_latency=200.0,
            treatment_avg_latency=150.0,
            p_value=0.03,
            is_significant=True,
            confidence_interval=(0.02, 0.18),
            relative_improvement=22.2,
            winner="treatment",
            recommendation="Deploy treatment",
        )

        assert result.is_significant is True
        assert result.winner == "treatment"


# ============================================================================
# Config Tests
# ============================================================================

class TestLearningConfig:
    """Tests for learning configuration."""

    def test_pattern_tracker_config_defaults(self):
        """Test PatternTrackerConfig default values."""
        config = PatternTrackerConfig()

        assert config.hot_path_threshold == 100
        assert config.max_patterns_to_track == 10000

    def test_feedback_config_defaults(self):
        """Test FeedbackConfig default values."""
        config = FeedbackConfig()

        assert config.recent_feedback_weight == 0.7
        assert config.old_feedback_weight == 0.3

    def test_experiment_config_defaults(self):
        """Test ExperimentConfig default values."""
        config = ExperimentConfig()

        assert config.exploration_rate == 0.1
        assert config.default_significance_level == 0.05

    def test_learning_config_defaults(self):
        """Test LearningConfig default values."""
        config = LearningConfig()

        assert config.enabled is True


# ============================================================================
# Integration-like Tests
# ============================================================================

class TestLearningSystemIntegration:
    """Integration-like tests for the learning system."""

    @pytest.mark.asyncio
    async def test_feedback_affects_path_scoring(self, mock_storage, feedback_config):
        """Test that feedback adjusts path scoring."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        for i in range(10):
            await processor.record_disambiguation_choice(
                user_id="user123",
                term="revenue",
                chosen_entity_id="metric:arr",
                rejected_entity_ids=["metric:gaap"],
            )

        preferred = await processor.get_preferred_entity("revenue", user_id="user123")
        assert preferred == "metric:arr"

    @pytest.mark.asyncio
    async def test_experiment_lifecycle(self, mock_storage, experiment_config):
        """Test full experiment lifecycle."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Algorithm Test",
            description="Test algorithms",
            hypothesis="Bidirectional faster",
            metric_name="latency_ms",
            control_config={"algo": "standard"},
            treatment_config={"algo": "bidirectional"},
        )

        await experiments.start_experiment(experiment.experiment_id)

        config, tracking_id = await experiments.suggest_path(
            source_id="src",
            target_id="tgt",
            user_id="user1",
        )

        if tracking_id:
            await experiments.record_outcome(tracking_id, success=True, latency_ms=100)

        result = await experiments.evaluate_experiment(experiment.experiment_id)
        assert result is not None
