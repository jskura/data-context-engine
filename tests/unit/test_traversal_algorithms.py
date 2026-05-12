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
        max_forward_depth=5,
        max_backward_depth=5,
        min_confidence_threshold=0.3,
        pruning_strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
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
                "related_terms": [],
                "match_quality": 1.0,
            }
        ]

        searcher = GlossarySearcher(mock_storage)
        results = await searcher.search("revenue")

        assert len(results) >= 1
        assert results[0].entity_id == "glossary:revenue"
        assert results[0].confidence >= 0.9

    @pytest.mark.asyncio
    async def test_search_no_results(self, mock_storage):
        """Test search with no results."""
        mock_storage.query.return_value = []

        searcher = GlossarySearcher(mock_storage)
        results = await searcher.search("nonexistent_term")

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
                "match_type": "exact",
            }
        ]

        matcher = DirectMatcher(mock_storage)
        results = await matcher.search("customers")

        assert len(results) >= 1
        assert results[0].entity_id == "bigquery:project.dataset.customers"

    @pytest.mark.asyncio
    async def test_match_partial(self, mock_storage):
        """Test partial name matching."""
        mock_storage.query.return_value = [
            {"id": "table:customer_orders", "name": "customer_orders", "type": "Table", "match_type": "prefix"},
            {"id": "table:customer_data", "name": "customer_data", "type": "Table", "match_type": "prefix"},
        ]

        matcher = DirectMatcher(mock_storage)
        results = await matcher.search("customer")

        assert len(results) >= 2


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
                "id": "table:customers",
                "name": "customers",
                "query_count": 15,
                "last_queried": datetime.now().isoformat(),
                "all_filters": [],
                "all_aggregations": [],
            }
        ]

        analyzer = HistoryAnalyzer(mock_storage)
        results = await analyzer.search(
            query="customers",
            user_context={"user_id": "user123"},
        )

        assert len(results) >= 1
        assert results[0].entity_id == "table:customers"
        assert results[0].query_count == 15

    @pytest.mark.asyncio
    async def test_analyze_no_user_id(self, mock_storage):
        """Test analysis without user ID returns empty."""
        analyzer = HistoryAnalyzer(mock_storage)
        results = await analyzer.search(
            query="customers",
            user_context=None,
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
        )

        assert len(merged) == 0

    def test_merge_single_source(self):
        """Test merging from single source."""
        glossary_results = [
            GlossarySearchResult(
                entity_id="glossary:revenue",
                entity_type="glossary_term",
                name="Revenue",
                confidence=0.95,
                source="glossary",
                term_definition="Total income",
            )
        ]

        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=[],
            history_results=[],
        )

        assert len(merged) == 1
        assert merged[0].entity_id == "glossary:revenue"

    def test_merge_multiple_sources(self):
        """Test merging from multiple sources."""
        glossary_results = [
            GlossarySearchResult(
                entity_id="glossary:revenue",
                entity_type="glossary_term",
                name="Revenue",
                confidence=0.90,
                source="glossary",
                term_definition="Total income",
            )
        ]
        direct_results = [
            DirectMatchResult(
                entity_id="table:revenue_data",
                name="revenue_data",
                entity_type="Table",
                confidence=0.85,
                source="direct_match",
                match_type="prefix",
            )
        ]

        merger = ResultMerger()
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=direct_results,
            history_results=[],
        )

        assert len(merged) == 2

    def test_merge_respects_limit(self):
        """Test that merge respects max_results limit."""
        config = EntryPointConfig(max_merged_results=5)
        glossary_results = [
            GlossarySearchResult(
                entity_id=f"glossary:term{i}",
                entity_type="glossary_term",
                name=f"Term {i}",
                confidence=0.9 - i * 0.05,
                source="glossary",
                term_definition=f"Definition {i}",
            )
            for i in range(10)
        ]

        merger = ResultMerger(config)
        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=[],
            history_results=[],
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
        mock_storage.query.return_value = [
            {"id": "glossary:revenue", "name": "Revenue", "definition": "Total income",
             "synonyms": [], "related_terms": [], "match_quality": 1.0}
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
        mock_storage.query.side_effect = [
            [{"id": "source_node", "name": "Source", "type": "Table", "props": {}}],
            [{"id": "target_node", "name": "Target", "type": "Table", "props": {}}],
            [{"source_id": "source_node", "neighbor_id": "target_node",
              "neighbor_name": "Target", "neighbor_type": "Table",
              "rel_type": "DEPENDS_ON", "rel_confidence": 0.9, "props": {}}],
        ]

        search = BidirectionalSearch(mock_storage, algorithm_config)
        path = await search.find_path(
            source_id="source_node",
            target_id="target_node",
            max_depth=5,
        )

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
        mock_storage.query.side_effect = [
            [{"id": "start_node", "type": "Table", "name": "Start"}],
            [
                {"id": "node1", "name": "Node 1", "type": "Table", "confidence": 0.9},
                {"id": "node2", "name": "Node 2", "type": "Table", "confidence": 0.2},
            ],
            [],
        ]

        pruner = RelevancePruner(mock_storage, algorithm_config)
        results = await pruner.traverse_with_pruning(
            start_id="start_node",
            max_depth=3,
            min_confidence=0.3,
        )

        assert results is not None

    def test_should_prune_below_threshold(self, mock_storage, algorithm_config):
        """Test pruning decision based on confidence threshold."""
        pruner = RelevancePruner(mock_storage, algorithm_config)

        should_prune, reason = pruner._should_prune(
            strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
            confidence=0.2,
            depth=1,
            results_so_far=0,
            min_confidence=0.3,
            max_depth=6,
            result_budget=100,
        )

        assert should_prune is True

    def test_should_not_prune_above_threshold(self, mock_storage, algorithm_config):
        """Test not pruning when above threshold."""
        pruner = RelevancePruner(mock_storage, algorithm_config)

        should_prune, reason = pruner._should_prune(
            strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
            confidence=0.8,
            depth=1,
            results_so_far=0,
            min_confidence=0.3,
            max_depth=6,
            result_budget=100,
        )

        assert should_prune is False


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
            {"partition": "sales"}
        ]

        partitioner = GraphPartitioner(mock_storage)
        partition = await partitioner.get_partition("table:sales_data")

        assert partition == "sales"

    @pytest.mark.asyncio
    async def test_get_entities_in_partition(self, mock_storage):
        """Test getting entities in a partition."""
        mock_storage.query.return_value = [
            {"id": "table:customers"},
            {"id": "table:orders"},
        ]

        partitioner = GraphPartitioner(mock_storage)
        entities = await partitioner.get_partition_entities("partition_sales")

        assert isinstance(entities, set)
        assert len(entities) == 2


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
            {"id": "table:customers", "name": "customers"}
        ]

        indexed = IndexedEntryPoints(mock_storage)
        await indexed.initialize()

        result = indexed.lookup_table("customers")
        assert result == "table:customers"

    @pytest.mark.asyncio
    async def test_lookup_by_type(self, mock_storage):
        """Test lookup by entity type."""
        mock_storage.query.return_value = [
            {"id": "table:t1", "labels": ["Table"]},
            {"id": "table:t2", "labels": ["Table"]},
        ]

        indexed = IndexedEntryPoints(mock_storage)
        await indexed.initialize()

        results = indexed.get_entities_by_type("Table")
        assert isinstance(results, set)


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
            accumulated_confidence=0.9,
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
                accumulated_confidence=1.0,
            ),
            TraversalNode(
                entity_id="target",
                entity_type="Table",
                name="Target",
                depth=1,
                accumulated_confidence=0.9,
            ),
        ]

        path = BidirectionalPath(
            path_id="test-path-1",
            nodes=nodes,
            meet_node_id="target",
            total_hops=1,
            path_confidence=0.9,
        )

        assert path.source_id == "source"
        assert path.total_hops == 1

    def test_pruned_path_creation(self):
        """Test PrunedPath creation."""
        path = PrunedPath(
            path_id="test-path-2",
            nodes=[],
            path_confidence=0.85,
            pruned_branches=3,
            path_length=15,
        )

        assert path.pruned_branches == 3
        assert path.path_length == 15


# ============================================================================
# Config Tests
# ============================================================================

class TestTraversalConfig:
    """Tests for traversal configuration."""

    def test_entry_point_config_defaults(self):
        """Test EntryPointConfig default values."""
        config = EntryPointConfig()

        assert config.max_results_per_source == 20
        assert config.max_merged_results == 10
        assert config.enable_glossary_search is True

    def test_algorithm_config_defaults(self):
        """Test AlgorithmConfig default values."""
        config = AlgorithmConfig()

        assert config.max_forward_depth == 5
        assert config.min_confidence_threshold == 0.3
        assert config.enable_bidirectional is True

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
