"""
Unit tests for the Path Discovery Engine.

Tests cover:
- PathWeights validation
- Path scoring calculations (all 5 factors)
- PathScorer composite scoring
- PathDiscoveryEngine methods
- Algorithm implementations
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.pathfinder import (
    PathDiscoveryEngine,
    PathfinderConfig,
    PathScorer,
    PathWeights,
    OptimizationGoal,
    DirectionType,
    Path,
    PathNode,
    PathRelationship,
    PathScores,
    ReachableEntity,
    calculate_hop_score,
    calculate_quality_score,
    calculate_freshness_score,
    calculate_usage_score,
    calculate_test_coverage_score,
)


# ==================== Test Fixtures ====================


@pytest.fixture
def sample_nodes():
    """Create sample path nodes."""
    return [
        PathNode(
            canonical_id="bigquery:project.dataset.orders",
            entity_type="table",
            name="orders",
            source_system="bigquery",
            properties={"quality_score": 0.9, "last_updated": datetime.utcnow().isoformat()},
        ),
        PathNode(
            canonical_id="bigquery:project.dataset.customers",
            entity_type="table",
            name="customers",
            source_system="bigquery",
            properties={"quality_score": 0.85, "last_updated": datetime.utcnow().isoformat()},
        ),
    ]


@pytest.fixture
def sample_relationships():
    """Create sample path relationships."""
    return [
        PathRelationship(
            source_id="bigquery:project.dataset.orders",
            target_id="bigquery:project.dataset.customers",
            relationship_type="REFERENCES",
            properties={"usage_count": 100},
        ),
    ]


@pytest.fixture
def sample_path(sample_nodes, sample_relationships):
    """Create a sample path for testing."""
    return Path(
        path_id="test_path_1",
        nodes=sample_nodes,
        relationships=sample_relationships,
        hop_count=1,
    )


@pytest.fixture
def multi_hop_path():
    """Create a multi-hop path for testing."""
    nodes = [
        PathNode(
            canonical_id="table_a",
            entity_type="table",
            name="table_a",
            source_system="bigquery",
            properties={"quality_score": 0.8},
        ),
        PathNode(
            canonical_id="table_b",
            entity_type="table",
            name="table_b",
            source_system="bigquery",
            properties={"quality_score": 0.7},
        ),
        PathNode(
            canonical_id="table_c",
            entity_type="table",
            name="table_c",
            source_system="bigquery",
            properties={"quality_score": 0.6},
        ),
    ]
    relationships = [
        PathRelationship(
            source_id="table_a",
            target_id="table_b",
            relationship_type="REFERENCES",
            properties={"usage_count": 50},
        ),
        PathRelationship(
            source_id="table_b",
            target_id="table_c",
            relationship_type="REFERENCES",
            properties={"usage_count": 30},
        ),
    ]
    return Path(
        path_id="test_path_2",
        nodes=nodes,
        relationships=relationships,
        hop_count=2,
    )


@pytest.fixture
def default_weights():
    """Create default path weights."""
    return PathWeights()


@pytest.fixture
def mock_storage():
    """Create a mock Neo4j adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    storage.execute_query = AsyncMock(return_value=[])
    return storage


# ==================== PathWeights Tests ====================


class TestPathWeights:
    """Tests for PathWeights model."""

    def test_default_weights_sum_to_one(self):
        """Default weights should sum to 1.0."""
        weights = PathWeights()
        total = (
            weights.hop_weight
            + weights.quality_weight
            + weights.freshness_weight
            + weights.usage_weight
            + weights.test_weight
        )
        assert 0.99 <= total <= 1.01

    def test_validate_total_passes_for_valid_weights(self):
        """validate_total should return True for weights summing to 1.0."""
        weights = PathWeights(
            hop_weight=0.4,
            quality_weight=0.3,
            freshness_weight=0.15,
            usage_weight=0.1,
            test_weight=0.05,
        )
        assert weights.validate_total() is True

    def test_validate_total_fails_for_invalid_weights(self):
        """validate_total should return False for weights not summing to 1.0."""
        weights = PathWeights(
            hop_weight=0.5,
            quality_weight=0.5,
            freshness_weight=0.5,
            usage_weight=0.5,
            test_weight=0.5,
        )
        assert weights.validate_total() is False

    def test_custom_weights_accepted(self):
        """Custom weight configurations should be accepted."""
        weights = PathWeights(
            hop_weight=0.80,
            quality_weight=0.05,
            freshness_weight=0.05,
            usage_weight=0.05,
            test_weight=0.05,
        )
        assert weights.hop_weight == 0.80


# ==================== Hop Score Tests ====================


class TestHopScore:
    """Tests for hop count scoring."""

    def test_single_hop_high_score(self, sample_path):
        """Single hop should have high score."""
        score = calculate_hop_score(sample_path, max_acceptable_hops=10)
        assert score == 0.9  # 1 - (1/10) = 0.9

    def test_five_hops_medium_score(self):
        """Five hops should have medium score."""
        path = Path(
            path_id="test",
            nodes=[PathNode(canonical_id=f"n{i}", entity_type="t", name=f"n{i}", source_system="s") for i in range(6)],
            relationships=[
                PathRelationship(source_id=f"n{i}", target_id=f"n{i+1}", relationship_type="R")
                for i in range(5)
            ],
            hop_count=5,
        )
        score = calculate_hop_score(path, max_acceptable_hops=10)
        assert score == 0.5  # 1 - (5/10) = 0.5

    def test_max_hops_zero_score(self):
        """Max hops should have zero score."""
        path = Path(
            path_id="test",
            nodes=[PathNode(canonical_id=f"n{i}", entity_type="t", name=f"n{i}", source_system="s") for i in range(11)],
            relationships=[
                PathRelationship(source_id=f"n{i}", target_id=f"n{i+1}", relationship_type="R")
                for i in range(10)
            ],
            hop_count=10,
        )
        score = calculate_hop_score(path, max_acceptable_hops=10)
        assert score == 0.0


# ==================== Quality Score Tests ====================


class TestQualityScore:
    """Tests for data quality scoring."""

    def test_quality_from_properties(self, sample_path):
        """Quality score should come from node properties."""
        score = calculate_quality_score(sample_path)
        expected = (0.9 + 0.85) / 2  # Average of two nodes
        assert score == pytest.approx(expected, rel=0.01)

    def test_default_quality_when_missing(self):
        """Should use default when no quality data."""
        path = Path(
            path_id="test",
            nodes=[
                PathNode(canonical_id="n1", entity_type="t", name="n1", source_system="s", properties={}),
            ],
            relationships=[],
            hop_count=0,
        )
        score = calculate_quality_score(path, default_score=0.5)
        assert score == 0.5

    def test_single_node_path_returns_default(self):
        """Single node without quality data should return default score."""
        path = Path(
            path_id="test",
            nodes=[PathNode(canonical_id="n1", entity_type="t", name="n1", source_system="s", properties={})],
            relationships=[],
            hop_count=0,
        )
        score = calculate_quality_score(path, default_score=0.5)
        assert score == 0.5


# ==================== Freshness Score Tests ====================


class TestFreshnessScore:
    """Tests for freshness scoring."""

    def test_fresh_data_high_score(self):
        """Recently updated data should have high score."""
        path = Path(
            path_id="test",
            nodes=[
                PathNode(
                    canonical_id="n1",
                    entity_type="t",
                    name="n1",
                    source_system="s",
                    properties={"last_updated": datetime.utcnow().isoformat()},
                ),
            ],
            relationships=[],
            hop_count=0,
        )
        score = calculate_freshness_score(path, decay_days=30)
        assert score >= 0.99  # Very fresh

    def test_old_data_low_score(self):
        """Old data should have low score."""
        old_date = datetime.utcnow() - timedelta(days=60)
        path = Path(
            path_id="test",
            nodes=[
                PathNode(
                    canonical_id="n1",
                    entity_type="t",
                    name="n1",
                    source_system="s",
                    properties={"last_updated": old_date.isoformat()},
                ),
            ],
            relationships=[],
            hop_count=0,
        )
        score = calculate_freshness_score(path, decay_days=30)
        assert score == pytest.approx(0.25, rel=0.1)  # 0.5^2 = 0.25

    def test_weakest_link_principle(self):
        """Should use minimum freshness across path."""
        recent = datetime.utcnow()
        old = datetime.utcnow() - timedelta(days=30)
        path = Path(
            path_id="test",
            nodes=[
                PathNode(
                    canonical_id="n1",
                    entity_type="t",
                    name="n1",
                    source_system="s",
                    properties={"last_updated": recent.isoformat()},
                ),
                PathNode(
                    canonical_id="n2",
                    entity_type="t",
                    name="n2",
                    source_system="s",
                    properties={"last_updated": old.isoformat()},
                ),
            ],
            relationships=[
                PathRelationship(source_id="n1", target_id="n2", relationship_type="R"),
            ],
            hop_count=1,
        )
        score = calculate_freshness_score(path, decay_days=30)
        assert score == pytest.approx(0.5, rel=0.1)  # Limited by old node


# ==================== Usage Score Tests ====================


class TestUsageScore:
    """Tests for usage frequency scoring."""

    def test_high_usage_high_score(self, sample_path):
        """High usage count should give high score."""
        score = calculate_usage_score(sample_path, max_usage=1000)
        assert score > 0.5  # 100 usage count

    def test_no_usage_default_score(self):
        """No usage data should return default."""
        path = Path(
            path_id="test",
            nodes=[
                PathNode(canonical_id="n1", entity_type="t", name="n1", source_system="s"),
            ],
            relationships=[
                PathRelationship(source_id="n1", target_id="n2", relationship_type="R", properties={}),
            ],
            hop_count=1,
        )
        score = calculate_usage_score(path, default_score=0.3)
        assert score == 0.3


# ==================== Test Coverage Score Tests ====================


class TestTestCoverageScore:
    """Tests for test coverage scoring."""

    def test_all_tests_passing(self):
        """All passing tests should give high score."""
        path = Path(
            path_id="test",
            nodes=[
                PathNode(
                    canonical_id="n1",
                    entity_type="t",
                    name="n1",
                    source_system="s",
                    properties={"has_tests": True, "tests_passing": True},
                ),
                PathNode(
                    canonical_id="n2",
                    entity_type="t",
                    name="n2",
                    source_system="s",
                    properties={"has_tests": True, "tests_passing": True},
                ),
            ],
            relationships=[
                PathRelationship(source_id="n1", target_id="n2", relationship_type="R"),
            ],
            hop_count=1,
        )
        score = calculate_test_coverage_score(path)
        assert score == 1.0

    def test_partial_test_coverage(self):
        """Partial test coverage should give proportional score."""
        path = Path(
            path_id="test",
            nodes=[
                PathNode(
                    canonical_id="n1",
                    entity_type="t",
                    name="n1",
                    source_system="s",
                    properties={"has_tests": True, "tests_passing": True},
                ),
                PathNode(
                    canonical_id="n2",
                    entity_type="t",
                    name="n2",
                    source_system="s",
                    properties={"has_tests": True, "tests_passing": False},
                ),
            ],
            relationships=[
                PathRelationship(source_id="n1", target_id="n2", relationship_type="R"),
            ],
            hop_count=1,
        )
        score = calculate_test_coverage_score(path)
        assert score == 0.5  # 1 of 2 passing


# ==================== PathScorer Tests ====================


class TestPathScorer:
    """Tests for PathScorer class."""

    def test_score_path_returns_all_factors(self, sample_path, default_weights):
        """score_path should return all scoring factors."""
        scorer = PathScorer()
        scores = scorer.score_path(sample_path, default_weights)

        assert isinstance(scores, PathScores)
        assert 0 <= scores.composite <= 1
        assert 0 <= scores.hop_score <= 1
        assert 0 <= scores.quality_score <= 1
        assert 0 <= scores.freshness_score <= 1
        assert 0 <= scores.usage_score <= 1
        assert 0 <= scores.test_score <= 1

    def test_composite_score_weighted_sum(self, sample_path):
        """Composite score should be weighted sum of factors."""
        scorer = PathScorer()
        weights = PathWeights(
            hop_weight=1.0,
            quality_weight=0.0,
            freshness_weight=0.0,
            usage_weight=0.0,
            test_weight=0.0,
        )
        scores = scorer.score_path(sample_path, weights)

        # With only hop weight, composite should equal hop score
        assert scores.composite == pytest.approx(scores.hop_score, rel=0.01)

    def test_compare_paths_ranking(self, sample_path, multi_hop_path, default_weights):
        """compare_paths should rank paths by score."""
        scorer = PathScorer()
        compared = scorer.compare_paths([multi_hop_path, sample_path], default_weights)

        # Single hop path should score higher
        assert compared[0][0].path_id == sample_path.path_id
        assert compared[0][1].composite >= compared[1][1].composite


# ==================== PathfinderConfig Tests ====================


class TestPathfinderConfig:
    """Tests for PathfinderConfig."""

    def test_default_config_valid(self):
        """Default config should have valid values."""
        config = PathfinderConfig()
        assert config.default_max_hops == 5
        assert config.max_allowed_hops == 10
        assert config.enable_caching is True

    def test_get_weights_for_shortest_goal(self):
        """SHORTEST goal should have high hop weight."""
        config = PathfinderConfig()
        weights = config.get_weights_for_goal(OptimizationGoal.SHORTEST)
        assert weights.hop_weight >= 0.7

    def test_get_weights_for_quality_goal(self):
        """QUALITY goal should have high quality weight."""
        config = PathfinderConfig()
        weights = config.get_weights_for_goal(OptimizationGoal.QUALITY)
        assert weights.quality_weight >= 0.3


# ==================== PathDiscoveryEngine Tests ====================


class TestPathDiscoveryEngine:
    """Tests for PathDiscoveryEngine."""

    @pytest.mark.asyncio
    async def test_find_shortest_path_returns_path(self, mock_storage, sample_path):
        """find_shortest_path should return a path when one exists."""
        # Setup mock to return path data
        mock_storage.execute_query = AsyncMock(
            return_value=[
                {
                    "path_nodes": [
                        {"canonical_id": "n1", "entity_type": "table", "name": "n1", "source_system": "bigquery"},
                        {"canonical_id": "n2", "entity_type": "table", "name": "n2", "source_system": "bigquery"},
                    ],
                    "path_relationships": [
                        {"source": "n1", "target": "n2", "type": "REFERENCES", "properties": {}},
                    ],
                    "hop_count": 1,
                }
            ]
        )

        engine = PathDiscoveryEngine(mock_storage)
        path = await engine.find_shortest_path("n1", "n2")

        assert path is not None
        assert path.hop_count == 1
        assert path.scores is not None

    @pytest.mark.asyncio
    async def test_find_shortest_path_returns_none_when_no_path(self, mock_storage):
        """find_shortest_path should return None when no path exists."""
        mock_storage.execute_query = AsyncMock(return_value=[])

        engine = PathDiscoveryEngine(mock_storage)
        path = await engine.find_shortest_path("n1", "n2")

        assert path is None

    @pytest.mark.asyncio
    async def test_find_all_paths_returns_sorted_list(self, mock_storage):
        """find_all_paths should return sorted list of paths."""
        mock_storage.execute_query = AsyncMock(
            return_value=[
                {
                    "path_nodes": [
                        {"canonical_id": "n1", "entity_type": "table", "name": "n1", "source_system": "bigquery"},
                        {"canonical_id": "n2", "entity_type": "table", "name": "n2", "source_system": "bigquery"},
                    ],
                    "path_relationships": [
                        {"source": "n1", "target": "n2", "type": "REFERENCES", "properties": {}},
                    ],
                    "hop_count": 1,
                },
                {
                    "path_nodes": [
                        {"canonical_id": "n1", "entity_type": "table", "name": "n1", "source_system": "bigquery"},
                        {"canonical_id": "n3", "entity_type": "table", "name": "n3", "source_system": "bigquery"},
                        {"canonical_id": "n2", "entity_type": "table", "name": "n2", "source_system": "bigquery"},
                    ],
                    "path_relationships": [
                        {"source": "n1", "target": "n3", "type": "REFERENCES", "properties": {}},
                        {"source": "n3", "target": "n2", "type": "REFERENCES", "properties": {}},
                    ],
                    "hop_count": 2,
                },
            ]
        )

        engine = PathDiscoveryEngine(mock_storage)
        paths = await engine.find_all_paths("n1", "n2")

        assert len(paths) == 2
        assert paths[0].hop_count <= paths[1].hop_count  # Sorted by hop count

    @pytest.mark.asyncio
    async def test_find_optimal_path_returns_best_scored(self, mock_storage):
        """find_optimal_path should return the highest scored path."""
        mock_storage.execute_query = AsyncMock(
            return_value=[
                {
                    "path_nodes": [
                        {
                            "canonical_id": "n1",
                            "entity_type": "table",
                            "name": "n1",
                            "source_system": "bigquery",
                            "quality_score": 0.9,
                        },
                        {
                            "canonical_id": "n2",
                            "entity_type": "table",
                            "name": "n2",
                            "source_system": "bigquery",
                            "quality_score": 0.9,
                        },
                    ],
                    "path_relationships": [
                        {"source": "n1", "target": "n2", "type": "REFERENCES", "properties": {"usage_count": 100}},
                    ],
                    "hop_count": 1,
                },
            ]
        )

        engine = PathDiscoveryEngine(mock_storage)
        path = await engine.find_optimal_path(
            "n1", "n2", optimization_goal=OptimizationGoal.QUALITY
        )

        assert path is not None
        assert path.scores is not None

    @pytest.mark.asyncio
    async def test_recommend_paths_requires_minimum_tables(self, mock_storage):
        """recommend_paths should require at least 2 tables."""
        engine = PathDiscoveryEngine(mock_storage)

        with pytest.raises(ValueError, match="At least 2 tables"):
            await engine.recommend_paths(["single_table"])

    @pytest.mark.asyncio
    async def test_recommend_paths_limits_max_tables(self, mock_storage):
        """recommend_paths should enforce max table limit."""
        engine = PathDiscoveryEngine(mock_storage, PathfinderConfig(max_tables_for_recommendation=5))

        with pytest.raises(ValueError, match="Maximum 5 tables"):
            await engine.recommend_paths([f"table_{i}" for i in range(10)])


# ==================== Path Model Tests ====================


class TestPathModel:
    """Tests for Path model."""

    def test_source_and_target_id_properties(self, sample_path):
        """Path should expose source and target IDs."""
        assert sample_path.source_id == "bigquery:project.dataset.orders"
        assert sample_path.target_id == "bigquery:project.dataset.customers"

    def test_relationship_types_property(self, sample_path):
        """Path should list relationship types."""
        assert sample_path.relationship_types == ["REFERENCES"]

    def test_single_node_path_same_source_target(self):
        """Single node path should have same source and target."""
        path = Path(
            path_id="single",
            nodes=[PathNode(canonical_id="n1", entity_type="t", name="n1", source_system="s")],
            relationships=[],
            hop_count=0,
        )
        assert path.source_id == "n1"
        assert path.target_id == "n1"


# ==================== Integration Tests ====================


class TestIntegration:
    """Integration tests for complete workflows."""

    @pytest.mark.asyncio
    async def test_full_path_finding_workflow(self, mock_storage):
        """Test complete path finding workflow."""
        # Setup mock
        mock_storage.execute_query = AsyncMock(
            return_value=[
                {
                    "path_nodes": [
                        {
                            "canonical_id": "orders",
                            "entity_type": "table",
                            "name": "orders",
                            "source_system": "bigquery",
                            "quality_score": 0.95,
                            "last_updated": datetime.utcnow().isoformat(),
                        },
                        {
                            "canonical_id": "customers",
                            "entity_type": "table",
                            "name": "customers",
                            "source_system": "bigquery",
                            "quality_score": 0.90,
                            "last_updated": datetime.utcnow().isoformat(),
                        },
                    ],
                    "path_relationships": [
                        {
                            "source": "orders",
                            "target": "customers",
                            "type": "REFERENCES",
                            "properties": {"usage_count": 500},
                        },
                    ],
                    "hop_count": 1,
                },
            ]
        )

        # Execute workflow
        engine = PathDiscoveryEngine(mock_storage)
        path = await engine.find_shortest_path("orders", "customers")

        # Verify results
        assert path is not None
        assert path.hop_count == 1
        assert path.scores is not None
        assert path.scores.composite > 0.7  # High quality path
        assert path.scores.hop_score == 0.9  # Single hop
        assert path.scores.quality_score > 0.9  # High quality data
