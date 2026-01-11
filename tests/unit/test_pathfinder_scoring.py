"""
Unit tests for the pathfinder scoring module.

Tests cover:
- PathScoringConfig: Configuration validation
- PathScorer: Path scoring logic
- PathScore: Score data structure
"""

import pytest
from dataclasses import asdict

from knowledge_extraction.pathfinder.scoring import (
    PathScorer,
    PathScoringConfig,
    PathScore,
)


class TestPathScoringConfig:
    """Tests for PathScoringConfig."""

    def test_default_weights_sum_to_one(self):
        """Default weights should sum to 1.0."""
        config = PathScoringConfig()

        total = (
            config.hops_weight +
            config.strength_weight +
            config.quality_weight +
            config.freshness_weight +
            config.usage_weight
        )

        assert abs(total - 1.0) < 0.001

    def test_custom_weights_must_sum_to_one(self):
        """Custom weights that don't sum to 1.0 should raise error."""
        with pytest.raises(ValueError, match="must sum to 1.0"):
            PathScoringConfig(
                hops_weight=0.5,
                strength_weight=0.3,
                quality_weight=0.1,
                freshness_weight=0.05,
                usage_weight=0.1  # Total = 1.05
            )

    def test_valid_custom_config(self):
        """Valid custom config should be accepted."""
        config = PathScoringConfig(
            hops_weight=0.2,
            strength_weight=0.4,
            quality_weight=0.2,
            freshness_weight=0.1,
            usage_weight=0.1
        )

        assert config.strength_weight == 0.4


class TestPathScorer:
    """Tests for PathScorer."""

    @pytest.fixture
    def scorer(self):
        """Create a scorer with default config."""
        return PathScorer()

    @pytest.fixture
    def high_strength_scorer(self):
        """Create a scorer that heavily weights strength."""
        config = PathScoringConfig(
            hops_weight=0.1,
            strength_weight=0.6,
            quality_weight=0.1,
            freshness_weight=0.1,
            usage_weight=0.1
        )
        return PathScorer(config)

    def test_empty_path(self, scorer):
        """Empty path should score 0."""
        score = scorer.score_path([])

        assert score.total_score == 0.0
        assert score.path_length == 0
        assert "Empty path" in score.explanation

    def test_single_hop_path(self, scorer):
        """Single hop path should have high hop score."""
        path = [
            {"source": "A", "target": "B", "strength": 0.8}
        ]

        score = scorer.score_path(path)

        assert score.path_length == 1
        # 1-hop: hop_score = 1/(1+1) = 0.5
        assert score.hop_score == 0.5
        assert score.total_score > 0

    def test_longer_path_lower_hop_score(self, scorer):
        """Longer paths should have lower hop scores."""
        short_path = [{"source": "A", "target": "B", "strength": 0.8}]
        long_path = [
            {"source": "A", "target": "B", "strength": 0.8},
            {"source": "B", "target": "C", "strength": 0.8},
            {"source": "C", "target": "D", "strength": 0.8},
        ]

        short_score = scorer.score_path(short_path)
        long_score = scorer.score_path(long_path)

        assert short_score.hop_score > long_score.hop_score

    def test_strength_score_average(self, scorer):
        """Strength score should be average of edge strengths."""
        path = [
            {"source": "A", "target": "B", "strength": 0.9},
            {"source": "B", "target": "C", "strength": 0.7},
        ]

        score = scorer.score_path(path)

        assert score.strength_score == 0.8  # (0.9 + 0.7) / 2

    def test_default_strength_when_missing(self, scorer):
        """Missing strength should use default."""
        path = [
            {"source": "A", "target": "B"},  # No strength
        ]

        score = scorer.score_path(path)

        assert score.strength_score == scorer.config.default_strength

    def test_quality_uses_minimum(self, scorer):
        """Quality score should use minimum (weakest link)."""
        path = [
            {"source": "A", "target": "B", "quality": 0.9},
            {"source": "B", "target": "C", "quality": 0.5},
        ]

        score = scorer.score_path(path)

        assert score.quality_score == 0.5

    def test_freshness_uses_minimum(self, scorer):
        """Freshness score should use minimum (oldest data)."""
        path = [
            {"source": "A", "target": "B", "freshness": 0.95},
            {"source": "B", "target": "C", "freshness": 0.6},
        ]

        score = scorer.score_path(path)

        assert score.freshness_score == 0.6

    def test_usage_score_logarithmic(self, scorer):
        """Usage score should scale logarithmically."""
        low_usage_path = [{"source": "A", "target": "B", "usage_count": 10}]
        high_usage_path = [{"source": "A", "target": "B", "usage_count": 10000}]

        low_score = scorer.score_path(low_usage_path)
        high_score = scorer.score_path(high_usage_path)

        assert high_score.usage_score > low_score.usage_score
        # High usage should not be 1000x higher (logarithmic scaling)
        assert high_score.usage_score < low_score.usage_score * 10

    def test_high_strength_path_beats_short_path(self, high_strength_scorer):
        """With high strength weight, strong paths should beat short paths."""
        short_weak_path = [
            {"source": "A", "target": "B", "strength": 0.2}
        ]
        long_strong_path = [
            {"source": "A", "target": "X", "strength": 0.95},
            {"source": "X", "target": "Y", "strength": 0.9},
            {"source": "Y", "target": "B", "strength": 0.85},
        ]

        short_score = high_strength_scorer.score_path(short_weak_path)
        long_score = high_strength_scorer.score_path(long_strong_path)

        # Strong 3-hop should beat weak 1-hop with high strength weight
        assert long_score.total_score > short_score.total_score

    def test_compare_paths(self, scorer):
        """Should rank paths by score descending."""
        paths = [
            [{"source": "A", "target": "B", "strength": 0.5}],
            [{"source": "A", "target": "B", "strength": 0.9}],
            [{"source": "A", "target": "B", "strength": 0.3}],
        ]

        ranked = scorer.compare_paths(paths)

        # Best (0.9 strength) should be first
        assert ranked[0][1].strength_score == 0.9
        # Worst (0.3 strength) should be last
        assert ranked[2][1].strength_score == 0.3

    def test_recommend_path(self, scorer):
        """Should recommend highest scoring path."""
        paths = [
            [{"source": "A", "target": "B", "strength": 0.5}],
            [{"source": "A", "target": "B", "strength": 0.9}],
        ]

        result = scorer.recommend_path(paths)

        assert result is not None
        best_path, best_score = result
        assert best_score.strength_score == 0.9

    def test_recommend_path_empty(self, scorer):
        """Should return None for empty path list."""
        result = scorer.recommend_path([])
        assert result is None

    def test_score_breakdown(self, scorer):
        """Should provide detailed breakdown for API."""
        path = [
            {"source": "A", "target": "B", "strength": 0.8, "quality": 0.9}
        ]

        breakdown = scorer.get_score_breakdown(path)

        assert "total_score" in breakdown
        assert "factors" in breakdown
        assert "strength" in breakdown["factors"]
        assert "contribution" in breakdown["factors"]["strength"]


class TestPathScore:
    """Tests for PathScore data class."""

    def test_path_score_creation(self):
        """Should create PathScore with all fields."""
        score = PathScore(
            total_score=0.75,
            hop_score=0.5,
            strength_score=0.8,
            quality_score=0.9,
            freshness_score=0.85,
            usage_score=0.3,
            path_length=2,
            explanation="2-hop path, strong usage pattern"
        )

        assert score.total_score == 0.75
        assert score.path_length == 2

    def test_path_score_default_explanation(self):
        """Explanation should have default empty string."""
        score = PathScore(
            total_score=0.5,
            hop_score=0.5,
            strength_score=0.5,
            quality_score=0.5,
            freshness_score=0.5,
            usage_score=0.0,
            path_length=1
        )

        assert score.explanation == ""


class TestPathScorerIntegration:
    """Integration tests for realistic scenarios."""

    @pytest.fixture
    def scorer(self):
        return PathScorer()

    def test_real_world_path_comparison(self, scorer):
        """Test comparing paths like in real usage."""
        # Direct path but weak (rarely used together)
        direct_weak = [
            {"source": "customers", "target": "orders", "strength": 0.2, "quality": 0.9}
        ]

        # Indirect path but strong (frequently used)
        indirect_strong = [
            {"source": "customers", "target": "customer_metrics", "strength": 0.95, "quality": 0.95},
            {"source": "customer_metrics", "target": "orders", "strength": 0.9, "quality": 0.9}
        ]

        direct_score = scorer.score_path(direct_weak)
        indirect_score = scorer.score_path(indirect_strong)

        # Indirect strong path should score competitively due to strength
        # The exact winner depends on weights, but both should be reasonable
        assert direct_score.total_score > 0.3
        assert indirect_score.total_score > 0.3

    def test_explain_recommendation(self, scorer):
        """Explanations should be human-readable."""
        path = [
            {"source": "A", "target": "B", "strength": 0.9, "usage_count": 1000}
        ]

        score = scorer.score_path(path)

        # Explanation should mention notable factors
        assert "hop" in score.explanation.lower() or "Score" in score.explanation
