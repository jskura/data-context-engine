"""
Tests for ConfidenceAdjuster.

Tests the Bayesian confidence adjustment formula and batch processing.
"""

import pytest
import math
from unittest.mock import MagicMock, AsyncMock, patch

from knowledge_extraction.learning.confidence_adjuster import (
    ConfidenceAdjuster,
    AdjustmentResult,
    SIGNAL_VALUES,
)


class TestComputeAdjustment:
    """Tests for the pure _compute_adjustment function."""

    def test_positive_signal_increases_confidence(self):
        """Positive feedback should increase confidence."""
        current = 0.5
        new = ConfidenceAdjuster._compute_adjustment(current, "positive")
        assert new > current

    def test_negative_signal_decreases_confidence(self):
        """Negative feedback should decrease confidence."""
        current = 0.5
        new = ConfidenceAdjuster._compute_adjustment(current, "negative")
        assert new < current

    def test_correction_signal_value_is_0_3(self):
        """Correction signal should use 0.3 value."""
        assert SIGNAL_VALUES["correction"] == 0.3

    def test_correction_moves_toward_0_3(self):
        """Correction signal should move confidence toward 0.3."""
        high = ConfidenceAdjuster._compute_adjustment(0.9, "correction")
        assert high < 0.9  # Moves down toward 0.3

        low = ConfidenceAdjuster._compute_adjustment(0.1, "correction")
        assert low > 0.1  # Moves up toward 0.3

    def test_prior_weight_is_max_10_feedback_count(self):
        """prior_weight = max(10, feedback_count)."""
        # With feedback_count=5, prior_weight=10 (capped at 10)
        r1 = ConfidenceAdjuster._compute_adjustment(0.5, "positive", feedback_count=5)
        # With feedback_count=20, prior_weight=20
        r2 = ConfidenceAdjuster._compute_adjustment(0.5, "positive", feedback_count=20)
        # Higher feedback_count means prior has more weight, so less change
        assert abs(r1 - 0.5) > abs(r2 - 0.5)

    def test_democratic_sqrt_weighting(self):
        """feedback_weight = sqrt(distinct_user_count)."""
        # More users = more weight to feedback signal
        r1 = ConfidenceAdjuster._compute_adjustment(
            0.5, "positive", distinct_user_count=1
        )
        r4 = ConfidenceAdjuster._compute_adjustment(
            0.5, "positive", distinct_user_count=4
        )
        r9 = ConfidenceAdjuster._compute_adjustment(
            0.5, "positive", distinct_user_count=9
        )
        # More users should push confidence higher (toward 1.0 for positive)
        assert r1 < r4 < r9

    def test_clamp_lower_bound(self):
        """Confidence should never go below 0.05."""
        result = ConfidenceAdjuster._compute_adjustment(
            0.05, "negative", feedback_count=1, distinct_user_count=100
        )
        assert result >= 0.05

    def test_clamp_upper_bound(self):
        """Confidence should never go above 1.0."""
        result = ConfidenceAdjuster._compute_adjustment(
            0.99, "positive", feedback_count=1, distinct_user_count=100
        )
        assert result <= 1.0

    def test_worked_example_0_85(self):
        """Test the worked example from the TDD: 0.85 → ~0.8636."""
        # current=0.85, signal=positive, feedback_count=10, users=1
        # prior_weight = max(10, 10) = 10
        # feedback_weight = sqrt(1) = 1
        # new = (0.85 * 10 + 1.0 * 1) / (10 + 1) = 9.5 / 11 = 0.8636...
        result = ConfidenceAdjuster._compute_adjustment(
            0.85, "positive", feedback_count=10, distinct_user_count=1
        )
        assert abs(result - 0.8636) < 0.001

    def test_unknown_signal_uses_0_5(self):
        """Unknown signals should use 0.5 as default."""
        result = ConfidenceAdjuster._compute_adjustment(0.5, "unknown_signal")
        # With signal_value=0.5, result should be very close to 0.5
        assert abs(result - 0.5) < 0.05

    def test_zero_initial_confidence(self):
        """Should handle zero initial confidence."""
        result = ConfidenceAdjuster._compute_adjustment(
            0.0, "positive", feedback_count=1, distinct_user_count=1
        )
        assert result >= 0.05
        assert result > 0.0

    def test_formula_math(self):
        """Verify the formula directly."""
        current = 0.7
        signal = "positive"
        feedback_count = 15
        user_count = 4

        prior_weight = max(10, feedback_count)  # 15
        feedback_weight = math.sqrt(user_count)  # 2.0
        signal_value = SIGNAL_VALUES[signal]  # 1.0

        expected = (current * prior_weight + signal_value * feedback_weight) / (
            prior_weight + feedback_weight
        )
        expected = max(0.05, min(1.0, expected))

        result = ConfidenceAdjuster._compute_adjustment(
            current, signal, feedback_count, user_count
        )
        assert abs(result - expected) < 0.0001


class TestAdjustRelationship:
    """Tests for single relationship adjustment."""

    @pytest.mark.asyncio
    async def test_adjust_existing_relationship(self):
        """Should adjust confidence of an existing relationship."""
        storage = MagicMock()
        storage.query.side_effect = [
            [{"confidence": 0.8}],  # GET current
            None,  # SET new
        ]

        adjuster = ConfidenceAdjuster(storage)
        new_conf = await adjuster.adjust_relationship(
            "src", "tgt", "DERIVES_FROM", "positive"
        )

        assert new_conf > 0.8
        assert storage.query.call_count == 2

    @pytest.mark.asyncio
    async def test_adjust_missing_relationship_returns_0(self):
        """Should return 0.0 when relationship doesn't exist."""
        storage = MagicMock()
        storage.query.return_value = []

        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.adjust_relationship(
            "src", "tgt", "DERIVES_FROM", "positive"
        )

        assert result == 0.0


class TestProcessPendingFeedback:
    """Tests for batch processing."""

    @pytest.mark.asyncio
    async def test_empty_feedback_returns_empty_result(self):
        """Should return empty result when no unprocessed feedback."""
        storage = MagicMock()
        storage.query.return_value = []

        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.process_pending_feedback()

        assert result.processed == 0
        assert result.adjusted == 0

    @pytest.mark.asyncio
    async def test_processes_feedback_with_relationship(self):
        """Should process feedback that references a relationship."""
        storage = MagicMock()
        # get_unprocessed_feedback returns flat property rows now
        storage.query.side_effect = [
            # get_unprocessed_feedback
            [{
                "feedback_id": "fb1",
                "about_source_id": "src1",
                "about_target_id": "tgt1",
                "about_rel_type": "DERIVES_FROM",
                "signal": "positive",
                "user_id": "user1",
            }],
            # adjust_relationship - GET current confidence
            [{"confidence": 0.7}],
            # adjust_relationship - SET new confidence
            None,
            # mark_processed
            [{"updated": 1}],
        ]

        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.process_pending_feedback(batch_size=10)

        assert result.processed == 1
        assert result.adjusted == 1
        assert result.errors == []

    @pytest.mark.asyncio
    async def test_skips_feedback_without_relationship(self):
        """Should skip feedback that doesn't reference a relationship."""
        storage = MagicMock()
        storage.query.side_effect = [
            # get_unprocessed_feedback - no relationship info
            [{"f": {
                "feedback_id": "fb1",
                "signal": "positive",
                "user_id": "user1",
            }}],
            # mark_processed
            [{"updated": 1}],
        ]

        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.process_pending_feedback()

        assert result.processed == 1
        assert result.skipped == 1
        assert result.adjusted == 0
