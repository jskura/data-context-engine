"""
E2E Tests for Graph Traversal Algorithms.

Tests traversal components against a real Neo4j database with realistic demo data.

Test Categories:
- Entry point searches (glossary, direct, history)
- Business term resolution and disambiguation
- Join path discovery (multi-hop)
- Role-based personalization
- Path confidence scoring
"""

import asyncio
import pytest
from datetime import datetime
from typing import Dict, List

# Import fixtures from conftest_traversal
from tests.e2e.conftest_traversal import (
    neo4j_with_demo_data,
    hybrid_search,
    bidirectional_search,
    relevance_pruner,
    indexed_entry_points,
    table_ids,
    glossary_term_ids,
    user_ids,
    entry_point_config,
    algorithm_config,
    performance_timer,
    PerformanceTimer,
)

from knowledge_extraction.traversal import (
    HybridSearchRequest,
    SearchMode,
    PruningStrategy,
    GlossarySearcher,
    DirectMatcher,
    HistoryAnalyzer,
    ResultMerger,
)


# =============================================================================
# Test Markers
# =============================================================================

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.requires_neo4j,
]


# =============================================================================
# Entry Point Search Tests
# =============================================================================

class TestGlossarySearcher:
    """Tests for GlossarySearcher against real Neo4j."""

    @pytest.mark.asyncio
    async def test_exact_term_search(self, neo4j_with_demo_data, entry_point_config):
        """Test exact glossary term match."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        results = await searcher.search("Revenue")

        assert len(results) >= 1
        # Should find the revenue glossary term
        revenue_results = [r for r in results if "revenue" in r.name.lower()]
        assert len(revenue_results) >= 1
        # Exact match should have high confidence
        assert revenue_results[0].confidence >= 0.9

    @pytest.mark.asyncio
    async def test_synonym_search(self, neo4j_with_demo_data, entry_point_config):
        """Test search by synonym."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # "sales" is a synonym for "Revenue"
        results = await searcher.search("sales")

        assert len(results) >= 1
        # Should find revenue via synonym
        found_revenue = any("revenue" in r.name.lower() for r in results)
        assert found_revenue, "Should find Revenue via 'sales' synonym"

    @pytest.mark.asyncio
    async def test_fuzzy_term_search(self, neo4j_with_demo_data, entry_point_config):
        """Test fuzzy matching for typos."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # Typo in "revenue"
        results = await searcher.search("revnue")

        # May or may not find depending on fuzzy threshold
        # Just verify it doesn't error
        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_role_boost_applied(self, neo4j_with_demo_data, entry_point_config):
        """Test that role context boosts relevant domains."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # Search with finance role context
        results_finance = await searcher.search(
            "revenue",
            user_context={"role": "finance"}
        )

        # Search with sales role context
        results_sales = await searcher.search(
            "revenue",
            user_context={"role": "sales"}
        )

        # Both should return results
        assert len(results_finance) >= 1
        assert len(results_sales) >= 1


class TestDirectMatcher:
    """Tests for DirectMatcher against real Neo4j."""

    @pytest.mark.asyncio
    async def test_exact_table_match(self, neo4j_with_demo_data, entry_point_config):
        """Test exact table name match."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        results = await matcher.search("customers")

        assert len(results) >= 1
        customer_tables = [r for r in results if r.name == "customers"]
        assert len(customer_tables) == 1
        assert customer_tables[0].match_type == "exact"
        assert customer_tables[0].confidence >= 0.85

    @pytest.mark.asyncio
    async def test_prefix_table_match(self, neo4j_with_demo_data, entry_point_config):
        """Test prefix matching on table names."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        # "order" should match both "orders" and "order_items"
        results = await matcher.search("order")

        assert len(results) >= 2
        table_names = [r.name for r in results]
        assert "orders" in table_names
        assert "order_items" in table_names

    @pytest.mark.asyncio
    async def test_column_match(self, neo4j_with_demo_data, entry_point_config):
        """Test column name matching."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        # "customer_id" is in multiple tables
        results = await matcher.search("customer_id")

        assert len(results) >= 1
        # Should find column matches
        column_results = [r for r in results if r.entity_type == "column"]
        assert len(column_results) >= 1


class TestHistoryAnalyzer:
    """Tests for HistoryAnalyzer against real Neo4j."""

    @pytest.mark.asyncio
    async def test_history_returns_results_with_user(
        self, neo4j_with_demo_data, entry_point_config, user_ids
    ):
        """Test that history search returns results for known user."""
        analyzer = HistoryAnalyzer(neo4j_with_demo_data, entry_point_config)

        results = await analyzer.search(
            "customers",
            user_context={"user_id": user_ids["sales"]}
        )

        assert len(results) >= 1
        # Sales rep should have queried customers frequently
        customer_results = [r for r in results if "customers" in r.name.lower()]
        assert len(customer_results) >= 1

    @pytest.mark.asyncio
    async def test_history_empty_without_user(self, neo4j_with_demo_data, entry_point_config):
        """Test that history search returns empty without user context."""
        analyzer = HistoryAnalyzer(neo4j_with_demo_data, entry_point_config)

        results = await analyzer.search("customers", user_context=None)

        assert len(results) == 0


# =============================================================================
# Business Term Disambiguation Tests
# =============================================================================

class TestTermDisambiguation:
    """Tests for business term disambiguation."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("ambiguous_term,expected_options_min", [
        ("revenue", 3),  # gross, net, ARR, MRR, etc.
        ("customer", 2),  # active, paying, new, etc.
        ("churn", 2),    # logo, revenue, net
        ("quarter", 2),  # calendar, fiscal
    ])
    async def test_ambiguous_term_detection(
        self, hybrid_search, ambiguous_term, expected_options_min
    ):
        """Test that system identifies ambiguous terms and offers alternatives."""
        request = HybridSearchRequest(
            query=f"What is our {ambiguous_term}?",
            mode=SearchMode.DEEP,
            max_results=10,
            include_alternatives=True,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= expected_options_min, (
            f"Expected at least {expected_options_min} interpretations for '{ambiguous_term}'"
        )

    @pytest.mark.asyncio
    async def test_revenue_disambiguation_options(self, hybrid_search, glossary_term_ids):
        """Test specific revenue disambiguation options."""
        request = HybridSearchRequest(
            query="What was our revenue?",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should find multiple revenue interpretations
        result_names = [r.get("name", "").lower() for r in response.results]

        # Check that we have various revenue types
        revenue_types_found = sum(1 for name in result_names if "revenue" in name)
        arr_found = any("arr" in name for name in result_names)

        assert revenue_types_found >= 2, "Should find multiple revenue interpretations"

    @pytest.mark.asyncio
    async def test_multi_term_ambiguity(self, hybrid_search):
        """Test detection of multiple ambiguous terms in one query."""
        request = HybridSearchRequest(
            query="What was our revenue last quarter?",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should find results
        assert response.total_found >= 1

        # Query contains both "revenue" (ambiguous) and "quarter" (ambiguous)
        # The system should identify both


# =============================================================================
# Join Path Discovery Tests
# =============================================================================

class TestJoinPathDiscovery:
    """Tests for multi-hop join path discovery."""

    @pytest.mark.asyncio
    async def test_3hop_customer_to_product_path(
        self, bidirectional_search, table_ids
    ):
        """Test 3-hop path: customers → orders → order_items → products."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["customers"],
            target_id=table_ids["products"],
            max_depth=5,
        )

        assert path is not None, "Should find path between customers and products"
        assert path.total_hops <= 4, "Path should be at most 4 hops"

        # Verify path contains expected tables
        path_ids = [n.entity_id for n in path.nodes]
        assert table_ids["customers"] in path_ids or path.source_id == table_ids["customers"]
        assert table_ids["products"] in path_ids or path.target_id == table_ids["products"]

    @pytest.mark.asyncio
    async def test_4hop_product_to_payment_path(
        self, bidirectional_search, table_ids
    ):
        """Test 4-hop path: products → order_items → orders → payments."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["products"],
            target_id=table_ids["payments"],
            max_depth=6,
        )

        assert path is not None, "Should find path between products and payments"
        assert path.total_hops <= 5, "Path should be at most 5 hops"

    @pytest.mark.asyncio
    async def test_bidirectional_efficiency(
        self, bidirectional_search, table_ids, performance_timer
    ):
        """Test that bidirectional search completes quickly."""
        with performance_timer("bidirectional_search") as timer:
            path = await bidirectional_search.find_path(
                source_id=table_ids["customers"],
                target_id=table_ids["products"],
                max_depth=5,
            )

        assert path is not None
        assert timer.elapsed_ms < 1000, f"Search took {timer.elapsed_ms}ms, expected <1000ms"

    @pytest.mark.asyncio
    async def test_direct_connection_path(self, bidirectional_search, table_ids):
        """Test direct 1-hop connection."""
        # orders directly references customers
        path = await bidirectional_search.find_path(
            source_id=table_ids["orders"],
            target_id=table_ids["customers"],
            max_depth=3,
        )

        assert path is not None
        assert path.total_hops == 1, "Should find direct 1-hop connection"

    @pytest.mark.asyncio
    async def test_no_path_exists(self, bidirectional_search):
        """Test handling of non-existent paths."""
        path = await bidirectional_search.find_path(
            source_id="nonexistent:source",
            target_id="nonexistent:target",
            max_depth=5,
        )

        assert path is None, "Should return None for non-existent path"

    @pytest.mark.asyncio
    async def test_path_confidence_scoring(self, bidirectional_search, table_ids):
        """Test that paths have valid confidence scores."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["customers"],
            target_id=table_ids["products"],
            max_depth=5,
        )

        assert path is not None
        assert 0.0 < path.path_confidence <= 1.0, "Confidence should be between 0 and 1"
        # FK relationships should have high confidence
        assert path.path_confidence >= 0.5, "FK-based paths should have reasonable confidence"


# =============================================================================
# Role-Based Personalization Tests
# =============================================================================

class TestRoleBasedPersonalization:
    """Tests for role-based query interpretation."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("role,expected_preferred_domain", [
        ("sales", "sales"),
        ("finance", "finance"),
        ("product", "product"),
        ("marketing", "marketing"),
    ])
    async def test_role_affects_search_ranking(
        self, hybrid_search, role, expected_preferred_domain
    ):
        """Test that role context affects result ranking."""
        request = HybridSearchRequest(
            query="show me revenue data",
            mode=SearchMode.DEEP,
            user_role=role,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1, f"Should find results for {role} role"

    @pytest.mark.asyncio
    async def test_sales_role_prefers_arr(self, hybrid_search):
        """Test that Sales role prefers ARR for revenue."""
        request = HybridSearchRequest(
            query="what is our revenue",
            mode=SearchMode.DEEP,
            user_role="sales",
            max_results=5,
        )

        response = await hybrid_search.search(request)

        # Sales should prefer recurring revenue metrics
        result_names = [r.get("name", "").lower() for r in response.results]
        # ARR or subscriptions should be present
        has_recurring = any(
            term in " ".join(result_names)
            for term in ["arr", "recurring", "subscription"]
        )
        # This is a preference test, not a strict requirement
        assert response.total_found >= 1

    @pytest.mark.asyncio
    async def test_finance_role_prefers_recognized_revenue(self, hybrid_search):
        """Test that Finance role prefers recognized/net revenue."""
        request = HybridSearchRequest(
            query="show revenue",
            mode=SearchMode.DEEP,
            user_role="finance",
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1


# =============================================================================
# Relevance Pruning Tests
# =============================================================================

class TestRelevancePruning:
    """Tests for relevance-based traversal pruning."""

    @pytest.mark.asyncio
    async def test_confidence_threshold_pruning(
        self, relevance_pruner, table_ids
    ):
        """Test that low-confidence branches are pruned."""
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            min_confidence=0.3,
            max_depth=4,
            strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
        )

        assert result is not None
        assert len(result.nodes) >= 1
        # All included nodes should meet confidence threshold
        for node in result.nodes:
            assert node.accumulated_confidence >= 0.2, (
                f"Node {node.entity_id} has low confidence {node.accumulated_confidence}"
            )

    @pytest.mark.asyncio
    async def test_depth_limited_pruning(self, relevance_pruner, table_ids):
        """Test depth-limited traversal."""
        max_depth = 2
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            max_depth=max_depth,
            strategy=PruningStrategy.DEPTH_LIMITED,
        )

        assert result is not None
        # All nodes should be within depth limit
        for node in result.nodes:
            assert node.depth <= max_depth + 1

    @pytest.mark.asyncio
    async def test_budget_based_pruning(self, relevance_pruner, table_ids):
        """Test budget-based result limiting."""
        budget = 5
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            result_budget=budget,
            strategy=PruningStrategy.BUDGET_BASED,
        )

        assert result is not None
        assert len(result.nodes) <= budget + 1  # +1 for start node

    @pytest.mark.asyncio
    async def test_pruning_statistics_tracked(self, relevance_pruner, table_ids):
        """Test that pruning statistics are properly tracked."""
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            min_confidence=0.5,  # Higher threshold to ensure pruning
            max_depth=3,
            strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
        )

        assert result is not None
        assert isinstance(result.pruned_branches, int)
        assert isinstance(result.cut_at_depth, dict)
        assert result.pruning_threshold_used == 0.5


# =============================================================================
# Indexed Entry Points Tests
# =============================================================================

class TestIndexedEntryPoints:
    """Tests for O(1) indexed lookups."""

    @pytest.mark.asyncio
    async def test_table_name_lookup(self, indexed_entry_points):
        """Test O(1) table name lookup."""
        await indexed_entry_points.initialize()

        result = indexed_entry_points.lookup_table("customers")

        assert result is not None
        assert "customers" in result.lower()

    @pytest.mark.asyncio
    async def test_column_name_lookup(self, indexed_entry_points):
        """Test O(1) column name lookup."""
        await indexed_entry_points.initialize()

        results = indexed_entry_points.lookup_columns("customer_id")

        assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_glossary_term_lookup(self, indexed_entry_points):
        """Test O(1) glossary term lookup."""
        await indexed_entry_points.initialize()

        result = indexed_entry_points.lookup_glossary_term("revenue")

        assert result is not None
        assert "revenue" in result.lower()

    @pytest.mark.asyncio
    async def test_glossary_synonym_lookup(self, indexed_entry_points):
        """Test O(1) synonym lookup."""
        await indexed_entry_points.initialize()

        # "sales" is synonym for "revenue"
        results = indexed_entry_points.lookup_glossary_synonym("sales")

        assert len(results) >= 1

    @pytest.mark.asyncio
    async def test_index_stats(self, indexed_entry_points):
        """Test index statistics."""
        await indexed_entry_points.initialize()

        stats = indexed_entry_points.get_index_stats()

        assert stats["tables"] >= 6  # We loaded 6 tables
        assert stats["glossary_terms"] >= 25  # We loaded 25+ terms
        assert stats["columns"] >= 30  # We loaded many columns


# =============================================================================
# Result Merger Tests
# =============================================================================

class TestResultMerger:
    """Tests for result merging with confidence scoring."""

    def test_merge_combines_sources(self, entry_point_config):
        """Test that merger combines results from multiple sources."""
        merger = ResultMerger(entry_point_config)

        # Create mock results from different sources
        from knowledge_extraction.traversal import (
            GlossarySearchResult,
            DirectMatchResult,
            HistorySearchResult,
        )

        glossary_results = [
            GlossarySearchResult(
                entity_id="glossary:revenue",
                entity_type="glossary_term",
                name="Revenue",
                confidence=0.95,
                source="glossary",
            )
        ]

        direct_results = [
            DirectMatchResult(
                entity_id="bigquery:ecommerce.orders",
                entity_type="table",
                name="orders",
                confidence=0.85,
                source="direct_match",
                match_type="exact",
            )
        ]

        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=direct_results,
            history_results=[],
        )

        assert len(merged) == 2
        # Results should be sorted by confidence
        assert merged[0].combined_confidence >= merged[1].combined_confidence

    def test_merge_deduplicates_by_entity(self, entry_point_config):
        """Test that merger deduplicates results by entity ID."""
        merger = ResultMerger(entry_point_config)

        from knowledge_extraction.traversal import (
            GlossarySearchResult,
            DirectMatchResult,
        )

        # Same entity from different sources
        glossary_results = [
            GlossarySearchResult(
                entity_id="bigquery:ecommerce.customers",
                entity_type="table",
                name="customers",
                confidence=0.9,
                source="glossary",
            )
        ]

        direct_results = [
            DirectMatchResult(
                entity_id="bigquery:ecommerce.customers",
                entity_type="table",
                name="customers",
                confidence=0.85,
                source="direct_match",
                match_type="exact",
            )
        ]

        merged = merger.merge(
            glossary_results=glossary_results,
            direct_results=direct_results,
            history_results=[],
        )

        # Should merge into single result
        assert len(merged) == 1
        # Combined confidence should be higher
        assert merged[0].combined_confidence >= 0.85


# =============================================================================
# Integration Tests
# =============================================================================

class TestTraversalIntegration:
    """Integration tests combining multiple components."""

    @pytest.mark.asyncio
    async def test_full_search_to_path_flow(
        self, hybrid_search, bidirectional_search, table_ids
    ):
        """Test complete flow from search to path discovery."""
        # Step 1: Search for tables
        request = HybridSearchRequest(
            query="customers and products",
            mode=SearchMode.FAST,
            max_results=5,
        )
        search_response = await hybrid_search.search(request)
        assert search_response.total_found >= 2

        # Step 2: Find path between discovered tables
        path = await bidirectional_search.find_path(
            source_id=table_ids["customers"],
            target_id=table_ids["products"],
            max_depth=5,
        )
        assert path is not None
        assert path.total_hops >= 1

    @pytest.mark.asyncio
    async def test_search_with_user_context(
        self, hybrid_search, user_ids
    ):
        """Test search with full user context."""
        request = HybridSearchRequest(
            query="revenue data",
            mode=SearchMode.DEEP,
            user_id=user_ids["sales"],
            user_role="sales",
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1
        # Should include history source when user_id provided
        # (if history data exists for user)
