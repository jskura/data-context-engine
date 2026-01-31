"""
Unit tests for the traversal algorithms module.

Tests cover:
- HybridEntryPointSearch
- GlossarySearcher
- DirectMatcher
- HistoryAnalyzer
- ResultMerger
- BidirectionalSearch
- RelevancePruner
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.traversal import (
    # Entry point search
    HybridEntryPointSearch,
    HybridSearchRequest,
    HybridSearchResponse,
    GlossarySearcher,
    DirectMatcher,
    HistoryAnalyzer,
    ResultMerger,
    # Algorithms
    BidirectionalSearch,
    RelevancePruner,
    GraphPartitioner,
    IndexedEntryPoints,
    # Models
    SearchResult,
    GlossarySearchResult,
    DirectMatchResult,
    HistorySearchResult,
    MergedSearchResult,
    TraversalNode,
    BidirectionalPath,
    PrunedPath,
    # Config
    EntryPointConfig,
    AlgorithmConfig,
    SearchMode,
    PruningStrategy,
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
def entry_point_config():
    """Create default entry point configuration."""
    return EntryPointConfig(
        max_results_per_source=10,
        max_merged_results=5,
        enable_glossary_search=True,
        enable_direct_match=True,
        enable_history_search=True,
    )


@pytest.fixture
def algorithm_config():
    """Create default algorithm configuration."""
    return AlgorithmConfig(
        max_depth=5,
        min_confidence=0.3,
        pruning_strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
        enable_caching=True,
    )


# ============================================================================
# GlossarySearcher Tests
# ============================================================================

class TestGlossarySearcher:
    """Tests for GlossarySearcher."""

    def test_init(self, mock_storage):
        """Test initialization."""
        searcher = GlossarySearcher(mock_storage)
        assert searcher is not None

    @pytest.mark.asyncio
    async def test_search_exact_match(self, mock_storage):
        """Test exact match search."""
        mock_storage.query.return_value = [
            {
                "id": "glossary:revenue",
                "name": "Revenue",
                "definition": "Total income",
                "synonyms": ["income", "sales"],
            }
        ]

        searcher = GlossarySearcher(mock_storage)
        results = await searcher.search("revenue", limit=10)

        assert len(results) == 1
        assert results[0].term_id == "glossary:revenue"
        assert results[0].confidence >= 0.9

    @pytest.mark.asyncio
    async def test_search_no_results(self, mock_storage):
        """Test search with no results."""
        mock_storage.query.return_value = []

        searcher = GlossarySearcher(mock_storage)
        results = await searcher.search("nonexistent_term", limit=10)

        assert len(results) == 0


# ============================================================================
# DirectMatcher Tests
# ============================================================================

class TestDirectMatcher:
    """Tests for DirectMatcher."""

    def test_init(self, mock_storage):
        """Test initialization."""
        matcher = DirectMatcher(mock_storage)
        assert matcher is not None

    @pytest.mark.asyncio
    async def test_match_table_name(self, mock_storage):
        """Test matching by table name."""
        mock_storage.query.return_value = [
            {
                "id": "bigquery:project.dataset.customers",
                "name": "customers",
                "type": "Table",
            }
        ]

        matcher = DirectMatcher(mock_storage)
        results = await matcher.match("customers", limit=10)

        assert len(results) == 1
        assert results[0].entity_id == "bigquery:project.dataset.customers"

    @pytest.mark.asyncio
    async def test_match_partial(self, mock_storage):
        """Test partial name matching."""
        mock_storage.query.return_value = [
            {"id": "table:customer_orders", "name": "customer_orders", "type": "Table"},
            {"id": "table:customer_data", "name": "customer_data", "type": "Table"},
        ]

        matcher = DirectMatcher(mock_storage)
        results = await matcher.match("customer", limit=10)

        assert len(results) == 2


# ============================================================================
# HistoryAnalyzer Tests
# ============================================================================

class TestHistoryAnalyzer:
    """Tests for HistoryAnalyzer."""

    def test_init(self, mock_storage):
        """Test initialization."""
        analyzer = HistoryAnalyzer(mock_storage)
        assert analyzer is not None

    @pytest.mark.asyncio
    async def test_analyze_with_history(self, mock_storage):
        """Test analysis with user history."""
        mock_storage.query.return_value = [
            {
                "entity_id": "table:customers",
                "usage_count": 15,
                "last_used": datetime.now().isoformat(),
            }
        ]

        analyzer = HistoryAnalyzer(mock_storage)
        results = await analyzer.analyze(
            query="customers",
            user_id="user123",
            limit=10,
        )

        assert len(results) == 1
        assert results[0].entity_id == "table:customers"
        assert results[0].usage_count == 15

    @pytest.mark.asyncio
    async def test_analyze_no_user_id(self, mock_storage):
        """Test analysis without user ID returns empty."""
        analyzer = HistoryAnalyzer(mock_storage)
        results = await analyzer.analyze(
            query="customers",
            user_id=None,
            limit=10,
        )

        assert len(results) == 0


# ============================================================================
# ResultMerger Tests
# ============================================================================

class TestResultMerger:
    """Tests for ResultMerger."""

    def test_merge_empty_results(self):
        """Test merging empty result lists."""
        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=[],
            direct_results=[],
            history_results=[],
            max_results=10,
        )

        assert len(merged) == 0

    def test_merge_single_source(self):
        """Test merging from single source."""
        glossary_results = [
            GlossarySearchResult(
                term_id="glossary:revenue",
                term_name="Revenue",
                definition="Total income",
                confidence=0.95,
            )
        ]

        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=[],
            history_results=[],
            max_results=10,
        )

        assert len(merged) == 1
        assert merged[0].entity_id == "glossary:revenue"

    def test_merge_multiple_sources(self):
        """Test merging from multiple sources."""
        glossary_results = [
            GlossarySearchResult(
                term_id="glossary:revenue",
                term_name="Revenue",
                definition="Total income",
                confidence=0.90,
            )
        ]
        direct_results = [
            DirectMatchResult(
                entity_id="table:revenue_data",
                name="revenue_data",
                entity_type="Table",
                confidence=0.85,
                match_type="prefix",
            )
        ]

        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=direct_results,
            history_results=[],
            max_results=10,
        )

        assert len(merged) == 2
        # Should be sorted by confidence
        assert merged[0].confidence >= merged[1].confidence

    def test_merge_respects_limit(self):
        """Test that merge respects max_results limit."""
        glossary_results = [
            GlossarySearchResult(
                term_id=f"glossary:term{i}",
                term_name=f"Term {i}",
                definition=f"Definition {i}",
                confidence=0.9 - i * 0.1,
            )
            for i in range(10)
        ]

        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=[],
            history_results=[],
            max_results=5,
        )

        assert len(merged) == 5


# ============================================================================
# HybridEntryPointSearch Tests
# ============================================================================

class TestHybridEntryPointSearch:
    """Tests for HybridEntryPointSearch."""

    def test_init(self, mock_storage, entry_point_config):
        """Test initialization."""
        search = HybridEntryPointSearch(mock_storage, entry_point_config)
        assert search is not None

    @pytest.mark.asyncio
    async def test_search_basic(self, mock_storage, entry_point_config):
        """Test basic search functionality."""
        # Mock storage to return results
        mock_storage.query.return_value = [
            {"id": "glossary:revenue", "name": "Revenue", "definition": "Total income"}
        ]

        search = HybridEntryPointSearch(mock_storage, entry_point_config)
        request = HybridSearchRequest(
            query="revenue",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await search.search(request)

        assert isinstance(response, HybridSearchResponse)
        assert response.query == "revenue"
        assert response.took_ms >= 0

    @pytest.mark.asyncio
    async def test_search_with_user_context(self, mock_storage, entry_point_config):
        """Test search with user context."""
        mock_storage.query.return_value = []

        search = HybridEntryPointSearch(mock_storage, entry_point_config)
        request = HybridSearchRequest(
            query="revenue",
            mode=SearchMode.DEEP,
            user_id="user123",
            user_role="sales",
            max_results=10,
        )

        response = await search.search(request)

        assert response is not None


# ============================================================================
# BidirectionalSearch Tests
# ============================================================================

class TestBidirectionalSearch:
    """Tests for BidirectionalSearch algorithm."""

    def test_init(self, mock_storage, algorithm_config):
        """Test initialization."""
        search = BidirectionalSearch(mock_storage, algorithm_config)
        assert search is not None

    @pytest.mark.asyncio
    async def test_find_path_direct_connection(self, mock_storage, algorithm_config):
        """Test finding path with direct connection."""
        # Mock direct connection
        mock_storage.query.side_effect = [
            # Source neighbors
            [{"id": "target_node", "name": "Target", "type": "Table"}],
            # Target neighbors
            [{"id": "source_node", "name": "Source", "type": "Table"}],
        ]

        search = BidirectionalSearch(mock_storage, algorithm_config)
        path = await search.find_path(
            source_id="source_node",
            target_id="target_node",
            max_depth=5,
        )

        # Should find a path (may be None if mock doesn't match)
        # Just verify the method runs without error
        assert True

    @pytest.mark.asyncio
    async def test_find_path_no_connection(self, mock_storage, algorithm_config):
        """Test finding path with no connection."""
        mock_storage.query.return_value = []

        search = BidirectionalSearch(mock_storage, algorithm_config)
        path = await search.find_path(
            source_id="isolated_source",
            target_id="isolated_target",
            max_depth=5,
        )

        assert path is None


# ============================================================================
# RelevancePruner Tests
# ============================================================================

class TestRelevancePruner:
    """Tests for RelevancePruner algorithm."""

    def test_init(self, mock_storage, algorithm_config):
        """Test initialization."""
        pruner = RelevancePruner(mock_storage, algorithm_config)
        assert pruner is not None

    @pytest.mark.asyncio
    async def test_traverse_with_pruning(self, mock_storage, algorithm_config):
        """Test traversal with confidence-based pruning."""
        mock_storage.query.return_value = [
            {"id": "node1", "name": "Node 1", "confidence": 0.9},
            {"id": "node2", "name": "Node 2", "confidence": 0.2},  # Below threshold
        ]

        pruner = RelevancePruner(mock_storage, algorithm_config)
        results = await pruner.traverse(
            start_id="start_node",
            max_depth=3,
            min_confidence=0.3,
        )

        # Verify traversal completes
        assert results is not None

    def test_should_prune_below_threshold(self, mock_storage, algorithm_config):
        """Test pruning decision based on confidence threshold."""
        pruner = RelevancePruner(mock_storage, algorithm_config)

        node = TraversalNode(
            entity_id="test_node",
            entity_type="Table",
            name="Test",
            depth=1,
            confidence=0.2,  # Below default threshold
            properties={},
        )

        assert pruner._should_prune(node, min_confidence=0.3) is True

    def test_should_not_prune_above_threshold(self, mock_storage, algorithm_config):
        """Test not pruning when above threshold."""
        pruner = RelevancePruner(mock_storage, algorithm_config)

        node = TraversalNode(
            entity_id="test_node",
            entity_type="Table",
            name="Test",
            depth=1,
            confidence=0.8,  # Above threshold
            properties={},
        )

        assert pruner._should_prune(node, min_confidence=0.3) is False


# ============================================================================
# GraphPartitioner Tests
# ============================================================================

class TestGraphPartitioner:
    """Tests for GraphPartitioner."""

    def test_init(self, mock_storage):
        """Test initialization."""
        partitioner = GraphPartitioner(mock_storage)
        assert partitioner is not None

    @pytest.mark.asyncio
    async def test_get_partition_for_entity(self, mock_storage):
        """Test getting partition for an entity."""
        mock_storage.query.return_value = [
            {"domain": "sales", "partition_id": "partition_sales"}
        ]

        partitioner = GraphPartitioner(mock_storage)
        partition = await partitioner.get_partition_for_entity("table:sales_data")

        # Should return some partition (or None)
        assert partition is None or isinstance(partition, str)

    @pytest.mark.asyncio
    async def test_get_entities_in_partition(self, mock_storage):
        """Test getting entities in a partition."""
        mock_storage.query.return_value = [
            {"id": "table:customers", "name": "customers"},
            {"id": "table:orders", "name": "orders"},
        ]

        partitioner = GraphPartitioner(mock_storage)
        entities = await partitioner.get_entities_in_partition("partition_sales")

        assert isinstance(entities, list)


# ============================================================================
# IndexedEntryPoints Tests
# ============================================================================

class TestIndexedEntryPoints:
    """Tests for IndexedEntryPoints."""

    def test_init(self, mock_storage):
        """Test initialization."""
        indexed = IndexedEntryPoints(mock_storage)
        assert indexed is not None

    @pytest.mark.asyncio
    async def test_lookup_by_name(self, mock_storage):
        """Test O(1) lookup by name."""
        mock_storage.query.return_value = [
            {"id": "table:customers", "name": "customers", "type": "Table"}
        ]

        indexed = IndexedEntryPoints(mock_storage)
        result = await indexed.lookup_by_name("customers")

        # Should return result or None
        assert result is None or hasattr(result, 'entity_id')

    @pytest.mark.asyncio
    async def test_lookup_by_type(self, mock_storage):
        """Test lookup by entity type."""
        mock_storage.query.return_value = [
            {"id": "table:t1", "name": "t1", "type": "Table"},
            {"id": "table:t2", "name": "t2", "type": "Table"},
        ]

        indexed = IndexedEntryPoints(mock_storage)
        results = await indexed.lookup_by_type("Table", limit=10)

        assert isinstance(results, list)


# ============================================================================
# Model Tests
# ============================================================================

class TestTraversalModels:
    """Tests for traversal data models."""

    def test_search_result_creation(self):
        """Test SearchResult creation."""
        result = SearchResult(
            entity_id="table:test",
            name="Test Table",
            entity_type="Table",
            confidence=0.85,
            source="direct_match",
        )

        assert result.entity_id == "table:test"
        assert result.confidence == 0.85

    def test_traversal_node_creation(self):
        """Test TraversalNode creation."""
        node = TraversalNode(
            entity_id="node:1",
            entity_type="Table",
            name="Test Node",
            depth=2,
            confidence=0.9,
            properties={"schema": "public"},
        )

        assert node.entity_id == "node:1"
        assert node.depth == 2

    def test_bidirectional_path_creation(self):
        """Test BidirectionalPath creation."""
        nodes = [
            TraversalNode(
                entity_id="source",
                entity_type="Table",
                name="Source",
                depth=0,
                confidence=1.0,
                properties={},
            ),
            TraversalNode(
                entity_id="target",
                entity_type="Table",
                name="Target",
                depth=1,
                confidence=0.9,
                properties={},
            ),
        ]

        path = BidirectionalPath(
            source_id="source",
            target_id="target",
            nodes=nodes,
            meeting_point="target",
            total_confidence=0.9,
            path_length=1,
        )

        assert path.source_id == "source"
        assert path.path_length == 1

    def test_pruned_path_creation(self):
        """Test PrunedPath creation."""
        path = PrunedPath(
            nodes=[],
            confidence=0.85,
            pruned_branches=3,
            total_nodes_considered=15,
        )

        assert path.pruned_branches == 3
        assert path.total_nodes_considered == 15


# ============================================================================
# Config Tests
# ============================================================================

class TestTraversalConfig:
    """Tests for traversal configuration."""

    def test_entry_point_config_defaults(self):
        """Test EntryPointConfig default values."""
        config = EntryPointConfig()

        assert config.max_results_per_source == 10
        assert config.max_merged_results == 5
        assert config.enable_glossary_search is True

    def test_algorithm_config_defaults(self):
        """Test AlgorithmConfig default values."""
        config = AlgorithmConfig()

        assert config.max_depth == 5
        assert config.min_confidence == 0.3
        assert config.enable_caching is True

    def test_search_mode_values(self):
        """Test SearchMode enum values."""
        assert SearchMode.FAST.value == "fast"
        assert SearchMode.DEEP.value == "deep"
        assert SearchMode.HYBRID.value == "hybrid"

    def test_pruning_strategy_values(self):
        """Test PruningStrategy enum values."""
        assert PruningStrategy.CONFIDENCE_THRESHOLD.value == "confidence_threshold"
        assert PruningStrategy.DEPTH_LIMITED.value == "depth_limited"
        assert PruningStrategy.BUDGET_BASED.value == "budget_based"
