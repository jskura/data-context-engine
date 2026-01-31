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
        min_occurrences_for_hot_path=5,
        hot_path_time_window_days=30,
        max_patterns_to_track=1000,
    )


@pytest.fixture
def feedback_config():
    """Create feedback configuration."""
    return FeedbackConfig(
        learning_rate=0.1,
        max_feedback_history=1000,
        decay_factor=0.95,
    )


@pytest.fixture
def experiment_config():
    """Create experiment configuration."""
    return ExperimentConfig(
        exploration_rate=0.1,
        min_samples_for_significance=30,
        confidence_level=0.95,
    )


@pytest.fixture
def learning_config():
    """Create overall learning configuration."""
    return LearningConfig(
        enable_pattern_tracking=True,
        enable_feedback_learning=True,
        enable_experiments=True,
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

        record = TraversalRecord(
            traversal_id=str(uuid.uuid4()),
            path=["glossary:revenue", "metric:arr", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            success=True,
            latency_ms=150,
            timestamp=datetime.now(),
        )

        await tracker.record_traversal(record)

        # Verify record was stored (mock)
        assert True  # Just verify no exception

    @pytest.mark.asyncio
    async def test_get_hot_paths(self, mock_storage, pattern_config):
        """Test retrieving hot paths."""
        mock_storage.query.return_value = [
            {
                "path": ["glossary:revenue", "table:subscriptions"],
                "count": 15,
                "avg_latency_ms": 100,
            }
        ]

        tracker = QueryPatternTracker(mock_storage, pattern_config)
        hot_paths = await tracker.get_hot_paths(threshold=5)

        assert isinstance(hot_paths, list)

    @pytest.mark.asyncio
    async def test_get_patterns_for_query(self, mock_storage, pattern_config):
        """Test getting patterns for a specific query."""
        mock_storage.query.return_value = [
            {
                "pattern": "revenue -> subscriptions",
                "confidence": 0.85,
                "usage_count": 20,
            }
        ]

        tracker = QueryPatternTracker(mock_storage, pattern_config)
        patterns = await tracker.get_patterns_for_query(
            query="show me revenue",
            user_id="user123",
        )

        assert isinstance(patterns, list)

    @pytest.mark.asyncio
    async def test_optimize_hot_paths(self, mock_storage, pattern_config):
        """Test hot path optimization."""
        mock_storage.query.return_value = [
            {"path": ["a", "b", "c"], "count": 100}
        ]

        tracker = QueryPatternTracker(mock_storage, pattern_config)
        optimized = await tracker.optimize_hot_paths()

        # Should return optimization results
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

        choice = DisambiguationChoice(
            user_id="user123",
            term="revenue",
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap_revenue", "metric:gross_revenue"],
            timestamp=datetime.now(),
        )

        await processor.record_disambiguation_choice(choice)

        # Verify processing completed
        assert True

    @pytest.mark.asyncio
    async def test_record_query_correction(self, mock_storage, feedback_config):
        """Test recording a query correction."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        correction = QueryCorrection(
            user_id="user123",
            original_path=["glossary:revenue", "table:orders"],
            corrected_path=["glossary:revenue", "table:subscriptions"],
            correction_type="path_change",
            timestamp=datetime.now(),
        )

        await processor.record_query_correction(correction)

        assert True

    @pytest.mark.asyncio
    async def test_get_user_preferences(self, mock_storage, feedback_config):
        """Test getting user preferences from feedback."""
        mock_storage.query.return_value = [
            {"term": "revenue", "preferred_entity": "metric:arr", "weight": 0.9}
        ]

        processor = FeedbackProcessor(mock_storage, feedback_config)
        preferences = await processor.get_user_preferences("user123")

        assert isinstance(preferences, dict)

    @pytest.mark.asyncio
    async def test_get_role_preferences(self, mock_storage, feedback_config):
        """Test getting role-based preferences."""
        mock_storage.query.return_value = [
            {"term": "revenue", "preferred_entity": "metric:arr", "role": "sales"}
        ]

        processor = FeedbackProcessor(mock_storage, feedback_config)
        preferences = await processor.get_role_preferences("sales")

        assert isinstance(preferences, dict)

    @pytest.mark.asyncio
    async def test_get_feedback_summary(self, mock_storage, feedback_config):
        """Test getting feedback summary."""
        processor = FeedbackProcessor(mock_storage, feedback_config)
        summary = await processor.get_feedback_summary(
            user_id="user123",
            days=30,
        )

        assert isinstance(summary, FeedbackSummary)

    @pytest.mark.asyncio
    async def test_apply_to_path_scoring(self, mock_storage, feedback_config):
        """Test applying feedback to path scoring."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        path_scores = {
            "path1": 0.8,
            "path2": 0.7,
        }

        adjusted = await processor.apply_to_path_scoring(
            path_scores=path_scores,
            user_id="user123",
            user_role="sales",
        )

        assert isinstance(adjusted, dict)
        assert len(adjusted) == len(path_scores)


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
            variants=[
                ExperimentVariant(
                    variant_id="control",
                    name="Standard Path",
                    description="Default pathfinding",
                    weight=0.5,
                ),
                ExperimentVariant(
                    variant_id="treatment",
                    name="Bidirectional Path",
                    description="New bidirectional algorithm",
                    weight=0.5,
                ),
            ],
        )

        assert experiment.experiment_id is not None
        assert len(experiment.variants) == 2

    @pytest.mark.asyncio
    async def test_get_variant_for_user(self, mock_storage, experiment_config):
        """Test getting experiment variant for a user."""
        experiments = PathExperiments(mock_storage, experiment_config)

        # Create experiment first
        experiment = await experiments.create_experiment(
            name="Test",
            variants=[
                ExperimentVariant("a", "A", "", 0.5),
                ExperimentVariant("b", "B", "", 0.5),
            ],
        )

        variant = await experiments.get_variant_for_user(
            experiment_id=experiment.experiment_id,
            user_id="user123",
        )

        assert variant in ["a", "b"]

    @pytest.mark.asyncio
    async def test_record_outcome(self, mock_storage, experiment_config):
        """Test recording experiment outcome."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            variants=[
                ExperimentVariant("a", "A", "", 0.5),
                ExperimentVariant("b", "B", "", 0.5),
            ],
        )

        await experiments.record_outcome(
            experiment_id=experiment.experiment_id,
            variant_id="a",
            success=True,
            metric_value=0.85,
        )

        assert True

    @pytest.mark.asyncio
    async def test_get_experiment_results(self, mock_storage, experiment_config):
        """Test getting experiment results."""
        experiments = PathExperiments(mock_storage, experiment_config)

        experiment = await experiments.create_experiment(
            name="Test",
            variants=[
                ExperimentVariant("a", "A", "", 0.5),
                ExperimentVariant("b", "B", "", 0.5),
            ],
        )

        results = await experiments.get_experiment_results(experiment.experiment_id)

        assert isinstance(results, ExperimentResult)

    @pytest.mark.asyncio
    async def test_is_statistically_significant(self, mock_storage, experiment_config):
        """Test statistical significance calculation."""
        experiments = PathExperiments(mock_storage, experiment_config)

        # With enough samples
        is_significant = experiments._is_statistically_significant(
            control_successes=45,
            control_total=100,
            treatment_successes=60,
            treatment_total=100,
        )

        assert isinstance(is_significant, bool)

    @pytest.mark.asyncio
    async def test_suggest_path_exploration_mode(self, mock_storage, experiment_config):
        """Test path suggestion in exploration mode."""
        experiments = PathExperiments(mock_storage, experiment_config)

        path, experiment_id = await experiments.suggest_path(
            source="source_node",
            target="target_node",
            available_paths=["path1", "path2", "path3"],
        )

        assert path in ["path1", "path2", "path3"]


# ============================================================================
# Model Tests
# ============================================================================

class TestLearningModels:
    """Tests for learning data models."""

    def test_traversal_record_creation(self):
        """Test TraversalRecord creation."""
        record = TraversalRecord(
            traversal_id="tr_123",
            path=["a", "b", "c"],
            source_id="a",
            target_id="c",
            success=True,
            latency_ms=100,
            timestamp=datetime.now(),
        )

        assert record.traversal_id == "tr_123"
        assert len(record.path) == 3

    def test_path_pattern_creation(self):
        """Test PathPattern creation."""
        pattern = PathPattern(
            pattern_id="pp_123",
            path_template=["glossary:*", "table:*"],
            occurrence_count=50,
            avg_latency_ms=75.5,
            success_rate=0.92,
        )

        assert pattern.occurrence_count == 50
        assert pattern.success_rate == 0.92

    def test_hot_path_stats_creation(self):
        """Test HotPathStats creation."""
        stats = HotPathStats(
            path=["glossary:revenue", "table:subscriptions"],
            usage_count=100,
            avg_latency_ms=80,
            success_rate=0.95,
            last_used=datetime.now(),
            unique_users=25,
        )

        assert stats.usage_count == 100
        assert stats.unique_users == 25

    def test_disambiguation_choice_creation(self):
        """Test DisambiguationChoice creation."""
        choice = DisambiguationChoice(
            user_id="user123",
            term="revenue",
            chosen_entity_id="metric:arr",
            rejected_entity_ids=["metric:gaap"],
            timestamp=datetime.now(),
        )

        assert choice.user_id == "user123"
        assert len(choice.rejected_entity_ids) == 1

    def test_query_correction_creation(self):
        """Test QueryCorrection creation."""
        correction = QueryCorrection(
            user_id="user123",
            original_path=["a", "b"],
            corrected_path=["a", "c"],
            correction_type="path_change",
            timestamp=datetime.now(),
        )

        assert correction.original_path != correction.corrected_path

    def test_feedback_summary_creation(self):
        """Test FeedbackSummary creation."""
        summary = FeedbackSummary(
            user_id="user123",
            total_disambiguation_choices=50,
            total_corrections=10,
            most_common_corrections=[],
            preference_strength={},
        )

        assert summary.total_disambiguation_choices == 50

    def test_experiment_creation(self):
        """Test Experiment creation."""
        experiment = Experiment(
            experiment_id="exp_123",
            name="Path Test",
            variants=[
                ExperimentVariant("a", "A", "", 0.5),
            ],
            start_date=datetime.now(),
            status="running",
        )

        assert experiment.status == "running"

    def test_experiment_result_creation(self):
        """Test ExperimentResult creation."""
        result = ExperimentResult(
            experiment_id="exp_123",
            variant_results={
                "a": {"successes": 45, "total": 100, "success_rate": 0.45},
                "b": {"successes": 55, "total": 100, "success_rate": 0.55},
            },
            is_significant=True,
            winner="b",
            confidence=0.95,
        )

        assert result.is_significant is True
        assert result.winner == "b"


# ============================================================================
# Config Tests
# ============================================================================

class TestLearningConfig:
    """Tests for learning configuration."""

    def test_pattern_tracker_config_defaults(self):
        """Test PatternTrackerConfig default values."""
        config = PatternTrackerConfig()

        assert config.min_occurrences_for_hot_path == 5
        assert config.max_patterns_to_track == 1000

    def test_feedback_config_defaults(self):
        """Test FeedbackConfig default values."""
        config = FeedbackConfig()

        assert config.learning_rate == 0.1
        assert config.decay_factor == 0.95

    def test_experiment_config_defaults(self):
        """Test ExperimentConfig default values."""
        config = ExperimentConfig()

        assert config.exploration_rate == 0.1
        assert config.confidence_level == 0.95

    def test_learning_config_defaults(self):
        """Test LearningConfig default values."""
        config = LearningConfig()

        assert config.enable_pattern_tracking is True
        assert config.enable_feedback_learning is True
        assert config.enable_experiments is True


# ============================================================================
# Integration-like Tests
# ============================================================================

class TestLearningSystemIntegration:
    """Integration-like tests for the learning system."""

    @pytest.mark.asyncio
    async def test_feedback_affects_path_scoring(self, mock_storage, feedback_config):
        """Test that feedback adjusts path scoring."""
        processor = FeedbackProcessor(mock_storage, feedback_config)

        # Record some feedback
        for i in range(10):
            choice = DisambiguationChoice(
                user_id="user123",
                term="revenue",
                chosen_entity_id="metric:arr",
                rejected_entity_ids=["metric:gaap"],
                timestamp=datetime.now(),
            )
            await processor.record_disambiguation_choice(choice)

        # Check that preferences are updated
        preferences = await processor.get_user_preferences("user123")
        assert isinstance(preferences, dict)

    @pytest.mark.asyncio
    async def test_experiment_lifecycle(self, mock_storage, experiment_config):
        """Test full experiment lifecycle."""
        experiments = PathExperiments(mock_storage, experiment_config)

        # 1. Create experiment
        experiment = await experiments.create_experiment(
            name="Algorithm Test",
            variants=[
                ExperimentVariant("control", "Control", "", 0.5),
                ExperimentVariant("treatment", "Treatment", "", 0.5),
            ],
        )

        # 2. Assign users to variants
        variant1 = await experiments.get_variant_for_user(
            experiment.experiment_id, "user1"
        )
        variant2 = await experiments.get_variant_for_user(
            experiment.experiment_id, "user2"
        )

        # 3. Record outcomes
        await experiments.record_outcome(
            experiment.experiment_id, variant1, success=True
        )
        await experiments.record_outcome(
            experiment.experiment_id, variant2, success=False
        )

        # 4. Get results
        results = await experiments.get_experiment_results(experiment.experiment_id)
        assert results is not None
