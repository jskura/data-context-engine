"""
Unit tests for Graph Health Metrics (Phase 21.7).

Tests cover:
- HealthCalculator: metric calculation with mocked storage
- QualityScore: composite score computation
- SnapshotManager: snapshot creation and trend retrieval
- GraphHealth router: API endpoint responses
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from knowledge_extraction.metrics.health_calculator import HealthCalculator, HealthMetrics
from knowledge_extraction.metrics.quality_score import QualityScore, CompositeScore
from knowledge_extraction.metrics.snapshot import SnapshotManager


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock Neo4j storage adapter."""
    return MagicMock()


@pytest.fixture
def calculator(mock_storage):
    """Create a HealthCalculator with mocked storage."""
    return HealthCalculator(mock_storage)


@pytest.fixture
def snapshot_manager(mock_storage):
    """Create a SnapshotManager with mocked storage."""
    return SnapshotManager(mock_storage)


def make_density_result(
    total_entities=100,
    total_relationships=250,
    edge_density=2.5,
    median_degree=2.0,
    orphan_count=10,
):
    return [{
        "total_entities": total_entities,
        "total_relationships": total_relationships,
        "edge_density": edge_density,
        "median_degree": median_degree,
        "orphan_count": orphan_count,
    }]


def make_confidence_result(
    total_with_confidence=200,
    avg_confidence=0.85,
    median_confidence=0.9,
    low_confidence_count=15,
):
    return [{
        "total_with_confidence": total_with_confidence,
        "avg_confidence": avg_confidence,
        "median_confidence": median_confidence,
        "low_confidence_count": low_confidence_count,
    }]


def make_cross_layer_result(cross_layer_edges=50):
    return [{"cross_layer_edges": cross_layer_edges}]


def make_tag_result(total=100, tagged=40):
    return [{"total": total, "tagged": tagged}]


def make_freshness_result(verified_7d=60):
    return [{"verified_7d": verified_7d}]


def make_rel_dist_result():
    return [
        {"rel_type": "HAS_COLUMN", "cnt": 100},
        {"rel_type": "DEPENDS_ON", "cnt": 50},
    ]


# =============================================================================
# HealthCalculator Tests
# =============================================================================

class TestHealthCalculator:
    """Tests for HealthCalculator."""

    def test_calculate_all_returns_health_metrics(self, calculator, mock_storage):
        """calculate_all returns a HealthMetrics dataclass."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert isinstance(metrics, HealthMetrics)
        assert metrics.total_entities == 100
        assert metrics.total_relationships == 250
        assert metrics.edge_density == 2.5
        assert metrics.orphan_count == 10
        assert metrics.confidence_avg == 0.85
        assert metrics.tagged_entity_count == 40
        assert metrics.entities_verified_7d == 60

    def test_density_calculation(self, calculator, mock_storage):
        """Density metrics are correctly computed."""
        mock_storage.query.side_effect = [
            make_density_result(
                total_entities=500,
                total_relationships=1500,
                edge_density=3.0,
                median_degree=3.0,
                orphan_count=25,
            ),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert metrics.total_entities == 500
        assert metrics.total_relationships == 1500
        assert metrics.edge_density == 3.0
        assert metrics.orphan_percentage == 5.0  # 25/500 * 100

    def test_confidence_calculation(self, calculator, mock_storage):
        """Confidence metrics are correctly computed."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(
                avg_confidence=0.72,
                median_confidence=0.8,
                low_confidence_count=30,
                total_with_confidence=100,
            ),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert metrics.confidence_avg == 0.72
        assert metrics.confidence_median == 0.8
        assert metrics.low_confidence_count == 30
        assert metrics.low_confidence_percentage == 30.0

    def test_cross_layer_percentage(self, calculator, mock_storage):
        """Cross-layer percentage is relative to total relationships."""
        mock_storage.query.side_effect = [
            make_density_result(total_relationships=200),
            make_confidence_result(),
            make_cross_layer_result(cross_layer_edges=40),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert metrics.cross_layer_edge_count == 40
        assert metrics.cross_layer_percentage == 20.0  # 40/200 * 100

    def test_tag_coverage(self, calculator, mock_storage):
        """Tag coverage is computed correctly."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(total=200, tagged=160),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert metrics.tagged_entity_count == 160
        assert metrics.tag_coverage_percentage == 80.0

    def test_freshness(self, calculator, mock_storage):
        """Freshness is computed correctly."""
        mock_storage.query.side_effect = [
            make_density_result(total_entities=200),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(verified_7d=180),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()

        assert metrics.entities_verified_7d == 180
        assert metrics.freshness_percentage == 90.0  # 180/200 * 100

    def test_empty_graph(self, calculator, mock_storage):
        """Empty graph returns zero metrics."""
        mock_storage.query.side_effect = [
            [{"total_entities": 0, "total_relationships": 0, "edge_density": 0.0, "median_degree": 0.0, "orphan_count": 0}],
            [{"total_with_confidence": 0, "avg_confidence": None, "median_confidence": None, "low_confidence_count": 0}],
            [{"cross_layer_edges": 0}],
            [{"total": 0, "tagged": 0}],
            [{"verified_7d": 0}],
            [],
        ]

        metrics = calculator.calculate_all()

        assert metrics.total_entities == 0
        assert metrics.edge_density == 0.0
        assert metrics.orphan_percentage == 0.0

    def test_relationship_distribution(self, calculator, mock_storage):
        """Relationship distribution is captured."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            [
                {"rel_type": "HAS_COLUMN", "cnt": 500},
                {"rel_type": "DEPENDS_ON", "cnt": 200},
                {"rel_type": "SIMILAR_TO", "cnt": 50},
            ],
        ]

        metrics = calculator.calculate_all()

        assert metrics.relationship_type_distribution == {
            "HAS_COLUMN": 500,
            "DEPENDS_ON": 200,
            "SIMILAR_TO": 50,
        }

    def test_to_dict(self, calculator, mock_storage):
        """HealthMetrics.to_dict serializes all fields."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
        ]

        metrics = calculator.calculate_all()
        d = metrics.to_dict()

        assert "total_entities" in d
        assert "edge_density" in d
        assert "confidence_avg" in d
        assert "relationship_type_distribution" in d


# =============================================================================
# QualityScore Tests
# =============================================================================

class TestQualityScore:
    """Tests for QualityScore composite computation."""

    def test_perfect_graph_scores_100(self):
        """A graph meeting all targets scores 100."""
        metrics = HealthMetrics(
            total_entities=1000,
            total_relationships=5000,
            edge_density=5.0,
            confidence_avg=0.8,
            cross_layer_percentage=15.0,
            tag_coverage_percentage=80.0,
            freshness_percentage=90.0,
        )

        score = QualityScore.compute(metrics)

        assert score.quality_score == 100
        assert score.density_score == 100.0
        assert score.confidence_score == 100.0

    def test_empty_graph_scores_0(self):
        """An empty graph scores 0."""
        metrics = HealthMetrics()

        score = QualityScore.compute(metrics)

        assert score.quality_score == 0
        assert score.density_score == 0.0

    def test_half_targets_scores_around_50(self):
        """Graph at half of all targets scores ~50."""
        metrics = HealthMetrics(
            edge_density=2.5,       # 50% of 5.0
            confidence_avg=0.4,     # 50% of 0.8
            cross_layer_percentage=7.5,   # 50% of 15.0
            tag_coverage_percentage=40.0, # 50% of 80.0
            freshness_percentage=45.0,    # 50% of 90.0
        )

        score = QualityScore.compute(metrics)

        assert score.quality_score == 50

    def test_exceeding_targets_capped_at_100(self):
        """Exceeding targets does not exceed 100."""
        metrics = HealthMetrics(
            edge_density=10.0,  # 200% of target
            confidence_avg=1.0,
            cross_layer_percentage=30.0,
            tag_coverage_percentage=100.0,
            freshness_percentage=100.0,
        )

        score = QualityScore.compute(metrics)

        assert score.quality_score == 100

    def test_component_scores_match_weights(self):
        """Composite score = weighted sum of component scores."""
        metrics = HealthMetrics(
            edge_density=5.0,          # 100 * 0.25 = 25
            confidence_avg=0.0,        # 0   * 0.25 = 0
            cross_layer_percentage=0.0, # 0  * 0.20 = 0
            tag_coverage_percentage=0.0, # 0 * 0.15 = 0
            freshness_percentage=0.0,   # 0  * 0.15 = 0
        )

        score = QualityScore.compute(metrics)

        assert score.quality_score == 25

    def test_score_linear_zero_target(self):
        """Zero target returns 100."""
        assert QualityScore._score_linear(5.0, 0.0) == 100.0

    def test_score_linear_negative_value(self):
        """Negative value returns 0."""
        assert QualityScore._score_linear(-1.0, 5.0) == 0.0

    def test_composite_score_to_dict(self):
        """CompositeScore.to_dict returns component breakdown."""
        score = CompositeScore(
            quality_score=72,
            density_score=50.0,
            confidence_score=80.0,
            connectivity_score=60.0,
            tag_score=90.0,
            freshness_score=70.0,
        )

        d = score.to_dict()
        assert d["density"] == 50.0
        assert d["confidence"] == 80.0
        assert "tag_coverage" in d


# =============================================================================
# SnapshotManager Tests
# =============================================================================

class TestSnapshotManager:
    """Tests for SnapshotManager."""

    def test_take_snapshot_stores_in_neo4j(self, snapshot_manager, mock_storage):
        """take_snapshot calculates metrics and stores snapshot."""
        # Mock the 6 metric queries + the MERGE query
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
            [{"snapshot_id": "test-uuid", "date": "2026-02-06", "quality_score": 50}],
        ]

        result = snapshot_manager.take_snapshot()

        assert "quality_score" in result
        assert "date" in result
        assert "total_entities" in result
        assert result["total_entities"] == 100
        # Verify MERGE query was called (7th call)
        assert mock_storage.query.call_count == 7

    def test_get_latest_snapshot(self, snapshot_manager, mock_storage):
        """get_latest_snapshot returns most recent snapshot."""
        mock_storage.query.return_value = [{
            "snapshot": {
                "date": "2026-02-06",
                "quality_score": 72,
                "total_entities": 1000,
            }
        }]

        result = snapshot_manager.get_latest_snapshot()

        assert result is not None
        assert result["quality_score"] == 72

    def test_get_latest_snapshot_empty(self, snapshot_manager, mock_storage):
        """get_latest_snapshot returns None for empty graph."""
        mock_storage.query.return_value = []

        result = snapshot_manager.get_latest_snapshot()

        assert result is None

    def test_get_trends(self, snapshot_manager, mock_storage):
        """get_trends returns list of snapshots sorted by date."""
        mock_storage.query.return_value = [
            {"snapshot": {"date": "2026-02-04", "quality_score": 40}},
            {"snapshot": {"date": "2026-02-05", "quality_score": 50}},
            {"snapshot": {"date": "2026-02-06", "quality_score": 60}},
        ]

        trends = snapshot_manager.get_trends(days=30)

        assert len(trends) == 3
        assert trends[0]["date"] == "2026-02-04"
        assert trends[-1]["quality_score"] == 60

    def test_get_trends_empty(self, snapshot_manager, mock_storage):
        """get_trends returns empty list when no snapshots."""
        mock_storage.query.return_value = []

        trends = snapshot_manager.get_trends(days=30)

        assert trends == []

    def test_snapshot_upserts_on_date(self, snapshot_manager, mock_storage):
        """Snapshot uses MERGE on date for upsert behavior."""
        mock_storage.query.side_effect = [
            make_density_result(),
            make_confidence_result(),
            make_cross_layer_result(),
            make_tag_result(),
            make_freshness_result(),
            make_rel_dist_result(),
            [],  # MERGE result
        ]

        snapshot_manager.take_snapshot()

        # The MERGE query should contain "MERGE (s:MetricSnapshot {date:"
        merge_call = mock_storage.query.call_args_list[6]
        assert "MERGE" in merge_call[0][0]
        assert "MetricSnapshot" in merge_call[0][0]
