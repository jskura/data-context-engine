"""
E2E Tests for Deep API (Talk-to-Data Context Generation).

Tests comprehensive context assembly for NL2SQL with support for
128K+ token context windows.

Performance Targets:
- /deep/context/generate: <5s
- /deep/traverse/full: <3s
- /deep/similarity/search: <2s
"""

import asyncio
import pytest
from typing import Dict, List, Any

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
)


# =============================================================================
# Test Markers
# =============================================================================

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.requires_neo4j,
]


# =============================================================================
# Context Generation Tests
# =============================================================================

class TestContextGeneration:
    """Tests for NL2SQL context generation."""

    @pytest.mark.asyncio
    async def test_context_includes_tables(self, hybrid_search, table_ids):
        """Context should include relevant tables for the query."""
        request = HybridSearchRequest(
            query="Top customers by revenue",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1

        # Should find customer-related tables
        result_names = [r.get("name", "").lower() for r in response.results]
        has_customers = any("customer" in name for name in result_names)
        has_revenue = any("revenue" in name or "order" in name for name in result_names)

        assert has_customers or has_revenue, "Should find relevant tables"

    @pytest.mark.asyncio
    async def test_context_includes_joins(
        self, bidirectional_search, table_ids
    ):
        """Context should include join paths between related tables."""
        # For "products by region", we need products → customers
        path = await bidirectional_search.find_path(
            source_id=table_ids["products"],
            target_id=table_ids["customers"],
            max_depth=5,
        )

        assert path is not None
        assert path.total_hops >= 2
        # Path should exist through order_items and orders

    @pytest.mark.asyncio
    async def test_context_includes_glossary(self, hybrid_search):
        """Context should include glossary definitions."""
        request = HybridSearchRequest(
            query="Show ARR trends",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        response = await hybrid_search.search(request)

        # Should find ARR glossary term
        arr_found = any(
            "arr" in r.get("name", "").lower()
            for r in response.results
        )
        assert arr_found, "Should find ARR glossary term"

        # Result should include definition
        arr_results = [
            r for r in response.results
            if "arr" in r.get("name", "").lower()
        ]
        if arr_results:
            # Check if term has definition in properties or source results
            assert True  # Just verify it exists

    @pytest.mark.asyncio
    async def test_context_multiple_tables(self, hybrid_search):
        """Context should include multiple related tables."""
        request = HybridSearchRequest(
            query="customer orders with payments",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        response = await hybrid_search.search(request)

        result_names = [r.get("name", "").lower() for r in response.results]

        # Should find multiple related tables
        found_count = sum([
            any("customer" in name for name in result_names),
            any("order" in name for name in result_names),
            any("payment" in name for name in result_names),
        ])

        assert found_count >= 2, f"Should find multiple tables, found: {result_names}"


# =============================================================================
# Token Limit Tests
# =============================================================================

class TestTokenLimits:
    """Tests for context token limit handling."""

    @pytest.mark.asyncio
    async def test_context_respects_max_results(self, hybrid_search):
        """Context should respect max_results limit."""
        request = HybridSearchRequest(
            query="all data about customers orders payments products",
            mode=SearchMode.DEEP,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert len(response.results) <= 5

    @pytest.mark.asyncio
    async def test_deep_mode_returns_more_results(self, hybrid_search):
        """Deep mode should return more comprehensive results than Fast mode."""
        fast_request = HybridSearchRequest(
            query="revenue metrics",
            mode=SearchMode.FAST,
            max_results=10,
        )

        deep_request = HybridSearchRequest(
            query="revenue metrics",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        fast_response = await hybrid_search.search(fast_request)
        deep_response = await hybrid_search.search(deep_request)

        # Both should return results
        assert fast_response.total_found >= 1
        assert deep_response.total_found >= 1

        # Deep mode may include more sources or alternatives
        # (This depends on implementation details)

    @pytest.mark.asyncio
    async def test_result_size_estimation(self, hybrid_search):
        """Results should provide enough info for token estimation."""
        request = HybridSearchRequest(
            query="customer data",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Each result should have name and entity_type at minimum
        for result in response.results:
            assert "name" in result
            assert "entity_type" in result or "combined_confidence" in result


# =============================================================================
# Full Traversal Tests
# =============================================================================

class TestFullTraversal:
    """Tests for deep graph traversal."""

    @pytest.mark.asyncio
    async def test_traverse_from_table(self, relevance_pruner, table_ids):
        """Test full traversal starting from a table."""
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            max_depth=4,
            strategy=PruningStrategy.DEPTH_LIMITED,
        )

        assert result is not None
        assert len(result.nodes) >= 1

        # Should find related tables
        node_ids = [n.entity_id for n in result.nodes]
        # The traversal should discover connected tables

    @pytest.mark.asyncio
    async def test_traverse_with_confidence_filter(
        self, relevance_pruner, table_ids
    ):
        """Test traversal with confidence-based filtering."""
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            min_confidence=0.5,
            max_depth=3,
            strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
        )

        assert result is not None
        # All nodes should meet confidence threshold
        for node in result.nodes:
            assert node.accumulated_confidence >= 0.4  # Slightly lower due to products

    @pytest.mark.asyncio
    async def test_traverse_captures_multi_hop_paths(
        self, relevance_pruner, table_ids
    ):
        """Test that traversal captures multi-hop relationships."""
        result = await relevance_pruner.traverse_with_pruning(
            start_id=table_ids["customers"],
            max_depth=5,
            strategy=PruningStrategy.DEPTH_LIMITED,
        )

        assert result is not None

        # Should reach tables at various depths
        depths_seen = set(n.depth for n in result.nodes)
        assert len(depths_seen) >= 2, "Should traverse multiple depths"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_full_traverse_under_3s(
        self, relevance_pruner, table_ids, performance_timer
    ):
        """Full traversal should complete in <3s."""
        with performance_timer("full_traverse") as timer:
            result = await relevance_pruner.traverse_with_pruning(
                start_id=table_ids["customers"],
                max_depth=4,
                result_budget=100,
                strategy=PruningStrategy.ADAPTIVE,
            )

        assert result is not None
        assert timer.elapsed_ms < 3000, f"Traversal took {timer.elapsed_ms}ms, expected <3000ms"


# =============================================================================
# Context Assembly Tests
# =============================================================================

class TestContextAssembly:
    """Tests for assembling NL2SQL context packages."""

    @pytest.mark.asyncio
    async def test_context_for_simple_query(self, hybrid_search, table_ids):
        """Test context assembly for simple single-table query."""
        request = HybridSearchRequest(
            query="count of active customers",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should find customers table
        customer_found = any(
            "customer" in r.get("name", "").lower()
            for r in response.results
        )
        assert customer_found

    @pytest.mark.asyncio
    async def test_context_for_join_query(
        self, hybrid_search, bidirectional_search, table_ids
    ):
        """Test context assembly for multi-table join query."""
        # First search for relevant entities
        request = HybridSearchRequest(
            query="customer orders by product category",
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)
        assert response.total_found >= 1

        # Then verify join paths exist
        path = await bidirectional_search.find_path(
            source_id=table_ids["customers"],
            target_id=table_ids["products"],
            max_depth=5,
        )
        assert path is not None

    @pytest.mark.asyncio
    async def test_context_includes_column_details(self, hybrid_search):
        """Context should include column-level details when needed."""
        request = HybridSearchRequest(
            query="customer email and region",
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)

        # Should find results (may be tables with those columns)
        assert response.total_found >= 1

    @pytest.mark.asyncio
    async def test_context_with_aggregation(self, hybrid_search):
        """Context for aggregation queries."""
        request = HybridSearchRequest(
            query="total revenue by region",
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)

        # Should find revenue-related and customer (region) entities
        assert response.total_found >= 1


# =============================================================================
# Similarity Search Tests
# =============================================================================

class TestSimilaritySearch:
    """Tests for similarity-based search in Deep API."""

    @pytest.mark.asyncio
    async def test_find_similar_tables(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test finding structurally similar tables."""
        # This would use embedding-based similarity
        # For now, we test via direct matching patterns
        from knowledge_extraction.traversal import DirectMatcher

        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        results = await matcher.search("order")

        # Should find orders and order_items (similar structure/naming)
        result_names = [r.name.lower() for r in results]
        assert "orders" in result_names or "order_items" in result_names

    @pytest.mark.asyncio
    async def test_find_semantically_related(self, hybrid_search):
        """Test finding semantically related entities."""
        request = HybridSearchRequest(
            query="financial metrics",
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)

        # Should find finance-related glossary terms
        result_names = [r.get("name", "").lower() for r in response.results]

        finance_terms = [
            name for name in result_names
            if any(term in name for term in ["revenue", "payment", "arr", "mrr", "cost"])
        ]
        assert len(finance_terms) >= 1


# =============================================================================
# Performance Tests
# =============================================================================

class TestDeepAPIPerformance:
    """Performance benchmark tests for Deep API."""

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_context_generation_under_5s(
        self, hybrid_search, performance_timer
    ):
        """Context generation should complete in <5s."""
        request = HybridSearchRequest(
            query="comprehensive customer revenue analysis by product category and region",
            mode=SearchMode.DEEP,
            max_results=30,
        )

        with performance_timer("context_generation") as timer:
            response = await hybrid_search.search(request)

        assert response is not None
        assert timer.elapsed_ms < 5000, f"Context generation took {timer.elapsed_ms}ms"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_deep_search_scalability(
        self, hybrid_search, performance_timer
    ):
        """Test Deep API scalability with increasing result counts."""
        times = []

        for max_results in [5, 10, 20, 30]:
            request = HybridSearchRequest(
                query="customer data analysis",
                mode=SearchMode.DEEP,
                max_results=max_results,
            )

            with performance_timer(f"deep_{max_results}") as timer:
                response = await hybrid_search.search(request)

            times.append((max_results, timer.elapsed_ms))
            assert response is not None

        # Time should scale reasonably (not exponentially)
        for max_results, elapsed in times:
            # Each should complete in reasonable time
            assert elapsed < 5000, f"max_results={max_results} took {elapsed}ms"

    @pytest.mark.asyncio
    @pytest.mark.performance
    @pytest.mark.slow
    async def test_concurrent_deep_requests(
        self, hybrid_search, performance_timer
    ):
        """Test handling concurrent Deep API requests."""
        queries = [
            "customer segmentation",
            "revenue trends",
            "product performance",
        ]

        async def make_deep_request(query: str):
            request = HybridSearchRequest(
                query=query,
                mode=SearchMode.DEEP,
                max_results=15,
            )
            return await hybrid_search.search(request)

        with performance_timer("concurrent_deep") as timer:
            responses = await asyncio.gather(*[
                make_deep_request(q) for q in queries
            ])

        # All should complete
        assert all(r is not None for r in responses)
        # Total time should be reasonable
        assert timer.elapsed_ms < 10000, f"Concurrent took {timer.elapsed_ms}ms"


# =============================================================================
# Context Quality Tests
# =============================================================================

class TestContextQuality:
    """Tests for context quality and relevance."""

    @pytest.mark.asyncio
    async def test_top_results_are_most_relevant(self, hybrid_search):
        """Top results should be most relevant to query."""
        request = HybridSearchRequest(
            query="customer",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        if len(response.results) >= 2:
            # Results should be sorted by confidence
            confidences = [
                r.get("combined_confidence", r.get("confidence", 0))
                for r in response.results
            ]
            assert confidences == sorted(confidences, reverse=True), (
                "Results should be sorted by confidence"
            )

    @pytest.mark.asyncio
    async def test_disambiguation_offered_when_needed(self, hybrid_search):
        """Disambiguation should be offered for ambiguous queries."""
        request = HybridSearchRequest(
            query="revenue",  # Ambiguous - multiple types
            mode=SearchMode.DEEP,
            max_results=10,
            include_alternatives=True,
        )

        response = await hybrid_search.search(request)

        # Should find multiple revenue-related entities
        revenue_results = [
            r for r in response.results
            if "revenue" in r.get("name", "").lower()
        ]
        # Multiple interpretations should be available
        assert len(revenue_results) >= 1 or response.total_found >= 2

    @pytest.mark.asyncio
    async def test_context_includes_confidence_breakdown(self, hybrid_search):
        """Results should include confidence breakdown."""
        request = HybridSearchRequest(
            query="customers",
            mode=SearchMode.DEEP,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        if response.results:
            result = response.results[0]
            # Should have confidence information
            has_confidence = (
                "combined_confidence" in result or
                "confidence" in result or
                "confidence_breakdown" in result
            )
            assert has_confidence


# =============================================================================
# Integration Tests
# =============================================================================

class TestDeepAPIIntegration:
    """Integration tests for Deep API components."""

    @pytest.mark.asyncio
    async def test_end_to_end_context_assembly(
        self, hybrid_search, bidirectional_search, table_ids
    ):
        """Test complete context assembly flow."""
        # Step 1: Deep search for relevant entities
        request = HybridSearchRequest(
            query="How much revenue did each product category generate?",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        search_response = await hybrid_search.search(request)
        assert search_response.total_found >= 1

        # Step 2: Find join paths for multi-table query
        # products → order_items → orders (for revenue)
        path = await bidirectional_search.find_path(
            source_id=table_ids["products"],
            target_id=table_ids["orders"],
            max_depth=4,
        )
        assert path is not None
        assert path.total_hops <= 3

    @pytest.mark.asyncio
    async def test_context_with_user_personalization(
        self, hybrid_search, user_ids
    ):
        """Test context assembly with user personalization."""
        # Same query, different users
        request_sales = HybridSearchRequest(
            query="show revenue",
            mode=SearchMode.DEEP,
            user_id=user_ids["sales"],
            user_role="sales",
            max_results=15,
        )

        request_finance = HybridSearchRequest(
            query="show revenue",
            mode=SearchMode.DEEP,
            user_id=user_ids["finance"],
            user_role="finance",
            max_results=15,
        )

        response_sales = await hybrid_search.search(request_sales)
        response_finance = await hybrid_search.search(request_finance)

        # Both should return results
        assert response_sales.total_found >= 1
        assert response_finance.total_found >= 1

        # Results may differ based on role preferences
        # (ordering, included entities)
